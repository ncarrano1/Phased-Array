"""Close the connections the autorouter left, then refill the pours. Run with KiCad's Python:

  .../python3 hardware/gen/finish.py array_board

Reads KiCad's DRC report. For each unrouted connection on a signal net it tries a straight or
L-shaped B.Cu track between the two nearest points, keeping 0.15 mm from every other net, and
reports any it cannot close. Ground vias that connect to nothing are removed.
"""
import json
import math
import os
import subprocess
import sys
import tempfile

import wx

_APP = wx.App(False)
import pcbnew  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
KICAD_CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
GAP, W = 0.13, 0.13                 # the board rules: 0.13 mm clearance, 0.127 mm minimum track

# Board name and revision, on the back silkscreen (the component side): (text, x, y, height mm).
# Bump REV for each board change sent to fabrication.
REV = "A"
LABELS = {
    "array_board": [(f"2.45 GHz PHASED ARRAY\nARRAY BOARD  REV {REV}", 125, 9, 2.0)],
    "detector_board": [(f"2.45 GHz PHASED ARRAY\nDETECTOR BOARD  REV {REV}", 45, 9, 1.5)],
    "coupons": [(f"THROUGH LINE  REV {REV}", 40, 16.5, 1.0),
                (f"PE44820 COUPON  REV {REV}", 40, 45.5, 1.0),
                (f"PHASED ARRAY COUPONS\nWILKINSON 1:4  REV {REV}", 18, 100, 1.2)],
}


def labels(board, name):
    for d in list(board.GetDrawings()):
        if isinstance(d, pcbnew.PCB_TEXT) and d.GetLayer() == pcbnew.B_SilkS and d.GetText().split("\n")[-1].find("REV") >= 0:
            board.Remove(d)
    for text, x, y, h in LABELS.get(name, []):
        t = pcbnew.PCB_TEXT(board)
        t.SetText(text)
        t.SetLayer(pcbnew.B_SilkS)
        t.SetMirrored(True)                       # reads correctly when the board is turned over
        t.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        t.SetTextSize(pcbnew.VECTOR2I(mm(h), mm(h)))
        t.SetTextThickness(mm(max(0.15, h * 0.15)))
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER)
        t.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
        board.Add(t)


def mm(v):
    return int(round(v * 1e6))


def drc(pcb, refill=False):
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "d.json")
        cmd = [KICAD_CLI, "pcb", "drc", "--format", "json", "--severity-all", "-o", out]
        if refill:
            cmd += ["--refill-zones", "--save-board", "--schematic-parity"]
        subprocess.run(cmd + [pcb], capture_output=True)
        return json.load(open(out))


def seg_dist(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def seg_seg(a, b, c, d):
    """Distance between two segments (sampled; segments here are short)."""
    n = max(2, int(math.hypot(b[0] - a[0], b[1] - a[1]) / 0.05))
    return min(seg_dist((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n), c, d) for k in range(n + 1))


def main(name):
    pcb = os.path.join(ROOT, "hardware", name, name + ".kicad_pcb")
    report = drc(pcb)
    board = pcbnew.LoadBoard(pcb)
    all_tracks = list(board.GetTracks())          # once: the wrapper is unreliable after edits
    obstacles = []                 # (net, kind, geometry, half-width, layers)
    ALL = {pcbnew.B_Cu, pcbnew.In1_Cu}
    for f in board.GetFootprints():
        for p in f.Pads():
            if not p.IsOnCopperLayer() and p.GetDrillSize().x == 0:
                continue
            layers = ALL if p.GetDrillSize().x > 0 else ({pcbnew.B_Cu} if p.IsOnLayer(pcbnew.B_Cu) else set())
            if not layers:
                continue
            bb = p.GetBoundingBox()
            obstacles.append((p.GetNetname(), "box", (bb.GetLeft() / 1e6, bb.GetTop() / 1e6,
                                                       bb.GetRight() / 1e6, bb.GetBottom() / 1e6), 0, layers))
    for t in all_tracks:
        if t.Type() == pcbnew.PCB_VIA_T:
            c = (t.GetPosition().x / 1e6, t.GetPosition().y / 1e6)
            obstacles.append((t.GetNetname(), "seg", (c, c), t.GetWidth(pcbnew.F_Cu) / 2e6, ALL))
        elif t.GetLayer() in ALL:
            obstacles.append((t.GetNetname(), "seg", ((t.GetStart().x / 1e6, t.GetStart().y / 1e6),
                                                      (t.GetEnd().x / 1e6, t.GetEnd().y / 1e6)), t.GetWidth() / 2e6,
                              {t.GetLayer()}))
    for z in board.Zones():                       # keepouts (patch areas) forbid In1 tracks and vias there
        if z.GetIsRuleArea():
            bb = z.GetBoundingBox()
            obstacles.append(("", "box", (bb.GetLeft() / 1e6, bb.GetTop() / 1e6, bb.GetRight() / 1e6,
                                          bb.GetBottom() / 1e6), 0, {pcbnew.In1_Cu}))

    def clear(a, b, netname, ends, layer=pcbnew.B_Cu, w=W):
        for n, kind, g, hw, layers in obstacles:
            if n == netname or layer not in layers:
                continue
            if kind == "box":
                l, t_, r, bt = g
                n_s = max(2, int(math.hypot(b[0] - a[0], b[1] - a[1]) / 0.05))
                for k in range(n_s + 1):
                    x = a[0] + (b[0] - a[0]) * k / n_s
                    y = a[1] + (b[1] - a[1]) * k / n_s
                    if math.hypot(max(l - x, 0, x - r), max(t_ - y, 0, y - bt)) < w / 2 + GAP:
                        return False
            elif seg_seg(a, b, *g) < w / 2 + hw + GAP:
                return False
        return True

    def add(path, netname, layer):
        for i in range(len(path) - 1):
            if math.hypot(path[i + 1][0] - path[i][0], path[i + 1][1] - path[i][1]) < 1e-3:
                continue
            t = pcbnew.PCB_TRACK(board)
            t.SetStart(pcbnew.VECTOR2I(mm(path[i][0]), mm(path[i][1])))
            t.SetEnd(pcbnew.VECTOR2I(mm(path[i + 1][0]), mm(path[i + 1][1])))
            t.SetWidth(mm(W))
            t.SetLayer(layer)
            t.SetNet(board.FindNet(netname))
            board.Add(t)
            obstacles.append((netname, "seg", (path[i], path[i + 1]), W / 2, {layer}))

    def add_via(c, netname, size=0.6, drill=0.3):
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(pcbnew.VECTOR2I(mm(c[0]), mm(c[1])))
        v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetDrill(mm(drill))
        v.SetWidth(pcbnew.F_Cu, mm(size))
        v.SetNet(board.FindNet(netname))
        board.Add(v)
        obstacles.append((netname, "seg", (c, c), size / 2, ALL))

    def via_ok(c, netname):
        return clear(c, c, netname, None, pcbnew.B_Cu, 0.6) and clear(c, c, netname, None, pcbnew.In1_Cu, 0.6)

    def escapes(p):
        """Via spots near a point: short stubs in the four directions."""
        for d in (0.9, 1.3, 1.8):
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                yield (p[0] + dx * d, p[1] + dy * d)

    def points(item, netname):
        """Candidate connection points of a reported item: pad centre, or track and via ends."""
        desc = item["description"]
        pos = (item["pos"]["x"], item["pos"]["y"])
        pts = []
        for t in all_tracks:
            if t.GetNetname() != netname:
                continue
            ends = [(t.GetPosition().x / 1e6, t.GetPosition().y / 1e6)] if t.Type() == pcbnew.PCB_VIA_T else \
                [(t.GetStart().x / 1e6, t.GetStart().y / 1e6), (t.GetEnd().x / 1e6, t.GetEnd().y / 1e6)]
            if any(math.hypot(e[0] - pos[0], e[1] - pos[1]) < 1e-3 for e in ends) or \
                    (t.Type() != pcbnew.PCB_VIA_T and seg_dist(pos, ends[0], ends[1]) < 1e-3):
                pts += ends
        return pts or [pos] if desc.startswith(("Track", "Via")) else [pos]

    added, failed = 0, []
    for u in report["unconnected_items"]:
        a_item, b_item = u["items"]
        netname = a_item["description"].split("[")[1].split("]")[0] if "[" in a_item["description"] else ""
        if netname in ("GND", ""):
            continue
        pa, pb = points(a_item, netname), points(b_item, netname)
        pairs = sorted(((p, q) for p in pa for q in pb), key=lambda pq: math.hypot(pq[0][0] - pq[1][0],
                                                                                   pq[0][1] - pq[1][1]))
        done = False
        for p, q in pairs[:4]:
            for path in ([p, q], [p, (q[0], p[1]), q], [p, (p[0], q[1]), q]):
                if all(clear(path[i], path[i + 1], netname, (p, q)) for i in range(len(path) - 1)):
                    add(path, netname, pcbnew.B_Cu)
                    added += 1
                    done = True
                    break
            if done:
                break
        if not done:                              # stub to a via at each end, L-shaped run on In1.Cu
            for p, q in pairs[:2]:
                for vp in escapes(p):
                    if not (clear(p, vp, netname, None) and via_ok(vp, netname)):
                        continue
                    for vq in escapes(q):
                        if not (clear(q, vq, netname, None) and via_ok(vq, netname)):
                            continue
                        for mid in ([vp, vq], [vp, (vq[0], vp[1]), vq], [vp, (vp[0], vq[1]), vq]):
                            if all(clear(mid[i], mid[i + 1], netname, None, pcbnew.In1_Cu) for i in range(len(mid) - 1)):
                                add([p, vp], netname, pcbnew.B_Cu)
                                add([q, vq], netname, pcbnew.B_Cu)
                                add_via(vp, netname)
                                add_via(vq, netname)
                                add(mid, netname, pcbnew.In1_Cu)
                                added += 1
                                done = True
                                break
                        if done:
                            break
                    if done:
                        break
                if done:
                    break
        if not done:
            failed.append(f"{netname}: {a_item['description'][:40]} <-> {b_item['description'][:40]}")
    removed = 0
    dangling = [(i["pos"]["x"], i["pos"]["y"]) for v in report["violations"] if v["type"] == "via_dangling"
                for i in v["items"]]
    for t in all_tracks:
        if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() == "GND":
            c = (t.GetPosition().x / 1e6, t.GetPosition().y / 1e6)
            if any(math.hypot(c[0] - d[0], c[1] - d[1]) < 1e-3 for d in dangling):
                board.Remove(t)
                removed += 1
    # A pour island with no via of its own reaches the inner ground only through whatever pads it
    # touches; give each such island a stitching via.
    stitched = 0
    gnd_vias = [(mm(g[0][0]), mm(g[0][1])) for n, kind, g, hw, layers in obstacles
                if n == "GND" and kind == "seg" and g[0] == g[1]]
    for z in board.Zones():
        if z.GetIsRuleArea() or z.GetNetname() != "GND" or z.GetLayer() != pcbnew.B_Cu:
            continue
        polys = z.GetFilledPolysList(pcbnew.B_Cu)
        for k in range(polys.OutlineCount()):
            outline = polys.Outline(k)
            if any(polys.Contains(pcbnew.VECTOR2I(int(x), int(y)), k) for x, y in gnd_vias):
                continue
            bb = outline.BBox()
            # candidate via spots on a 0.25 mm grid over the island, nearest its middle first: narrow
            # islands (between pads, around a chip) have room only in a few places
            cx, cy = (bb.GetLeft() + bb.GetRight()) / 2, (bb.GetTop() + bb.GetBottom()) / 2
            step = 250000
            cands = [(bb.GetLeft() + i * step, bb.GetTop() + j * step)
                     for i in range(int(bb.GetWidth() / step) + 1) for j in range(int(bb.GetHeight() / step) + 1)]
            cands.sort(key=lambda q: (q[0] - cx) ** 2 + (q[1] - cy) ** 2)
            # the smallest via the rules allow (0.45 mm, 0.25 mm hole), fully inside the pour
            for x, y in cands:
                pt = pcbnew.VECTOR2I(int(x), int(y))
                c = (pt.x / 1e6, pt.y / 1e6)
                inside = all(polys.Contains(pcbnew.VECTOR2I(pt.x + dx, pt.y + dy), k)
                             for dx, dy in ((0, 0), (250000, 0), (-250000, 0), (0, 250000), (0, -250000),
                                            (180000, 180000), (-180000, 180000), (180000, -180000), (-180000, -180000)))
                if inside and clear(c, c, "GND", None, pcbnew.B_Cu, 0.45) and clear(c, c, "GND", None, pcbnew.In1_Cu, 0.45):
                    add_via(c, "GND", 0.45, 0.25)
                    stitched += 1
                    break
            else:
                print(f"  no room for a via in a GND island at ({cx / 1e6:.1f}, {cy / 1e6:.1f}) mm")
    if stitched:
        print(f"  stitched {stitched} pour islands")
    for fp in board.GetFootprints():              # only reference and value belong on the silkscreen
        for fld in fp.GetFields():
            if fld.GetName() not in ("Reference", "Value"):
                fld.SetVisible(False)
    labels(board, name)
    pcbnew.SaveBoard(pcb, board)
    final = drc(pcb, refill=True)
    viol = [v for v in final["violations"] if not v["type"].startswith("silk")]
    print(f"{name}: closed {added}, removed {removed} dangling vias; now {len(viol)} non-silk violations, "
          f"{len(final['unconnected_items'])} unconnected, {len(final.get('schematic_parity', []))} parity issues")
    for f in failed:
        print("  could not close:", f)
    for v in viol:
        print("  ", v["type"], "|", " / ".join(i["description"][:60] for i in v["items"]))
    for u in final["unconnected_items"]:
        print("   UNCONN", " / ".join(i["description"][:60] for i in u["items"]))


if __name__ == "__main__":
    main(sys.argv[1])
