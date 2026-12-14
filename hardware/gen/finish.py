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
    "array_board": [(f"2.4 GHz PHASED ARRAY\nARRAY BOARD  REV {REV}", 125, 9, 2.0)],
    "detector_board": [(f"2.4 GHz PHASED ARRAY\nDETECTOR BOARD  REV {REV}", 45, 9, 1.5),
                       ("J3 IN: -10 dBm MAX", 61.0, 67.0, 1.0)],   # the LNA can overdrive the AD8318
    "coupons": [(f"THROUGH LINE  REV {REV}", 40, 16.5, 1.0),
                (f"PE44820 COUPON  REV {REV}", 40, 45.5, 1.0),
                (f"PHASED ARRAY COUPONS\nWILKINSON 1:4  REV {REV}", 18, 100, 1.2)],
}


def labels(board, name):
    for d in list(board.GetDrawings()):
        if isinstance(d, pcbnew.PCB_TEXT) and d.GetLayer() == pcbnew.B_SilkS:      # board-level text is all ours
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
    rule_areas = list(board.Zones()) + [z for f in board.GetFootprints() for z in f.Zones()]
    for z in rule_areas:                          # keepouts (patch areas) forbid tracks and vias there
        if z.GetIsRuleArea() and z.GetDoNotAllowTracks():
            lay = {L for L in ALL if z.GetLayerSet().Contains(L)}
            if not lay:
                continue
            bb = z.GetBoundingBox()
            obstacles.append(("", "box", (bb.GetLeft() / 1e6, bb.GetTop() / 1e6, bb.GetRight() / 1e6,
                                          bb.GetBottom() / 1e6), 0, lay))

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

    def add(path, netname, layer, w=W):
        for i in range(len(path) - 1):
            if math.hypot(path[i + 1][0] - path[i][0], path[i + 1][1] - path[i][1]) < 1e-3:
                continue
            t = pcbnew.PCB_TRACK(board)
            t.SetStart(pcbnew.VECTOR2I(mm(path[i][0]), mm(path[i][1])))
            t.SetEnd(pcbnew.VECTOR2I(mm(path[i + 1][0]), mm(path[i + 1][1])))
            t.SetWidth(mm(w))
            t.SetLayer(layer)
            t.SetNet(board.FindNet(netname))
            board.Add(t)
            obstacles.append((netname, "seg", (path[i], path[i + 1]), w / 2, {layer}))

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

    def island(pos, netname):
        """Every track end, via and pad centre of the copper island of netname that contains pos."""
        nodes, parent = [], []

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        def node(pt):
            nodes.append(pt)
            parent.append(len(parent))
            return len(nodes) - 1

        boxes = []
        for f in board.GetFootprints():
            for pd in f.Pads():
                if pd.GetNetname() == netname:
                    bb = pd.GetBoundingBox()
                    boxes.append((node((pd.GetPosition().x / 1e6, pd.GetPosition().y / 1e6)),
                                  (bb.GetLeft() / 1e6, bb.GetTop() / 1e6, bb.GetRight() / 1e6, bb.GetBottom() / 1e6)))
        for t in all_tracks:
            if t.GetNetname() != netname:
                continue
            if t.Type() == pcbnew.PCB_VIA_T:
                node((t.GetPosition().x / 1e6, t.GetPosition().y / 1e6))
            else:
                i = node((t.GetStart().x / 1e6, t.GetStart().y / 1e6))
                j = node((t.GetEnd().x / 1e6, t.GetEnd().y / 1e6))
                parent[find(i)] = find(j)
        for i, pi in enumerate(nodes):
            for j in range(i):
                if abs(pi[0] - nodes[j][0]) < 1e-3 and abs(pi[1] - nodes[j][1]) < 1e-3:
                    parent[find(i)] = find(j)
            for k, (l, t_, r, bt) in boxes:
                if l - 1e-3 <= pi[0] <= r + 1e-3 and t_ - 1e-3 <= pi[1] <= bt + 1e-3:
                    parent[find(i)] = find(k)
        start = min(range(len(nodes)), key=lambda i: math.hypot(nodes[i][0] - pos[0], nodes[i][1] - pos[1]))
        root = find(start)
        return [nodes[i] for i in range(len(nodes)) if find(i) == root]

    edges = board.GetBoardEdgesBoundingBox()
    EDGE = (edges.GetLeft() / 1e6, edges.GetTop() / 1e6, edges.GetRight() / 1e6, edges.GetBottom() / 1e6)

    def island_parts(pos, netname):
        """The copper island of netname nearest pos, as parts (layers, a, b, pad box or None)."""
        parts = []
        for f in board.GetFootprints():
            for pd in f.Pads():
                if pd.GetNetname() != netname:
                    continue
                lay = ALL if pd.GetDrillSize().x > 0 else ({pcbnew.B_Cu} if pd.IsOnLayer(pcbnew.B_Cu) else set())
                if lay:
                    c = (pd.GetPosition().x / 1e6, pd.GetPosition().y / 1e6)
                    bb = pd.GetBoundingBox()
                    parts.append((lay, c, c, (bb.GetLeft() / 1e6, bb.GetTop() / 1e6, bb.GetRight() / 1e6,
                                              bb.GetBottom() / 1e6)))
        for t in board.GetTracks():
            if t.GetNetname() != netname:
                continue
            if t.Type() == pcbnew.PCB_VIA_T:
                c = (t.GetPosition().x / 1e6, t.GetPosition().y / 1e6)
                parts.append((ALL, c, c, None))
            elif t.GetLayer() in ALL:
                parts.append(({t.GetLayer()}, (t.GetStart().x / 1e6, t.GetStart().y / 1e6),
                              (t.GetEnd().x / 1e6, t.GetEnd().y / 1e6), None))
        parent = list(range(len(parts)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        def touches(p, q):
            if not (p[0] & q[0]):
                return False
            for e in (p[1], p[2]):
                for f_ in (q[1], q[2]):
                    if abs(e[0] - f_[0]) < 1e-3 and abs(e[1] - f_[1]) < 1e-3:
                        return True
                if q[3] and q[3][0] - 1e-3 <= e[0] <= q[3][2] + 1e-3 and q[3][1] - 1e-3 <= e[1] <= q[3][3] + 1e-3:
                    return True
            return False

        for i in range(len(parts)):
            for j in range(i):
                if touches(parts[i], parts[j]) or touches(parts[j], parts[i]):
                    parent[find(i)] = find(j)
        if not parts:
            return []
        k0 = min(range(len(parts)), key=lambda k: min(math.hypot(e[0] - pos[0], e[1] - pos[1])
                                                         for e in (parts[k][1], parts[k][2])))
        root = find(k0)
        return [parts[k] for k in range(len(parts)) if find(k) == root]

    def maze(parts_a, parts_b, netname, w, pad_mm=12.0):
        """Grid router (0.1 mm) on B.Cu and In1.Cu with 0.6 mm vias, for a connection the router and
        the short fixes above could not make. Keeps the board clearance from every other net and the
        patch keepouts, then tidies the path into 0/45/90 degree runs. Returns True if it connected."""
        import heapq
        from array import array
        g, VR, slack, VIA_COST = 0.1, 0.3, 0.08, 1.5
        LAY = (pcbnew.B_Cu, pcbnew.In1_Cu)
        ends_a = [e for p in parts_a for e in (p[1], p[2])]
        ends_b = [e for p in parts_b for e in (p[1], p[2])]
        pa, pb = min(((p, q) for p in ends_a for q in ends_b),
                     key=lambda pq: math.hypot(pq[0][0] - pq[1][0], pq[0][1] - pq[1][1]))
        x0 = max(EDGE[0], min(pa[0], pb[0]) - pad_mm)
        y0 = max(EDGE[1], min(pa[1], pb[1]) - pad_mm)
        x1 = min(EDGE[2], max(pa[0], pb[0]) + pad_mm)
        y1 = min(EDGE[3], max(pa[1], pb[1]) + pad_mm)
        nx, ny = int((x1 - x0) / g) + 1, int((y1 - y0) / g) + 1
        N = nx * ny
        trk = [bytearray(N), bytearray(N)]
        via = bytearray(N)
        rt, rv = w / 2 + GAP + slack, VR + GAP + slack
        for j in range(ny):                       # board edge: 0.3 mm copper clearance
            y = y0 + j * g
            for i in range(nx):
                x = x0 + i * g
                e = min(x - EDGE[0], EDGE[2] - x, y - EDGE[1], EDGE[3] - y)
                if e < 0.3 + rt - GAP:
                    trk[0][j * nx + i] = trk[1][j * nx + i] = 1
                if e < 0.3 + rv - GAP:
                    via[j * nx + i] = 1
        for n, kind, geo, hw, layers in obstacles:
            if n == netname:
                if kind == "box":                 # no via in any pad, even the net's own (assembly)
                    l, t_, r, bt = geo
                    for j in range(max(0, int((t_ - rv - y0) / g)), min(ny - 1, int((bt + rv - y0) / g) + 1) + 1):
                        for i in range(max(0, int((l - rv - x0) / g)), min(nx - 1, int((r + rv - x0) / g) + 1) + 1):
                            x, y = x0 + i * g, y0 + j * g
                            if math.hypot(max(l - x, 0, x - r), max(t_ - y, 0, y - bt)) < VR + GAP:
                                via[j * nx + i] = 1
                continue
            ks = [k for k, L in enumerate(LAY) if L in layers]
            if not ks:
                continue
            if kind == "box":
                l, t_, r, bt = geo
                reach = rv
            else:
                (ax, ay), (bx, by) = geo
                l, t_, r, bt = min(ax, bx) - hw, min(ay, by) - hw, max(ax, bx) + hw, max(ay, by) + hw
                reach = rv
            i0, i1 = max(0, int((l - reach - x0) / g)), min(nx - 1, int((r + reach - x0) / g) + 1)
            j0, j1 = max(0, int((t_ - reach - y0) / g)), min(ny - 1, int((bt + reach - y0) / g) + 1)
            if i0 > i1 or j0 > j1:
                continue
            for j in range(j0, j1 + 1):
                y = y0 + j * g
                row = j * nx
                for i in range(i0, i1 + 1):
                    x = x0 + i * g
                    if kind == "box":
                        d = math.hypot(max(l - x, 0, x - r), max(t_ - y, 0, y - bt))
                    else:
                        d = seg_dist((x, y), (ax, ay), (bx, by)) - hw
                    if d < rv:
                        via[row + i] = 1
                        if d < rt:
                            for k in ks:
                                trk[k][row + i] = 1

        def cells_of(parts):
            out = {}
            for lay, a_, b_, box in parts:
                ks = [k for k, L in enumerate(LAY) if L in lay]
                if box:                           # any point well inside the pad is a connection
                    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
                    hx, hy = (box[2] - box[0]) * 0.35, (box[3] - box[1]) * 0.35
                    pts = [(x0 + i * g, y0 + j * g)
                           for i in range(max(0, int((cx - hx - x0) / g)), min(nx, int((cx + hx - x0) / g) + 2))
                           for j in range(max(0, int((cy - hy - y0) / g)), min(ny, int((cy + hy - y0) / g) + 2))
                           if abs(x0 + i * g - cx) <= hx and abs(y0 + j * g - cy) <= hy]
                    pts = [(p, p) for p in pts] or [((cx, cy), (cx, cy))]
                    seg = None
                else:
                    L_ = math.hypot(b_[0] - a_[0], b_[1] - a_[1])
                    m = max(1, int(L_ / (g / 2)))
                    pts = []
                    for s_ in range(m + 1):
                        e = (a_[0] + (b_[0] - a_[0]) * s_ / m, a_[1] + (b_[1] - a_[1]) * s_ / m)
                        pts.append((e, (x0 + round((e[0] - x0) / g) * g, y0 + round((e[1] - y0) / g) * g)))
                    seg = (a_, b_) if a_ != b_ else None
                for exact, c in pts:
                    i, j = round((c[0] - x0) / g), round((c[1] - y0) / g)
                    if 0 <= i < nx and 0 <= j < ny:
                        for k in ks:
                            if not trk[k][j * nx + i]:
                                out.setdefault(k * N + j * nx + i, (exact, seg))
            return out

        def split_at(seg, layer, pt):
            """Make pt an end of the existing track seg (a T joins best at shared ends)."""
            a_, b_ = seg
            if min(math.hypot(pt[0] - a_[0], pt[1] - a_[1]), math.hypot(pt[0] - b_[0], pt[1] - b_[1])) < 1e-3:
                return
            for t in board.GetTracks():
                if t.Type() == pcbnew.PCB_VIA_T or t.GetNetname() != netname or t.GetLayer() != layer:
                    continue
                s0 = (t.GetStart().x / 1e6, t.GetStart().y / 1e6)
                e0 = (t.GetEnd().x / 1e6, t.GetEnd().y / 1e6)
                if {(round(s0[0], 4), round(s0[1], 4)), (round(e0[0], 4), round(e0[1], 4))} != \
                        {(round(a_[0], 4), round(a_[1], 4)), (round(b_[0], 4), round(b_[1], 4))}:
                    continue
                t.SetEnd(pcbnew.VECTOR2I(mm(pt[0]), mm(pt[1])))
                n_ = pcbnew.PCB_TRACK(board)
                n_.SetStart(pcbnew.VECTOR2I(mm(pt[0]), mm(pt[1])))
                n_.SetEnd(pcbnew.VECTOR2I(mm(e0[0]), mm(e0[1])))
                n_.SetWidth(t.GetWidth())
                n_.SetLayer(layer)
                n_.SetNet(t.GetNet())
                n_.SetLocked(t.IsLocked())
                board.Add(n_)
                return

        src, dst = cells_of(parts_a), cells_of(parts_b)
        if not src or not dst:
            return False
        dist = array("d", [1e18]) * (2 * N)
        prev = array("i", [-1]) * (2 * N)
        heap = []
        for s_ in src:
            dist[s_] = 0.0
            heap.append((0.0, s_))
        heapq.heapify(heap)
        D = g * math.sqrt(2)
        moves = ((1, 0, g), (-1, 0, g), (0, 1, g), (0, -1, g), (1, 1, D), (1, -1, D), (-1, 1, D), (-1, -1, D))
        found = -1
        while heap:
            d, s_ = heapq.heappop(heap)
            if d > dist[s_]:
                continue
            if s_ in dst:
                found = s_
                break
            k, rem = divmod(s_, N)
            j, i = divmod(rem, nx)
            grid = trk[k]
            for di, dj, c in moves:
                ii, jj = i + di, j + dj
                if 0 <= ii < nx and 0 <= jj < ny:
                    r2 = jj * nx + ii
                    if not grid[r2]:
                        t2 = k * N + r2
                        nd = d + c
                        if nd < dist[t2]:
                            dist[t2] = nd
                            prev[t2] = s_
                            heapq.heappush(heap, (nd, t2))
            if not via[rem] and not trk[1 - k][rem]:
                t2 = (1 - k) * N + rem
                nd = d + VIA_COST
                if nd < dist[t2]:
                    dist[t2] = nd
                    prev[t2] = s_
                    heapq.heappush(heap, (nd, t2))
        if found < 0:
            return False
        path = []
        s_ = found
        while s_ >= 0:
            k, rem = divmod(s_, N)
            j, i = divmod(rem, nx)
            path.append((k, i, j))
            s_ = prev[s_]
        path.reverse()

        def clear_leg(k, p, q):
            n_s = max(abs(q[0] - p[0]), abs(q[1] - p[1]))
            for t in range(n_s + 1):
                i = p[0] + (q[0] - p[0]) * t // max(n_s, 1)
                j = p[1] + (q[1] - p[1]) * t // max(n_s, 1)
                if trk[k][j * nx + i]:
                    return False
            return True

        def legs(p, q):                           # 45 degree first, or straight first
            dx, dy = q[0] - p[0], q[1] - p[1]
            m = min(abs(dx), abs(dy))
            sx, sy = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
            return ([p, (p[0] + sx * m, p[1] + sy * m), q], [p, (q[0] - sx * m, q[1] - sy * m), q])

        runs, cur = [], [path[0]]
        for st in path[1:]:
            if st[0] != cur[-1][0]:
                runs.append(cur)
                cur = [st]
            else:
                cur.append(st)
        runs.append(cur)
        start_exact, start_seg = src[path[0][0] * N + path[0][2] * nx + path[0][1]]
        end_exact, end_seg = dst[found]
        if start_seg:
            split_at(start_seg, LAY[path[0][0]], start_exact)
        if end_seg:
            split_at(end_seg, LAY[path[-1][0]], end_exact)
        for ri, run in enumerate(runs):
            k = run[0][0]
            cells = [(c[1], c[2]) for c in run]
            out, a_ = [cells[0]], 0
            while a_ < len(cells) - 1:
                best, best_legs = a_ + 1, [cells[a_], cells[a_ + 1]]
                hi = min(len(cells) - 1, a_ + 400)
                for b_ in range(hi, a_ + 1, -1 if hi - a_ < 40 else -max(1, (hi - a_) // 40)):
                    ok = None
                    for lg in legs(cells[a_], cells[b_]):
                        if clear_leg(k, lg[0], lg[1]) and clear_leg(k, lg[1], lg[2]):
                            ok = lg
                            break
                    if ok:
                        best, best_legs = b_, ok
                        break
                out.extend(best_legs[1:])
                a_ = best
            pts_mm = [(x0 + i * g, y0 + j * g) for i, j in out]
            # the exact join points replace the grid point next to them, so no sub-grid stub is left
            if ri == 0:
                if len(pts_mm) > 1 and math.hypot(pts_mm[0][0] - start_exact[0], pts_mm[0][1] - start_exact[1]) < g:
                    pts_mm[0] = start_exact
                else:
                    pts_mm.insert(0, start_exact)
            if ri == len(runs) - 1:
                if len(pts_mm) > 1 and math.hypot(pts_mm[-1][0] - end_exact[0], pts_mm[-1][1] - end_exact[1]) < g:
                    pts_mm[-1] = end_exact
                else:
                    pts_mm.append(end_exact)
            clean = [pts_mm[0]]
            for p in pts_mm[1:]:
                if math.hypot(p[0] - clean[-1][0], p[1] - clean[-1][1]) > 1e-4:
                    clean.append(p)
            add(clean, netname, LAY[k], w)
            if ri < len(runs) - 1:
                vi, vj = runs[ri + 1][0][1], runs[ri + 1][0][2]
                add_via((x0 + vi * g, y0 + vj * g), netname)
        return True

    added, failed = 0, []
    for u in report["unconnected_items"]:
        a_item, b_item = u["items"]
        netname = a_item["description"].split("[")[1].split("]")[0] if "[" in a_item["description"] else ""
        if netname in ("GND", ""):
            continue
        pa, pb = points(a_item, netname), points(b_item, netname)
        pairs = sorted(((p, q) for p in pa for q in pb), key=lambda pq: math.hypot(pq[0][0] - pq[1][0],
                                                                                   pq[0][1] - pq[1][1]))
        # If the reported spots are boxed in, any nearby points of the same two islands will do.
        ia = island((a_item["pos"]["x"], a_item["pos"]["y"]), netname)
        ib = island((b_item["pos"]["x"], b_item["pos"]["y"]), netname)
        if ia and ib and set(ia) != set(ib):
            more = sorted(((p, q) for p in ia for q in ib), key=lambda pq: math.hypot(pq[0][0] - pq[1][0],
                                                                                     pq[0][1] - pq[1][1]))
            pairs = pairs[:4] + [pq for pq in more[:40] if pq not in pairs[:4]]
        done = False
        for p, q in pairs[:44]:
            for path in ([p, q], [p, (q[0], p[1]), q], [p, (p[0], q[1]), q]):
                if all(clear(path[i], path[i + 1], netname, (p, q)) for i in range(len(path) - 1)):
                    add(path, netname, pcbnew.B_Cu)
                    added += 1
                    done = True
                    break
            if done:
                break
        if not done:                              # stub to a via at each end, L-shaped run on In1.Cu
            for p, q in pairs[:12]:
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
        if not done:                              # last resort: the grid router, over the two islands
            parts_a = island_parts((a_item["pos"]["x"], a_item["pos"]["y"]), netname)
            parts_b = island_parts((b_item["pos"]["x"], b_item["pos"]["y"]), netname)
            widths = sorted(round(t.GetWidth() / 1e6, 3) for t in all_tracks
                            if t.GetNetname() == netname and t.Type() != pcbnew.PCB_VIA_T)
            w_net = max(set(widths), key=widths.count) if widths else 0.2
            w_net = min(max(w_net, 0.15), 0.25)
            if parts_a and parts_b and (maze(parts_a, parts_b, netname, w_net) or
                                        maze(parts_a, parts_b, netname, w_net, pad_mm=30.0)):
                added += 1
                done = True
                print(f"  grid-routed {netname} ({w_net} mm)")
        if not done:
            failed.append(f"{netname}: {a_item['description'][:40]} <-> {b_item['description'][:40]}")
    removed = 0
    seen_t = set()                                # the router sometimes leaves a track twice
    for t in list(board.GetTracks()):
        if t.Type() == pcbnew.PCB_VIA_T:
            continue
        key = (t.GetNetname(), t.GetLayer(), t.GetWidth(),
               tuple(sorted([(t.GetStart().x, t.GetStart().y), (t.GetEnd().x, t.GetEnd().y)])))
        if key in seen_t:
            board.Remove(t)
            removed += 1
        else:
            seen_t.add(key)
    dangling = [(i["pos"]["x"], i["pos"]["y"]) for v in report["violations"] if v["type"] == "via_dangling"
                for i in v["items"]]
    for t in all_tracks:                          # a via joined on one layer only does nothing: any net
        if t.Type() == pcbnew.PCB_VIA_T:
            c = (t.GetPosition().x / 1e6, t.GetPosition().y / 1e6)
            if any(math.hypot(c[0] - d[0], c[1] - d[1]) < 1e-3 for d in dangling):
                board.Remove(t)
                removed += 1
    # A track the router left with one end connected to nothing: remove it (DRC names it by its id)
    stubs = {i["uuid"] for v in report["violations"] if v["type"] == "track_dangling" for i in v["items"]}
    for t in all_tracks:
        if t.Type() != pcbnew.PCB_VIA_T and not t.IsLocked() and t.m_Uuid.AsString() in stubs:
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
    import silk                                   # reference designators: readable and DRC-clean
    moved, shrunk, hidden = silk.tidy(board)
    print(f"  silkscreen: moved {moved} references, shrank {shrunk}, hid {len(hidden)} {sorted(hidden)}")
    pcbnew.SaveBoard(pcb, board)
    final = drc(pcb, refill=True)
    for _ in range(12):                           # router stubs made of several short pieces: peel them off
        stubs = {i["uuid"] for v in final["violations"] if v["type"] == "track_dangling" for i in v["items"]}
        gone = [t for t in board.GetTracks() if t.Type() != pcbnew.PCB_VIA_T and not t.IsLocked()
                and t.m_Uuid.AsString() in stubs]
        if not gone:
            break
        for t in gone:
            board.Remove(t)
        removed += len(gone)
        pcbnew.SaveBoard(pcb, board)
        final = drc(pcb, refill=True)
    viol = [v for v in final["violations"] if not v["type"].startswith("silk")]
    print(f"{name}: closed {added}, removed {removed} duplicate tracks and dangling vias; now {len(viol)} non-silk violations, "
          f"{len(final['unconnected_items'])} unconnected, {len(final.get('schematic_parity', []))} parity issues")
    for f in failed:
        print("  could not close:", f)
    for v in viol:
        print("  ", v["type"], "|", " / ".join(i["description"][:60] for i in v["items"]))
    for u in final["unconnected_items"]:
        print("   UNCONN", " / ".join(i["description"][:60] for i in u["items"]))


if __name__ == "__main__":
    main(sys.argv[1])
