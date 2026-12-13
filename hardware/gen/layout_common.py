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
VIA_D, VIA_DRILL = 0.6, 0.3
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
                if p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                    grounded.add(pkey(p))                 # through-hole pads reach every ground layer
                    continue
                cx, cy = xy(p.GetPosition())
                sx, sy = p.GetSize().x / 1e6, p.GetSize().y / 1e6
                if p.GetOrientation().AsDegrees() % 180 > 45:
                    sx, sy = sy, sx
                if min(sx, sy) > 1.6:
                    nx, ny = max(1, int(sx // 1.2)), max(1, int(sy // 1.2))
                    for i in range(nx):
                        for j in range(ny):
                            self.via("GND", cx + (i - (nx - 1) / 2) * 1.2, cy + (j - (ny - 1) / 2) * 1.2, 0.5, 0.25)
                    grounded.add(pkey(p))
                    continue
                fx, fy = xy(f.GetPosition())
                ep = [q for q in f.Pads() if q.GetNetname() == "GND" and min(q.GetSize().x, q.GetSize().y) > mm(1.6)]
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
                        if self.free(vx, vy, VIA_D / 2, ignore_pad=p) and self.stub_free((cx, cy), (vx, vy), 0.3, p):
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
                    ok = self.stub_free(c0, c1, w, p)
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
                if self.free(vx, vy, VIA_D / 2, ignore_pad=p) and self.stub_free((cx, cy), (vx, vy), 0.3, p):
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
        rules.update(min_track_width=0.127, min_clearance=0.127, min_via_diameter=0.45,
                     min_through_hole_diameter=0.25, min_via_annular_width=0.1, min_copper_edge_clearance=0.3,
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
            b = pcbnew.LoadBoard(self.pcb)
            pcbnew.ExportSpecctraDSN(b, dsn)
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
        self.tracks, self.vias = [], []
        for t in kept:
            if t.Type() == pcbnew.PCB_VIA_T:
                self.vias.append((t.GetNetname(), *xy(t.GetPosition()), t.GetWidth(pcbnew.F_Cu) / 1e6))
            else:
                self.tracks.append((t.GetNetname(), xy(t.GetStart()), xy(t.GetEnd()), t.GetWidth() / 1e6))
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
