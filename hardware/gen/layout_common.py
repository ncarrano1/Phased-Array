"""Shared PCB layout helpers for the board scripts (run with KiCad's Python).

A Layout reads the schematic netlist, places footprints, draws fixed copper
(RF lines, ground vias), sends the remaining nets to Freerouting on B.Cu and
In1.Cu, then pours ground on B.Cu, In1.Cu and In2.Cu and stitches it.
"""
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

import wx

_APP = wx.App(False)
import pcbnew  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
KICAD_CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
STD = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints"
LOCAL = os.path.join(ROOT, "hardware", "lib", "phased_array.pretty")
FREEROUTING = os.path.expanduser("~/.kicad-mcp/freerouting.jar")
VIA_D, VIA_DRILL = 0.6, 0.3       # no via hole is under 0.3 mm: JLCPCB charges extra below that
W50, W70 = 0.36, 0.17


def mm(v):
    return int(round(v * 1e6))


def V(x, y):
    return pcbnew.VECTOR2I(mm(x), mm(y))


def xy(vec):
    return vec.x / 1e6, vec.y / 1e6


def pkey(p):
    """Stable identity for a pad (SWIG returns a new Python object on every access)."""
    pos = p.GetPosition()
    return (p.GetParentFootprint().GetReference(), p.GetNumber(), pos.x, pos.y)


def seg_dist(px, py, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


CORNER_R = 3.0          # board corner radius, mm (mounting holes sit 4 mm in from each edge)
_3D = "${KICAD10_3DMODEL_DIR}/"
MODEL_SUB = {           # footprint model KiCad does not ship -> a model with the same body
    "USB_C_Receptacle_HRO_TYPE-C-31-M-12.step":
        "${KIPRJMOD}/../lib/phased_array.3dshapes/USB_C_Receptacle_HRO_TYPE-C-31-M-12.step",
    "Oscillator_SMD_Abracon_ASE-4Pin_3.2x2.5mm.step": _3D + "Crystal.3dshapes/Crystal_SMD_3225-4Pin_3.2x2.5mm.step",
    "LFCSP-16-1EP_4x4mm_P0.65mm_EP2.1x2.1mm.step":
        _3D + "Package_CSP.3dshapes/Analog_LFCSP-16-1EP_4x4mm_P0.65mm_EP2.1x2.1mm.step",
    "LFCSP-32-1EP_5x5mm_P0.5mm.step": _3D + "Package_CSP.3dshapes/LFCSP-32-1EP_5x5mm_P0.5mm_EP3.6x3.6mm.step",
    "QFN-32-1EP_5x5mm_P0.5mm_EP3.6x3.6mm.step": _3D + "Package_DFN_QFN.3dshapes/QFN-32-1EP_5x5mm_P0.5mm_EP3.7x3.7mm.step",
    "Texas_DSG0008A_WSON-8-1EP_2x2mm_P0.5mm_EP0.9x1.6mm.step":
        _3D + "Package_DFN_QFN.3dshapes/VDFN-8-1EP_2x2mm_P0.5mm_EP0.9x1.7mm.step",
}


class Layout:
    def __init__(self, name, width, height, rf_nets=(), power_nets=()):
        self.name = name
        self.proj = os.path.join(ROOT, "hardware", name)
        self.pcb = os.path.join(self.proj, name + ".kicad_pcb")
        self.sch = os.path.join(self.proj, name + ".kicad_sch")
        self.w, self.h = width, height
        self.rf_nets = set(rf_nets)
        self.keep_nets = set()              # drawn here and kept from the router, but not RF class
        self.power_nets = list(power_nets)
        self.no_via = []                    # rectangles (x1, y1, x2, y2) where no via may go (patches)
        self.fixed = []                     # hand-drawn copper, replayed by draw_fixed() after every routing round
        self.grounded = set()               # (ref, pad) of ground pads that fixed copper already takes to a via
        self.inner = set()                  # (start, end) of the tracks that are not on B.Cu
        self.comps, self.pins = self._netlist()
        self._new_board()

    # ------------------------------------------------------------ netlist and board
    def _netlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "n.xml")
            subprocess.run([KICAD_CLI, "sch", "export", "netlist", "--format", "kicadxml", "-o", path, self.sch],
                           check=True, capture_output=True)
            root = ET.parse(path).getroot()
        comps = {}
        for c in root.iter("comp"):
            props = {p.get("name"): p.get("value") for p in c.iter("property")}
            fields = {f.get("name"): (f.text or "") for f in c.iter("field")}
            comps[c.get("ref")] = {"value": c.findtext("value"), "footprint": c.findtext("footprint") or "",
                                   "fields": fields, "dnp": "dnp" in props, "uuid": c.findtext("tstamps") or ""}
        pins = {}
        for n in root.iter("net"):                  # names as KiCad stores them ("/ANT", "GND", ...)
            name = n.get("name")
            for pre in ("Net-(", "unconnected-("):  # automatic names escape "/" from pin names
                if name.startswith(pre):
                    name = pre + name[len(pre):].replace("/", "{slash}")
            for node in n.iter("node"):
                pins[(node.get("ref"), node.get("pin"))] = name
        return comps, pins

    def _new_board(self):
        self.board = pcbnew.BOARD()
        self.board.SetCopperLayerCount(4)
        self.nets, self.fp = {}, {}
        self.tracks, self.vias = [], []
        for n in sorted(set(self.pins.values())):
            self.net(n)
        self.outline(CORNER_R)

    def outline(self, r):
        """Board edge: a rectangle with corners rounded to radius r."""
        w, h, k = self.w, self.h, r * (1 - math.sqrt(0.5))
        for a, b in (((r, 0), (w - r, 0)), ((w, r), (w, h - r)), ((w - r, h), (r, h)), ((0, h - r), (0, r))):
            e = pcbnew.PCB_SHAPE(self.board, pcbnew.SHAPE_T_SEGMENT)
            e.SetStart(V(*a))
            e.SetEnd(V(*b))
            e.SetLayer(pcbnew.Edge_Cuts)
            e.SetWidth(mm(0.1))
            self.board.Add(e)
        for s, m, t in (((0, r), (k, k), (r, 0)), ((w - r, 0), (w - k, k), (w, r)),
                        ((w, h - r), (w - k, h - k), (w - r, h)), ((r, h), (k, h - k), (0, h - r))):
            e = pcbnew.PCB_SHAPE(self.board, pcbnew.SHAPE_T_ARC)
            e.SetArcGeometry(V(*s), V(*m), V(*t))
            e.SetLayer(pcbnew.Edge_Cuts)
            e.SetWidth(mm(0.1))
            self.board.Add(e)

    def net(self, name):
        if name not in self.nets:
            n = self.board.FindNet(name)
            if n is None:
                n = pcbnew.NETINFO_ITEM(self.board, name)
                self.board.Add(n)
            self.nets[name] = n
        return self.nets[name]

    def hole(self, ref, x, y):
        h = pcbnew.FootprintLoad(os.path.join(STD, "MountingHole.pretty"), "MountingHole_3.2mm_M3")
        h.SetReference(ref)
        h.SetPosition(V(x, y))
        h.SetAttributes(h.GetAttributes() | pcbnew.FP_BOARD_ONLY | pcbnew.FP_EXCLUDE_FROM_BOM
                        | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
        self.board.Add(h)

    def load(self, ref):
        lib, name = self.comps[ref]["footprint"].split(":")
        path = LOCAL if lib == "phased_array" else os.path.join(STD, lib + ".pretty")
        f = pcbnew.FootprintLoad(path, name)
        if f is None:
            raise RuntimeError(f"{ref}: footprint {lib}:{name} not found")
        c = self.comps[ref]
        f.SetReference(ref)
        f.SetValue(c["value"])
        f.SetFPID(pcbnew.LIB_ID(lib, name))
        if c["uuid"]:
            f.SetPath(pcbnew.KIID_PATH("/" + c["uuid"]))
        for key, val in c["fields"].items():
            if key in ("Footprint", "Reference", "Value"):
                continue
            try:
                f.SetField(key, val)
            except Exception:
                pass
        for fld in f.GetFields():                   # only reference and value on the silkscreen
            if fld.GetName() not in ("Reference", "Value"):
                fld.SetVisible(False)
        f.SetDNP(c["dnp"])
        models = list(f.Models())                   # library models that KiCad does not ship
        if any(os.path.basename(m.m_Filename) in MODEL_SUB for m in models):
            f.Models().clear()
            for m in models:
                n = pcbnew.FP_3DMODEL()
                n.m_Filename = MODEL_SUB.get(os.path.basename(m.m_Filename), m.m_Filename)
                n.m_Offset, n.m_Scale, n.m_Rotation, n.m_Show = m.m_Offset, m.m_Scale, m.m_Rotation, m.m_Show
                f.Add3DModel(n)
        self.board.Add(f)
        for p in f.Pads():
            key = (ref, p.GetNumber())
            if key in self.pins:
                p.SetNet(self.net(self.pins[key]))
        self.fp[ref] = f
        return f

    def place(self, ref, x, y, rot=0, bottom=True):
        """rot is the rotation as seen from the back for bottom-side parts."""
        f = self.fp.get(ref) or self.load(ref)
        f.SetPosition(V(x, y))
        if bottom and f.GetLayer() != pcbnew.B_Cu:
            f.Flip(f.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        f.SetOrientation(pcbnew.EDA_ANGLE((180 + rot) % 360 if bottom else rot, pcbnew.DEGREES_T))
        return f

    def pad(self, ref, num):
        for p in self.fp[ref].Pads():
            if p.GetNumber() == str(num):
                return xy(p.GetPosition())
        raise KeyError(f"{ref} pad {num}")

    def pads_of(self, ref, netname):
        """Pad positions of ref on a net, for parts whose pin order is not fixed."""
        return [xy(p.GetPosition()) for p in self.fp[ref].Pads() if p.GetNetname() == netname]

    def _others(self, ref, netname):
        return [xy(p.GetPosition()) for p in self.fp[ref].Pads() if p.GetNetname() != netname and p.GetNumber()]

    def place_series(self, ref, x, y, first_net, first="left"):
        """Two-pin part in a line; the pad on first_net sits on the given side."""
        horizontal = first in ("left", "right")
        for rot in ((0, 180) if horizontal else (90, 270)):
            self.place(ref, x, y, rot)
            a = self.pads_of(ref, first_net)[0]
            b = self._others(ref, first_net)[0]
            if {"left": a[0] < b[0], "right": a[0] > b[0], "top": a[1] < b[1], "bottom": a[1] > b[1]}[first]:
                return a, b
        raise RuntimeError(f"{ref}: cannot orient")

    def place_shunt(self, ref, x, line_y, line_net, down=True):
        """Two-pin part standing on a horizontal line at line_y; its other pad points down (or up)."""
        for rot in (90, 270):
            self.place(ref, x, line_y, rot)
            a = self.pads_of(ref, line_net)[0]
            b = self._others(ref, line_net)[0]
            if (b[1] > a[1]) == down:
                self.place(ref, x, line_y + (line_y - a[1]), rot)
                return self.pads_of(ref, line_net)[0], self._others(ref, line_net)[0]
        raise RuntimeError(f"{ref}: cannot orient")

    def place_oriented(self, ref, x, y, test, rots=(0, 90, 180, 270)):
        """Place an IC at the first rotation for which test() holds."""
        for rot in rots:
            self.place(ref, x, y, rot)
            if test():
                return rot
        raise RuntimeError(f"{ref}: no rotation satisfies the test")

    def at(self, ref, netname, x, y, toward):
        """Two-pad part with its pad on netname exactly at (x, y) and its other pad toward N, S, E or W."""
        dx, dy = {"N": (0, -1), "S": (0, 1), "E": (1, 0), "W": (-1, 0)}[toward]
        for rot in ((0, 180) if dx else (90, 270)):
            self.place(ref, x, y, rot)
            a = self.pads_of(ref, netname)[0]
            b = self._others(ref, netname)[0]
            if (b[0] - a[0]) * dx + (b[1] - a[1]) * dy > 0:
                self.place(ref, x + (x - a[0]), y + (y - a[1]), rot)
                return self.pads_of(ref, netname)[0], self._others(ref, netname)[0]
        raise RuntimeError(f"{ref}: cannot orient")

    def pad_len(self, ref):
        """Length of a chip part's pad along the part (0402 0.56, 0603 0.9, 0805 1.0 mm)."""
        fp = self.comps[ref]["footprint"]
        return 0.9 if "0603" in fp else (1.0 if "0805" in fp else (0.54 if "R_0402" in fp else 0.56))

    def side(self, ref, num):
        """Pad centre, the point where it ends on the outside of its package, and the outward direction."""
        f = self.fp[ref]
        fx, fy = xy(f.GetPosition())
        for p in f.Pads():
            if p.GetNumber() == str(num):
                px, py = xy(p.GetPosition())
                bb = p.GetBoundingBox()
                if abs(px - fx) > abs(py - fy):
                    o = (1 if px > fx else -1, 0)
                    end = ((bb.GetRight() if o[0] > 0 else bb.GetLeft()) / 1e6, py)
                    inner = ((bb.GetLeft() if o[0] > 0 else bb.GetRight()) / 1e6, py)
                else:
                    o = (0, 1 if py > fy else -1)
                    end = (px, (bb.GetBottom() if o[1] > 0 else bb.GetTop()) / 1e6)
                    inner = (px, (bb.GetTop() if o[1] > 0 else bb.GetBottom()) / 1e6)
                return (px, py), end, inner, o
        raise KeyError(f"{ref} pad {num}")

    def pin_cap(self, ref, num, cap, shift=0.0, gap=None, w=0.25):
        """Decoupling capacitor standing straight out from a supply pin, joined to it by fixed copper.

        Its supply pad sits gap beyond the end of the pin's pad (0.45 mm keeps the two courtyards
        apart), moved sideways by shift (along +x for
        pins on the top and bottom rows, +y for pins on the left and right) so a neighbouring pin keeps
        its way out. Returns the capacitor's (supply pad, ground pad) centres."""
        c, end, _inner, o = self.side(ref, num)
        net = self.pins[(ref, str(num))]
        t = (abs(o[1]), abs(o[0]))
        pad_len = self.pad_len(cap)
        if gap is None:
            gap = 0.45 if pad_len < 0.6 else 0.6
        x = end[0] + o[0] * (gap + pad_len / 2) + t[0] * shift
        y = end[1] + o[1] * (gap + pad_len / 2) + t[1] * shift
        a, b = self.at(cap, net, x, y, {(1, 0): "E", (-1, 0): "W", (0, 1): "S", (0, -1): "N"}[o])
        self.fix(net, [c, (end[0] - o[0] * 0.05, end[1] - o[1] * 0.05), a], w)
        return a, b

    def pin_via(self, ref, num, depth=0.6, lateral=0.0, w=0.2, d=0.5, drill=0.3):
        """Via under the body just inside a pin (packages with no exposed pad), with its track."""
        c, _end, inner, o = self.side(ref, num)
        net = self.pins[(ref, str(num))]
        t = (abs(o[1]), abs(o[0]))
        v = (inner[0] - o[0] * depth + t[0] * lateral, inner[1] - o[1] * depth + t[1] * lateral)
        self.fix(net, [c, inner, v], w)
        self.fix_via(net, v[0], v[1], d, drill)
        if net == "GND":
            self.grounded.add((ref, str(num)))
        return v

    def ldo(self, ref, x, y, rot, cin, couts, pitch=1.0):
        """SOT-23-5 regulator: input capacitor at pin 1, output capacitors at pin 5, EN tied to IN, all fixed
        copper. couts[0] stands at pin 5; the rest line up beside it toward pin 4 (not connected)."""
        self.place(ref, x, y, rot)
        vin, vout = self.pins[(ref, "1")], self.pins[(ref, "5")]
        a, _ = self.pin_cap(ref, 1, cin, w=0.3)
        p3 = self.pad(ref, 3)
        self.fix(vin, [a, (a[0], p3[1]), p3], 0.3)            # EN to IN, around the end of the ground pin
        self.pin_via(ref, 2, depth=0.475)                     # ground pin: via under the body
        p5, p4 = self.pad(ref, 5), self.pad(ref, 4)
        s = 1 if p4[1] > p5[1] else -1
        o = self.side(ref, 5)[3]
        b, _ = self.pin_cap(ref, 5, couts[0], w=0.3)
        last, y_next = b, b[1]
        for c in couts[1:]:
            big = "0603" in self.comps[c]["footprint"] or "0805" in self.comps[c]["footprint"]
            y_next += s * (pitch + (0.35 if big else 0.0))
            n, _ = self.at(c, vout, b[0] + o[0] * (self.pad_len(c) - self.pad_len(couts[0])) / 2, y_next,
                           "E" if o[0] > 0 else "W")
            self.fix(vout, [last, (last[0], n[1]), n], 0.3)
            last = n
            if big:
                y_next += s * 0.35

    def fix(self, netname, pts, w=0.25, layer=pcbnew.B_Cu):
        """Hand-drawn track through pts. Drawn by draw_fixed(); the router keeps it and routes on from it."""
        pts = [tuple(p) for p in pts]
        for a, b in zip(pts, pts[1:]):
            self.fixed.append(("seg", netname, a, b, w, layer))

    def fix_via(self, netname, x, y, d=VIA_D, drill=VIA_DRILL):
        self.fixed.append(("via", netname, x, y, d, drill))

    def gnd_via(self, ref, x, y, d=VIA_D, drill=VIA_DRILL, w=0.3):
        """Ground via at (x, y) for the ground pad of ref, with its track; ground_vias() then skips that pad."""
        f = self.fp[ref]
        for p in f.Pads():
            if p.GetNetname() == "GND":
                self.fix("GND", [xy(p.GetPosition()), (x, y)], min(w, p.GetSize().x / 1e6, p.GetSize().y / 1e6))
                self.grounded.add((ref, p.GetNumber()))
        self.fix_via("GND", x, y, d, drill)

    def draw_fixed(self):
        """Draw the fixed copper. Ground and RF nets are redrawn each round; on nets the router also
        routes, a track or via it handed back unchanged is not drawn twice."""
        same = lambda p, q: abs(p[0] - q[0]) < 1e-3 and abs(p[1] - q[1]) < 1e-3
        for item in self.fixed:
            if item[0] == "seg":
                _, net, a, b, w, layer = item
                if any(n == net and ((same(s, a) and same(e, b)) or (same(s, b) and same(e, a)))
                       for n, s, e, _w in self.tracks):
                    continue
                self.seg(net, a, b, w, layer)
            else:
                _, net, x, y, d, drill = item
                if any(n == net and abs(vx - x) < 1e-3 and abs(vy - y) < 1e-3 for n, vx, vy, _d in self.vias):
                    continue
                self.via(net, x, y, d, drill)

    def neck(self, netname, pad_xy, toward, length=1.0, w=0.25):
        """Narrow lead-in from a fine-pitch pad; returns the point where the full-width line starts."""
        end = (pad_xy[0] + toward[0] * length, pad_xy[1] + toward[1] * length)
        self.seg(netname, pad_xy, end, w)
        return end

    def check_placed(self):
        missing = sorted(set(self.comps) - set(self.fp))
        if missing:
            raise SystemExit(f"not placed: {missing}")

    # ------------------------------------------------------------ copper
    def seg(self, netname, a, b, w, layer=pcbnew.B_Cu):
        if math.hypot(b[0] - a[0], b[1] - a[1]) < 0.01:
            return
        t = pcbnew.PCB_TRACK(self.board)
        t.SetStart(V(*a))
        t.SetEnd(V(*b))
        t.SetWidth(mm(w))
        t.SetLayer(layer)
        t.SetNet(self.net(netname))
        t.SetLocked(True)
        self.board.Add(t)
        self.tracks.append((netname, tuple(a), tuple(b), w))
        if layer != pcbnew.B_Cu:
            self.inner.add((tuple(a), tuple(b)))

    def arc(self, netname, a, m, b, w, layer=pcbnew.B_Cu):
        t = pcbnew.PCB_ARC(self.board)
        t.SetStart(V(*a))
        t.SetMid(V(*m))
        t.SetEnd(V(*b))
        t.SetWidth(mm(w))
        t.SetLayer(layer)
        t.SetNet(self.net(netname))
        t.SetLocked(True)
        self.board.Add(t)
        self.tracks.append((netname, tuple(a), tuple(b), w))

    def route(self, netname, pts, w, r=1.0, layer=pcbnew.B_Cu):
        """Polyline with right-angle corners mitred over r on each leg (shrunk to fit short legs)."""
        pts = [tuple(p) for p in pts]
        cur = pts[0]
        for i in range(1, len(pts) - 1):
            p0, p, p1 = pts[i - 1], pts[i], pts[i + 1]
            d1 = (p[0] - p0[0], p[1] - p0[1])
            d2 = (p1[0] - p[0], p1[1] - p[1])
            l1, l2 = math.hypot(*d1), math.hypot(*d2)
            if l1 < 1e-9 or l2 < 1e-9:
                continue
            u1 = (d1[0] / l1, d1[1] / l1)
            u2 = (d2[0] / l2, d2[1] / l2)
            if abs(u1[0] * u2[1] - u1[1] * u2[0]) < 1e-6:
                continue
            rr = min(r, l1 / 2 if i > 1 else l1, l2 / 2 if i < len(pts) - 2 else l2)
            a = (p[0] - u1[0] * rr, p[1] - u1[1] * rr)
            b = (p[0] + u2[0] * rr, p[1] + u2[1] * rr)
            c = (a[0] + u2[0] * rr, a[1] + u2[1] * rr)
            k = rr / math.sqrt(2)
            m = (c[0] + (u1[0] - u2[0]) * k, c[1] + (u1[1] - u2[1]) * k)
            if math.hypot(a[0] - cur[0], a[1] - cur[1]) > 1e-6:
                self.seg(netname, cur, a, w, layer)
            # 45-degree mitre rather than an arc: the router sees arcs only as approximations
            self.seg(netname, a, b, w, layer)
            cur = b
        self.seg(netname, cur, pts[-1], w, layer)

    def via(self, netname, x, y, d=VIA_D, drill=VIA_DRILL, locked=True):
        v = pcbnew.PCB_VIA(self.board)
        v.SetPosition(V(x, y))
        v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetDrill(mm(drill))
        try:
            v.SetWidth(mm(d))
        except TypeError:
            v.SetWidth(pcbnew.F_Cu, mm(d))
        v.SetNet(self.net(netname))
        v.SetLocked(locked)
        self.board.Add(v)
        self.vias.append((netname, x, y, d))

    # ------------------------------------------------------------ clearance checks
    def _pads(self):
        out = []
        for f in self.board.GetFootprints():
            for p in f.Pads():
                if not p.IsOnCopperLayer() and p.GetDrillSize().x == 0:   # paste-only apertures
                    continue
                bb = p.GetBoundingBox()
                out.append((p.GetNetname(), bb.GetLeft() / 1e6, bb.GetTop() / 1e6, bb.GetRight() / 1e6,
                            bb.GetBottom() / 1e6, p))
        return out

    def free(self, x, y, r, ignore_pad=None, netname="GND"):
        if not (1.0 < x < self.w - 1.0 and 1.0 < y < self.h - 1.0):
            return False
        for x1, y1, x2, y2 in self.no_via:
            if x1 - r < x < x2 + r and y1 - r < y < y2 + r:
                return False
        for n, l, t, rr, b, p in self.padlist:
            if ignore_pad is not None and pkey(p) == pkey(ignore_pad):
                continue
            gap = 0.15 if n == netname else 0.2
            dx = max(l - x, 0, x - rr)
            dy = max(t - y, 0, y - b)
            if math.hypot(dx, dy) < r + gap:
                return False
        for n, a, b, w in self.tracks:
            gap = 0.0 if n == netname else (1.0 if n in self.rf_nets else 0.2)
            if seg_dist(x, y, a, b) < r + w / 2 + gap:
                return False
        for n, vx, vy, d in self.vias:
            if math.hypot(x - vx, y - vy) < r + d / 2 + 0.25:
                return False
        return True

    def stub_free(self, a, b, w, own_pad):
        """True if a ground stub from a to b keeps 0.15 mm from every pad of another net."""
        steps = max(2, int(math.hypot(b[0] - a[0], b[1] - a[1]) / 0.05))
        for k in range(steps + 1):
            x = a[0] + (b[0] - a[0]) * k / steps
            y = a[1] + (b[1] - a[1]) * k / steps
            for n, l, t, rr, bt, p in self.padlist:
                if n == "GND" or pkey(p) == pkey(own_pad):
                    continue
                if math.hypot(max(l - x, 0, x - rr), max(t - y, 0, y - bt)) < w / 2 + 0.15:
                    return False
        return True

    def seg_clear(self, a, b, w):
        """True if a ground stub on B.Cu from a to b keeps 0.15 mm from every B.Cu track of another net."""
        steps = max(2, int(math.hypot(b[0] - a[0], b[1] - a[1]) / 0.05))
        pts = [(a[0] + (b[0] - a[0]) * k / steps, a[1] + (b[1] - a[1]) * k / steps) for k in range(steps + 1)]
        for n, s, e, tw in self.tracks:
            if n != "GND" and (s, e) not in self.inner and any(seg_dist(x, y, s, e) < w / 2 + tw / 2 + 0.15 for x, y in pts):
                return False
        return True

    @staticmethod
    def _is_ep(f, p):
        """True for an exposed ground pad under a package: over 1.6 mm square, or an IC's 0.8 x 1.5 mm slab."""
        a, b = sorted((p.GetSize().x / 1e6, p.GetSize().y / 1e6))
        return a > 1.6 or (f.GetReference().startswith("U") and a >= 0.8 and b >= 1.5)

    def ground_vias(self):
        """A via beside every bottom-side ground pad (via arrays in exposed pads)."""
        self.padlist = self._pads()
        skipped, grounded = [], set()
        for f in self.board.GetFootprints():
            if f.GetLayer() != pcbnew.B_Cu:
                continue
            for p in f.Pads():
                if p.GetNetname() != "GND":
                    continue
                if (f.GetReference(), p.GetNumber()) in self.grounded:
                    grounded.add(pkey(p))                 # fixed copper already takes it to a via
                    continue
                if p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                    grounded.add(pkey(p))                 # through-hole pads reach every ground layer
                    continue
                cx, cy = xy(p.GetPosition())
                sx, sy = p.GetSize().x / 1e6, p.GetSize().y / 1e6
                if p.GetOrientation().AsDegrees() % 180 > 45:
                    sx, sy = sy, sx
                if self._is_ep(f, p):
                    # exposed pad: vias inside it, 1.2 mm apart on the large pads, closer on the small ones
                    pitch = 1.2 if min(sx, sy) >= 2.4 else (1.0 if min(sx, sy) > 1.6 else 0.8)
                    nx, ny = max(1, int(sx // pitch)), max(1, int(sy // pitch))
                    for i in range(nx):
                        for j in range(ny):
                            self.via("GND", cx + (i - (nx - 1) / 2) * pitch, cy + (j - (ny - 1) / 2) * pitch, 0.5, 0.3)
                    grounded.add(pkey(p))
                    continue
                fx, fy = xy(f.GetPosition())
                ep = [q for q in f.Pads() if q.GetNetname() == "GND" and self._is_ep(f, q)]
                if ep:                                  # pin of a package with an exposed ground pad:
                    skipped.append((f, p))              # tie it inward to the pad, keep the outside free
                    continue
                dirs = sorted([(1, 0), (-1, 0), (0, 1), (0, -1)],
                              key=lambda d: -((cx - fx) * d[0] + (cy - fy) * d[1]))
                done = False
                for dist in (0.55, 0.8, 1.1):
                    for d in dirs:
                        ext = (sx if d[0] else sy) / 2 + dist
                        vx, vy = cx + d[0] * ext, cy + d[1] * ext
                        if (self.free(vx, vy, VIA_D / 2, ignore_pad=p) and self.stub_free((cx, cy), (vx, vy), 0.3, p)
                                and self.seg_clear((cx, cy), (vx, vy), 0.3)):
                            self.via("GND", vx, vy)
                            self.seg("GND", (cx, cy), (vx, vy), min(0.3, min(sx, sy)))
                            grounded.add(pkey(p))
                            done = True
                            break
                    if done:
                        break
                if not done:
                    skipped.append((f, p))
        # No room for a via: tie the pad straight into a ground pad of the same part that is already
        # grounded (the exposed pad first, then pins that got a via), repeating until nothing changes.
        while True:
            progress, still = False, []
            for f, p in skipped:
                c0 = xy(p.GetPosition())
                cands = [q for q in f.Pads() if q is not p and q.GetNetname() == "GND" and pkey(q) in grounded]
                cands.sort(key=lambda q: (min(q.GetSize().x, q.GetSize().y) < mm(1.6),
                                          math.hypot(xy(q.GetPosition())[0] - c0[0], xy(q.GetPosition())[1] - c0[1])))
                for q in cands:
                    bb = q.GetBoundingBox()
                    lo_x, hi_x = bb.GetLeft() / 1e6, bb.GetRight() / 1e6
                    lo_y, hi_y = bb.GetTop() / 1e6, bb.GetBottom() / 1e6
                    c1 = (min(max(c0[0], lo_x + 0.1), hi_x - 0.1) if hi_x - lo_x > 0.2 else (lo_x + hi_x) / 2,
                          min(max(c0[1], lo_y + 0.1), hi_y - 0.1) if hi_y - lo_y > 0.2 else (lo_y + hi_y) / 2)
                    if math.hypot(c1[0] - c0[0], c1[1] - c0[1]) > 3.0:
                        continue
                    w = min(0.2, p.GetSize().x / 1e6, p.GetSize().y / 1e6)
                    saved = self.padlist
                    self.padlist = [e for e in saved if pkey(e[5]) != pkey(q)]
                    ok = self.stub_free(c0, c1, w, p) and self.seg_clear(c0, c1, w)
                    self.padlist = saved
                    if ok:
                        self.seg("GND", c0, c1, w)
                        grounded.add(pkey(p))
                        progress = True
                        break
                else:
                    still.append((f, p))
            skipped = still
            if not progress:
                break
        still = []                                  # last resort: an outward via after all
        for f, p in skipped:
            cx, cy = xy(p.GetPosition())
            sx, sy = p.GetSize().x / 1e6, p.GetSize().y / 1e6
            if p.GetOrientation().AsDegrees() % 180 > 45:
                sx, sy = sy, sx
            fx, fy = xy(f.GetPosition())
            dirs = sorted([(1, 0), (-1, 0), (0, 1), (0, -1)], key=lambda d: -((cx - fx) * d[0] + (cy - fy) * d[1]))
            for dist, d in ((dist, d) for dist in (0.55, 0.8, 1.1) for d in dirs):
                ext = (sx if d[0] else sy) / 2 + dist
                vx, vy = cx + d[0] * ext, cy + d[1] * ext
                if (self.free(vx, vy, VIA_D / 2, ignore_pad=p) and self.stub_free((cx, cy), (vx, vy), 0.3, p)
                        and self.seg_clear((cx, cy), (vx, vy), 0.3)):
                    self.via("GND", vx, vy)
                    self.seg("GND", (cx, cy), (vx, vy), min(0.3, min(sx, sy)))
                    break
            else:
                still.append((f, p))
        left = [f"{f.GetReference()}.{p.GetNumber()}" for f, p in still]
        return left

    # ------------------------------------------------------------ rules, routing, pours
    def configure_project(self):
        path = os.path.join(self.proj, self.name + ".kicad_pro")
        with open(path) as f:
            pro = json.load(f)
        base = dict(pro["net_settings"]["classes"][0])
        base.update(name="Default", clearance=0.13, track_width=0.2, via_diameter=VIA_D, via_drill=VIA_DRILL)
        power = dict(base, name="Power", clearance=0.13, track_width=0.5, priority=1)
        rf = dict(base, name="RF", clearance=0.13, track_width=W50, priority=0)
        pro["net_settings"]["classes"] = [base, power, rf]
        pro["net_settings"]["netclass_patterns"] = (
            [{"netclass": "Power", "pattern": n} for n in self.power_nets] +
            [{"netclass": "RF", "pattern": n} for n in sorted(self.rf_nets)])
        rules = pro["board"]["design_settings"]["rules"]
        rules.update(min_track_width=0.127, min_clearance=0.127, min_via_diameter=0.5,
                     min_through_hole_diameter=0.3, min_via_annular_width=0.1, min_copper_edge_clearance=0.3,
                     min_hole_clearance=0.2, min_hole_to_hole=0.25)
        with open(path, "w") as f:
            json.dump(pro, f, indent=2)
        with open(os.path.join(self.proj, self.name + ".kicad_dru"), "w") as f:
            f.write('(version 1)\n'
                    '# Ground pour keeps clear of microstrips so it does not change their impedance\n'
                    '(rule "rf_pour_clearance"\n  (constraint clearance (min 0.8mm))\n'
                    '  (condition "A.NetClass == \'RF\' && B.Type == \'Zone\'"))\n'
                    '# The patch footprint shorts its centre via to its own copper on purpose (net tie)\n'
                    '(rule "patch_short_via"\n  (constraint hole_clearance (min 0mm))\n  (constraint clearance (min 0mm))\n'
                    '  (condition "A.memberOfFootprint(\'AE*\') && B.memberOfFootprint(\'AE*\')"))\n'
                    '# Nothing but the patch on the front copper\n'
                    '(rule "no_front_routing"\n  (layer "F.Cu")\n  (constraint disallow track))\n')

    def save(self):
        """Save the board; KiCad also rewrites the project file, so put our rules back afterwards."""
        pcbnew.SaveBoard(self.pcb, self.board)
        self.configure_project()

    def autoroute(self, passes=25, save=True):
        """Route every net that is not fixed copper or ground. Returns the session file."""
        if save:
            self.save()
        ses_keep = os.path.join(self.proj, self.name + ".ses")
        with tempfile.TemporaryDirectory() as tmp:
            dsn, ses = os.path.join(tmp, "a.dsn"), os.path.join(tmp, "a.ses")
            # Export in a fresh process: this one still holds the project as it was before
            # configure_project() wrote the net classes, and would hand the router every net at the
            # default width.
            subprocess.run([sys.executable, "-c",
                            "import sys, wx; a = wx.App(False); import pcbnew; "
                            "pcbnew.ExportSpecctraDSN(pcbnew.LoadBoard(sys.argv[1]), sys.argv[2])", self.pcb, dsn],
                           check=True, capture_output=True)
            txt = open(dsn).read()
            for layer in ("F.Cu", "In2.Cu"):
                txt = re.sub(r"\(layer %s\s*\(type signal\)" % re.escape(layer), "(layer %s (type power)" % layer, txt)
            txt = re.sub(r"\(net GND\s*\(pins[^)]*\)\s*\)", "", txt)
            txt = re.sub(r"(\(class [^\n]*?)\sGND(?=[\s)])", r"\1", txt)
            open(dsn, "w").write(txt)
            r = subprocess.run(["java", "-jar", FREEROUTING, "-de", dsn, "-do", ses, "-mp", str(passes),
                                "--gui.enabled=false"], capture_output=True, text=True, timeout=3000)
            if not os.path.exists(ses):
                print(r.stdout[-2000:], r.stderr[-2000:])
                raise SystemExit("freerouting produced no session file")
            with open(ses) as f, open(ses_keep, "w") as g:
                g.write(f.read())
        return ses_keep

    def import_routes(self, ses, redraw):
        """Reload the placed board, take the router's tracks, and redraw the fixed copper with redraw()."""
        self.board = pcbnew.LoadBoard(self.pcb)
        pcbnew.ImportSpecctraSES(self.board, ses)
        self.fp = {f.GetReference(): f for f in self.board.GetFootprints()}
        self.nets = {}
        fixed = self.rf_nets | self.keep_nets | {"GND", ""}
        # Take the track list once: asking KiCad's wrapper again after removals is unreliable
        kept = []
        for t in list(self.board.GetTracks()):
            if t.GetNetname() in fixed:
                self.board.Remove(t)
                continue
            if t.Type() != pcbnew.PCB_VIA_T and t.GetWidth() < mm(0.15):
                t.SetWidth(mm(0.15))                # the router necks below the minimum at some pads
            kept.append(t)
        self.tracks, self.vias, self.inner = [], [], set()
        for t in kept:
            if t.Type() == pcbnew.PCB_VIA_T:
                self.vias.append((t.GetNetname(), *xy(t.GetPosition()), t.GetWidth(pcbnew.F_Cu) / 1e6))
            else:
                self.tracks.append((t.GetNetname(), xy(t.GetStart()), xy(t.GetEnd()), t.GetWidth() / 1e6))
                if t.GetLayer() != pcbnew.B_Cu:
                    self.inner.add((xy(t.GetStart()), xy(t.GetEnd())))
        redraw()
        return self.ground_vias()

    def route_all(self, redraw, passes=25, rounds=2):
        """Autoroute, then route again from the result to finish connections the first round left."""
        left = None
        for r in range(rounds):
            ses = self.autoroute(passes=passes if r == 0 else max(8, passes // 2))
            left = self.import_routes(ses, redraw)
            self.save()
        return left

    def pour_and_stitch(self, pitch=4.0):
        for layer in (pcbnew.B_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu):
            z = pcbnew.ZONE(self.board)
            z.SetLayer(layer)
            z.SetNet(self.net("GND"))
            ol = z.Outline()
            ol.NewOutline()
            for x, y in ((0.3, 0.3), (self.w - 0.3, 0.3), (self.w - 0.3, self.h - 0.3), (0.3, self.h - 0.3)):
                ol.Append(mm(x), mm(y))
            z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)          # no thermal reliefs
            z.SetMinThickness(mm(0.2))
            z.SetLocalClearance(mm(0.25))
            z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
            self.board.Add(z)
        self.padlist = self._pads()
        n = 0
        y = 2.5
        while y < self.h - 1:
            x = 2.5
            while x < self.w - 1:
                if self.free(x, y, VIA_D / 2):
                    self.via("GND", x, y)
                    n += 1
                x += pitch
            y += pitch
        pcbnew.ZONE_FILLER(self.board).Fill(self.board.Zones())
        self.save()
        return n
