"""Minimal KiCad 10 schematic writer.

A board is described as a list of parts, each with a pin-to-net map. A pin whose
net name ends in "!" is connected by the board file itself, with a wire or by
touching another pin. Any other pin gets a marker on its endpoint: a power
symbol for power nets, a net label for the rest. check.py confirms the exported
netlist groups pins exactly as the map does. Regenerating overwrites the
.kicad_sch, so make edits in the board file (array_board.py and so on), not in
the schematic editor.
"""
import math
import os
import re
import uuid

KICAD_SYMBOLS = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols"
LOCAL_LIBS = {"phased_array": os.path.join(os.path.dirname(__file__), "..", "lib", "phased_array.kicad_sym")}
NS = uuid.UUID("6d0c7a52-2f0e-4f0e-9d53-2b9f1c5f6a10")
NC = None            # use as a net name to place a no-connect flag
NOT_PARTS = {"phased_array:PATCH", "phased_array:MLIN_QW", "Connector:TestPoint"}      # printed copper: excluded from the BOM


def is_power(net):
    return net == "GND" or net == "VBUS" or net.startswith("+")


def power_lib(net):
    if net == "GND":
        return "power:GND"
    if net == "VBUS":
        return "power:VBUS"
    return "power:+5V" if net.startswith("+5") else "power:+3V3"

_lib_cache = {}


def _uid(*parts):
    return str(uuid.uuid5(NS, "/".join(str(p) for p in parts)))


def _lib_text(lib):
    if lib not in _lib_cache:
        path = LOCAL_LIBS.get(lib) or os.path.join(KICAD_SYMBOLS, lib + ".kicad_sym")
        _lib_cache[lib] = open(path).read()
    return _lib_cache[lib]


def _block(text, start):
    """Return the balanced s-expression starting at text[start] == '('."""
    depth, i, in_str = 0, start, False
    while i < len(text):
        ch = text[i]
        if in_str:
            if ch == "\\":
                i += 1
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
        i += 1
    raise ValueError("unbalanced s-expression")


def _raw_symbol(lib, name):
    text = _lib_text(lib)
    m = re.search(r'\n\t\(symbol "%s"\s' % re.escape(name), text)
    if not m:
        raise KeyError(f"{lib}:{name} not found")
    return _block(text, m.start() + 2)


def _props(block):
    return dict(re.findall(r'\(property "([^"]+)" "((?:[^"\\]|\\.)*)"', block))


def lib_symbol(lib_id):
    """Symbol definition ready to embed, with any 'extends' parent flattened."""
    lib, name = lib_id.split(":")
    blk = _raw_symbol(lib, name)
    ext = re.search(r'\(extends "([^"]+)"\)', blk)
    if ext:
        parent = ext.group(1)
        child_props = _props(blk)
        blk = _raw_symbol(lib, parent)
        blk = blk.replace(f'(symbol "{parent}"', f'(symbol "{name}"', 1)
        blk = blk.replace(f'(symbol "{parent}_', f'(symbol "{name}_')
        for key, val in child_props.items():
            blk = re.sub(r'\(property "%s" "(?:[^"\\]|\\.)*"' % re.escape(key),
                         lambda _m: f'(property "{key}" "{val}"', blk, count=1)
    return blk.replace(f'(symbol "{name}"', f'(symbol "{lib_id}"', 1)


def lib_pins(block):
    """{number: (x, y, angle, hidden)} in library coordinates (Y up)."""
    pins = {}
    pat = re.compile(r'\(pin\s+\w+\s+\w+\s*\(at\s+([-\d.]+)\s+([-\d.]+)\s+(\d+)\)(.*?)\(number\s+"([^"]*)"', re.S)
    for x, y, ang, mid, num in pat.findall(block):
        pins.setdefault(num, (float(x), float(y), int(ang), "(hide yes)" in mid))
    return pins


def _rot(px, py, rot, mirror=False):
    """Library point (Y up) to a schematic offset (Y down) for a placed symbol."""
    x, y = {0: (px, -py), 90: (-py, -px), 180: (-px, py), 270: (py, px)}[rot % 360]
    return (-x, y) if mirror else (x, y)


def _num(v):
    return f"{round(v, 4):g}"


def _text_prop(name, value, x, y, hide=False, justify=None, angle=0):
    just = f"\n\t\t\t\t(justify {justify})" if justify else ""
    hid = "\n\t\t\t(hide yes)" if hide else ""
    value = value.replace('\\"', '"').replace('"', '\\"')
    return (f'\t\t(property "{name}" "{value}"\n\t\t\t(at {_num(x)} {_num(y)} {angle}){hid}\n'
            f'\t\t\t(show_name no)\n\t\t\t(do_not_autoplace no)\n\t\t\t(effects\n\t\t\t\t(font\n'
            f'\t\t\t\t\t(size 1.27 1.27)\n\t\t\t\t){just}\n\t\t\t)\n\t\t)\n')


class Schematic:
    def __init__(self, project, title, paper="A2", rev="A", date=""):
        self.project, self.title, self.paper, self.rev, self.date = project, title, paper, rev, date
        self.root = _uid(project, "root")
        self.symbols = {}
        self.parts = []
        self.bom = []
        self.items = []
        self.netmap = {}          # (ref, pin) -> net or None
        self.pinpos = {}          # (ref, pin) -> (x, y)
        self._labels = {}         # (net, x, y) -> set of directions occupied by symbol bodies
        self._ncs = set()
        self._count = {}

    def _next(self, prefix):
        self._count[prefix] = self._count.get(prefix, 0) + 1
        return f"{prefix}{self._count[prefix]:02d}"

    def part(self, ref, lib_id, value, x, y, nets=None, rot=0, footprint="", dnp=False, fields=None,
             fields_at=None, mirror=False):
        if lib_id not in self.symbols:
            self.symbols[lib_id] = lib_symbol(lib_id)
        blk = self.symbols[lib_id]
        pins = lib_pins(blk)
        nets = {str(k): v for k, v in (nets or {}).items()}
        for p in nets:
            if p not in pins:
                raise KeyError(f"{ref}: {lib_id} has no pin {p}")
        if mirror and rot % 180:
            raise ValueError("mirror is only supported at 0 or 180 degrees")
        ends = {n: _rot(px, py, rot, mirror) for n, (px, py, _a, _h) in pins.items()}
        xs = [x + e[0] for e in ends.values()]
        ys = [y + e[1] for e in ends.values()]
        lib_props = _props(blk)
        power = ref.startswith("#")
        fa = 90 if rot in (90, 270) else 0      # KiCad turns field text with the symbol; undo it
        if power:                                                # text beyond the symbol's graphic
            a = math.radians(next(iter(pins.values()))[2])
            bx, by = _rot(math.cos(a), math.sin(a), rot, mirror)
            if abs(by) > 0.5:
                val_at = (x, y + by * 3.81)
            else:
                val_at = (x + bx * 5.08, y)
            ref_at, just = val_at, None
        elif len(pins) == 1:
            ref_at, val_at, just = (x + 3.81, y - 2.54), (x + 3.81, y), "left"
        elif len(pins) == 2 and max(xs) - min(xs) < 0.1:         # vertical two-pin part
            dx = {"Device:LED": 5.08, "Switch:SW_Push": 3.81}.get(lib_id, 2.54)
            ref_at, val_at, just = (x + dx, y - 1.27), (x + dx, y + 1.27), "left"
        elif len(pins) == 2 and max(ys) - min(ys) < 0.1:         # horizontal two-pin part
            ref_at, val_at, just = (x, y - 3.175), (x, y + 3.175), None
        else:                                                    # above the top-left corner, clear of pin labels
            ref_at, val_at, just = (min(xs) + 2.54, min(ys) - 6.35), (min(xs) + 2.54, min(ys) - 3.81), "right"
        if fields_at and power:
            ref_at = val_at = fields_at
            just = "left"
        elif fields_at:                                          # caller places the fields
            ref_at, val_at, just = fields_at, (fields_at[0], fields_at[1] + 2.54), "left"
        mir = "\t\t(mirror y)\n" if mirror else ""
        s = (f'\t(symbol\n\t\t(lib_id "{lib_id}")\n\t\t(at {_num(x)} {_num(y)} {rot})\n{mir}\t\t(unit 1)\n'
             f'\t\t(body_style 1)\n\t\t(exclude_from_sim no)\n\t\t(in_bom {"no" if power or lib_id in NOT_PARTS else "yes"})\n'
             f'\t\t(on_board yes)\n\t\t(in_pos_files yes)\n\t\t(dnp {"yes" if dnp else "no"})\n'
             f'\t\t(uuid "{_uid(self.project, ref)}")\n')
        s += _text_prop("Reference", ref, *ref_at, hide=power, justify=just, angle=fa)
        s += _text_prop("Value", value, *val_at, justify=just, angle=fa, hide=ref.startswith("#FLG") or lib_id == "power:GND")
        s += _text_prop("Footprint", footprint or lib_props.get("Footprint", ""), x, y, hide=True)
        s += _text_prop("Datasheet", lib_props.get("Datasheet", ""), x, y, hide=True)
        s += _text_prop("Description", lib_props.get("Description", ""), x, y, hide=True)
        for key, val in (fields or {}).items():
            s += _text_prop(key, val, x, y, hide=True)
        for n in pins:
            s += f'\t\t(pin "{n}"\n\t\t\t(uuid "{_uid(self.project, ref, "pin", n)}")\n\t\t)\n'
        s += (f'\t\t(instances\n\t\t\t(project "{self.project}"\n\t\t\t\t(path "/{self.root}"\n'
              f'\t\t\t\t\t(reference "{ref}")\n\t\t\t\t\t(unit 1)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n\t)\n')
        self.parts.append(s)
        if not power:
            self.bom.append({"ref": ref, "value": value, "lib_id": lib_id, "dnp": dnp,
                             "footprint": footprint or lib_props.get("Footprint", ""),
                             "lcsc": (fields or {}).get("LCSC", "")})
        for n in pins:
            self.pinpos[(ref, n)] = (round(x + ends[n][0], 4), round(y + ends[n][1], 4))
        for n, net in nets.items():
            px, py, ang, _hid = pins[n]
            ex, ey = self.pinpos[(ref, n)]
            if net is NC:
                self.netmap[(ref, n)] = None
                self._nc(ex, ey)
                continue
            self.netmap[(ref, n)] = net.rstrip("!")
            if not net.endswith("!"):
                bx, by = _rot(math.cos(math.radians(ang)), math.sin(math.radians(ang)), rot, mirror)
                self._labels.setdefault((net, ex, ey), set()).add((round(bx), round(by)))

    def pin(self, ref, n):
        return self.pinpos[(ref, str(n))]

    def power(self, net, x, y, out=None, text_at=None):
        """Power symbol with its pin at (x, y), its graphic pointing in direction out.
        text_at moves the net name, left-justified, where the default spot is crowded."""
        gnd = net == "GND"
        if out is None:
            out = (0, 1) if gnd else (0, -1)
        if gnd:
            rot = {(0, 1): 0, (1, 0): 90, (0, -1): 180, (-1, 0): 270}[out]
        else:
            rot = {(0, -1): 0, (-1, 0): 90, (0, 1): 180, (1, 0): 270}[out]
        self.part(self._next("#PWR"), power_lib(net), net, x, y, {1: net + "!"}, rot, fields_at=text_at)

    def flag(self, net, x, y):
        """PWR_FLAG with its pin at (x, y), pointing up."""
        self.part(self._next("#FLG"), "power:PWR_FLAG", "PWR_FLAG", x, y, {1: net + "!"})

    def hbus(self, y, taps, extra=()):
        """Horizontal wire at y joining taps; a tap (x, py) off the line gets a vertical stub.
        extra: x positions on the line where something else attaches (a symbol, another wire)."""
        return self._bus(taps, extra, horizontal=True, at=y)

    def vbus(self, x, taps, extra=()):
        """Vertical wire at x joining taps; a tap (px, y) off the line gets a horizontal stub."""
        return self._bus(taps, extra, horizontal=False, at=x)

    def _bus(self, taps, extra, horizontal, at):
        deg = {}
        for tx, ty in taps:
            along, off = (round(tx, 4), ty) if horizontal else (round(ty, 4), tx)
            if abs(off - at) > 1e-6:
                self.wire((tx, ty), (tx, at) if horizontal else (at, ty))
            deg[along] = deg.get(along, 0) + 1
        for e in extra:
            deg[round(e, 4)] = deg.get(round(e, 4), 0) + 1
        pos = sorted(deg)
        pt = (lambda v: (v, at)) if horizontal else (lambda v: (at, v))
        for a, b in zip(pos, pos[1:]):
            self.wire(pt(a), pt(b))
        for i, v in enumerate(pos):
            if (i > 0) + (i < len(pos) - 1) + deg[v] >= 3:
                self.junction(*pt(v))
        return pos

    def label(self, net, x, y, angle=0):
        """Explicit net label, for naming a wire."""
        just = "left" if angle in (0, 90) else "right"
        self.items.append(
            f'\t(label "{net}"\n\t\t(at {_num(x)} {_num(y)} {angle})\n\t\t(effects\n\t\t\t(font\n'
            f'\t\t\t\t(size 1.27 1.27)\n\t\t\t)\n\t\t\t(justify {just} bottom)\n\t\t)\n'
            f'\t\t(uuid "{_uid(self.project, "label", net, x, y)}")\n\t)\n')

    def wire(self, *pts):
        """Polyline of wire segments through the given points."""
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            self.items.append(
                f'\t(wire\n\t\t(pts\n\t\t\t(xy {_num(x1)} {_num(y1)}) (xy {_num(x2)} {_num(y2)})\n\t\t)\n'
                f'\t\t(stroke\n\t\t\t(width 0)\n\t\t\t(type default)\n\t\t)\n'
                f'\t\t(uuid "{_uid(self.project, "wire", x1, y1, x2, y2)}")\n\t)\n')

    def junction(self, x, y):
        self.items.append(f'\t(junction\n\t\t(at {_num(x)} {_num(y)})\n\t\t(diameter 0)\n\t\t(color 0 0 0 0)\n'
                          f'\t\t(uuid "{_uid(self.project, "junction", x, y)}")\n\t)\n')

    def _pin_labels(self):
        """One label per labelled pin position, pointing away from the symbol bodies there."""
        angles = {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}
        for (net, x, y), bodies in self._labels.items():
            if len(bodies) == 1:
                bx, by = next(iter(bodies))
                out = (-bx, -by)
            else:
                out = next(d for d in [(0, -1), (-1, 0), (0, 1), (1, 0)] if d not in bodies)
            if is_power(net):
                self.power(net, x, y, out)
            else:
                self.label(net, x, y, angles[out])

    def _nc(self, x, y):
        key = (round(x, 3), round(y, 3))
        if key in self._ncs:
            return
        self._ncs.add(key)
        self.items.append(f'\t(no_connect\n\t\t(at {_num(x)} {_num(y)})\n'
                          f'\t\t(uuid "{_uid(self.project, "nc", *key)}")\n\t)\n')

    def text(self, s, x, y, size=1.27, bold=False):
        s = s.replace('"', '\\"').replace("\n", "\\n")
        b = "\n\t\t\t\t(bold yes)" if bold else ""
        self.items.append(
            f'\t(text "{s}"\n\t\t(exclude_from_sim no)\n\t\t(at {_num(x)} {_num(y)} 0)\n\t\t(effects\n'
            f'\t\t\t(font\n\t\t\t\t(size {size} {size}){b}\n\t\t\t)\n\t\t\t(justify left bottom)\n\t\t)\n'
            f'\t\t(uuid "{_uid(self.project, "text", s, x, y)}")\n\t)\n')

    def box(self, x1, y1, x2, y2):
        self.items.append(
            f'\t(rectangle\n\t\t(start {_num(x1)} {_num(y1)})\n\t\t(end {_num(x2)} {_num(y2)})\n'
            f'\t\t(stroke\n\t\t\t(width 0)\n\t\t\t(type dash)\n\t\t)\n\t\t(fill\n\t\t\t(type none)\n\t\t)\n'
            f'\t\t(uuid "{_uid(self.project, "box", x1, y1, x2, y2)}")\n\t)\n')

    def write(self, path):
        self._pin_labels()
        self._labels = {}
        out = (f'(kicad_sch\n\t(version 20260101)\n\t(generator "eeschema")\n\t(generator_version "10.0")\n'
               f'\t(uuid "{self.root}")\n\t(paper "{self.paper}")\n'
               f'\t(title_block\n\t\t(title "{self.title}")\n\t\t(date "{self.date}")\n\t\t(rev "{self.rev}")\n\t)\n'
               f'\t(lib_symbols\n')
        for blk in self.symbols.values():
            out += "\t\t" + blk.replace("\n\t", "\n\t\t") + "\n"
        out += "\t)\n" + "".join(self.items) + "".join(self.parts)
        out += '\t(sheet_instances\n\t\t(path "/"\n\t\t\t(page "1")\n\t\t)\n\t)\n\t(embedded_fonts no)\n)\n'
        with open(path, "w") as f:
            f.write(out)
        return path
