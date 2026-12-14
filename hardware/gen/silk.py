"""Place each part's reference designator where it is readable and DRC-clean. finish.py calls tidy().

For every footprint whose reference is on a silkscreen layer, try the current spot, then spots around
the part (above, below, left, right, at 0 and 90 degrees, then shifted along each side and a ring
further out). A spot counts if the text stays inside the board and clears every pad on that side
(exposed copper), every silkscreen line and the board's own text. References are then placed most
constrained first (fewest spots left), each at its best spot, and spots that collide with it are
struck from the others. 1 mm text is preferred, 0.8 mm is the fallback; a reference with no spot
left is hidden and listed.

Run alone (after finish.py has refilled the board):  .../python3 hardware/gen/silk.py array_board
"""
import os
import sys

import pcbnew

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
PAD_GAP = 0.15        # silk to exposed copper (JLCPCB minimum)
SILK_GAP = 0.10       # silk to silk
EDGE_GAP = 0.6        # text to board edge
SIZES = (1.0, 0.8)    # text heights tried, mm (JLCPCB minimum is 0.8 mm at 0.15 mm stroke)


def mm(v):
    return v / 1e6


def box(bb, grow=0.0):
    return (mm(bb.GetLeft()) - grow, mm(bb.GetTop()) - grow, mm(bb.GetRight()) + grow, mm(bb.GetBottom()) + grow)


def overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def tidy(board):
    """Returns (moved, shrunk, hidden list)."""
    silk_layers = {pcbnew.F_SilkS: pcbnew.F_Cu, pcbnew.B_SilkS: pcbnew.B_Cu}
    e = box(board.GetBoardEdgesBoundingBox())
    inner = (e[0] + EDGE_GAP, e[1] + EDGE_GAP, e[2] - EDGE_GAP, e[3] - EDGE_GAP)

    # fixed obstacles per silk layer: exposed pads on that side, all silkscreen graphics, board text
    fixed = {L: [] for L in silk_layers}
    for f in board.GetFootprints():
        for p in f.Pads():
            for L, cu in silk_layers.items():
                if p.IsOnLayer(cu) or p.GetDrillSize().x > 0:
                    fixed[L].append(box(p.GetBoundingBox(), PAD_GAP))
        for g in f.GraphicalItems():
            if g.GetLayer() in silk_layers and g.GetClass() == "PCB_SHAPE":
                fixed[g.GetLayer()].append(box(g.GetBoundingBox(), SILK_GAP))
    for d in board.GetDrawings():
        if d.GetLayer() in silk_layers:
            fixed[d.GetLayer()].append(box(d.GetBoundingBox(), SILK_GAP))

    refs = []
    for f in board.GetFootprints():
        r = f.Reference()
        if r.IsVisible() and r.GetLayer() in silk_layers:
            refs.append((f, r))

    def inside(bb):
        return bb[0] >= inner[0] and bb[1] >= inner[1] and bb[2] <= inner[2] and bb[3] <= inner[3]

    # Every reference's spots that clear the fixed obstacles, best first: (cost, pos, angle, size, box).
    options, start = {}, {}
    for f, r in refs:
        L = r.GetLayer()
        start[f.GetReference()] = (r.GetPosition(), r.GetTextAngleDegrees(), mm(r.GetTextHeight()),
                                   mm(r.GetTextWidth()), mm(r.GetTextThickness()))
        start_pos, start_ang, start_h, _, start_t = start[f.GetReference()]
        part = box(f.GetBoundingBox(False, False))
        cx, cy = (part[0] + part[2]) / 2, (part[1] + part[3]) / 2
        cands = []
        for si, size in enumerate(SIZES):
            r.SetTextHeight(pcbnew.FromMM(size))
            r.SetTextWidth(pcbnew.FromMM(size))
            r.SetTextThickness(pcbnew.FromMM(min(start_t, 0.15) if size < 1 else start_t))
            spots = [(start_pos, start_ang)] if size == start_h else []
            for ang in (0, 90):
                r.SetTextAngleDegrees(ang)
                r.SetPosition(pcbnew.VECTOR2I(0, 0))
                tb = box(r.GetBoundingBox())
                w, h = tb[2] - tb[0], tb[3] - tb[1]
                g = SILK_GAP + 0.15
                sides = [(cx, part[1] - h / 2 - g), (cx, part[3] + h / 2 + g),
                         (part[0] - w / 2 - g, cy), (part[2] + w / 2 + g, cy)]
                pts = list(sides)
                for shift in (0.6, -0.6, 1.2, -1.2, 2.0, -2.0, 2.8, -2.8, 3.6, -3.6):
                    pts += [(x + shift, y) if k < 2 else (x, y + shift) for k, (x, y) in enumerate(sides)]
                pts += [(x, y) for x in (part[0] - w / 2 - g, part[2] + w / 2 + g)
                        for y in (part[1] - h / 2 - g, part[3] + h / 2 + g)]
                for extra in (0.8, 1.6):                 # a second ring, a little further out
                    pts += [(cx, part[1] - h / 2 - g - extra), (cx, part[3] + h / 2 + g + extra),
                            (part[0] - w / 2 - g - extra, cy), (part[2] + w / 2 + g + extra, cy)]
                spots += [(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)), ang) for x, y in pts]
            for k, (pos, ang) in enumerate(spots):
                r.SetTextAngleDegrees(ang)
                r.SetPosition(pos)
                bb = box(r.GetBoundingBox())
                if inside(bb) and not any(overlap(bb, o) for o in fixed[L]):
                    cands.append((si * 1000 + k, pos, ang, size, box(r.GetBoundingBox(), SILK_GAP / 2)))
        options[f.GetReference()] = cands
    # restore every field before choosing (the loop above moved them)
    for f, r in refs:
        pos, ang, h, w, t = start[f.GetReference()]
        r.SetTextHeight(pcbnew.FromMM(h))
        r.SetTextWidth(pcbnew.FromMM(w))
        r.SetTextThickness(pcbnew.FromMM(t))
        r.SetTextAngleDegrees(ang)
        r.SetPosition(pos)

    # Most constrained first: place the reference with the fewest spots left at its best spot, then
    # drop every other reference's spots that collide with it.
    layer_of = {f.GetReference(): r.GetLayer() for f, r in refs}
    field = {f.GetReference(): r for f, r in refs}
    todo = set(options)
    moved, shrunk, hidden = 0, 0, []
    while todo:
        ref = min(todo, key=lambda q: (len(options[q]), q))
        todo.discard(ref)
        r = field[ref]
        if not options[ref]:
            r.SetVisible(False)
            hidden.append(ref)
            continue
        cost, pos, ang, size, bb = min(options[ref], key=lambda c: c[0])
        spos, sang, sh, sw, st = start[ref]
        r.SetTextHeight(pcbnew.FromMM(size))
        r.SetTextWidth(pcbnew.FromMM(size))
        r.SetTextThickness(pcbnew.FromMM(min(st, 0.15) if size < 1 else st))
        r.SetTextAngleDegrees(ang)
        r.SetPosition(pos)
        if (pos.x, pos.y, ang, size) != (spos.x, spos.y, sang, sh):
            moved += 1
        if size < sh:
            shrunk += 1
        for other in todo:
            if layer_of[other] == layer_of[ref]:
                options[other] = [c for c in options[other] if not overlap(c[4], bb)]
    return moved, shrunk, hidden


if __name__ == "__main__":
    import wx
    _app = wx.App(False)
    name = sys.argv[1]
    pcb = os.path.join(ROOT, "hardware", name, name + ".kicad_pcb")
    b = pcbnew.LoadBoard(pcb)
    m, s, h = tidy(b)
    pcbnew.SaveBoard(pcb, b)
    print(f"{name}: moved {m} references, shrank {s}, hid {len(h)} {sorted(h)}")
