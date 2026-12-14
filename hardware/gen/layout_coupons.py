"""Test coupon panel layout. Run with KiCad's Python:

  /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 \\
      hardware/gen/layout_coupons.py

Three strips on one 80 x 120 mm panel, separated by V-cuts (drawn on User.1):
  top     through line, 50 mm between SMA centres
  middle  single PE44820 with the same lines in and out, and its control header
  bottom  the array board's 1:4 Wilkinson (same arm geometry) with five SMAs
Same stackup and layer use as the array board: microstrips on B.Cu over the In2.Cu ground.
"""
import sys

from layout_common import Layout, W50, W70, V, mm, pcbnew

W, H = 80.0, 120.0
CUT1, CUT2 = 20.0, 49.0                   # V-cut heights
ARM, ARM_GAP = 18.85, 0.75                # must match layout_array.py (ADS Momentum, Lv 18.10)
L = Layout("coupons", W, H, power_nets=["+3V3"])
PIN = {"THRU": ("J1", "1"), "PS_IN": ("J3", "1"), "PS_OUT": ("J4", "1"), "DIV_IN": ("J6", "1"),
       "DIV_A": ("TL1", "2"), "DIV_B": ("TL2", "2"), "OUT1": ("J7", "1"), "OUT2": ("J8", "1"),
       "OUT3": ("J9", "1"), "OUT4": ("J10", "1")}
N = {k: L.pins[p] for k, p in PIN.items()}
L.rf_nets = set(N.values())

# ---------------------------------------------------------------- through line
Y_T = 10.0
L.place("J1", 15.0, Y_T, 0)
L.place("J2", 65.0, Y_T, 0)

# ---------------------------------------------------------------- single phase shifter
Y_P = 33.0


def ps_ok():
    return L.pads_of("U1", N["PS_IN"])[0][0] < L.pads_of("U1", N["PS_OUT"])[0][0]


L.place_oriented("U1", 40.0, Y_P, ps_ok, rots=(0, 180))
dy = Y_P - L.pads_of("U1", N["PS_IN"])[0][1]
L.place("U1", 40.0, Y_P + dy, L.fp["U1"].GetOrientation().AsDegrees() - 180)
L.place("J3", 15.0, Y_P, 0)
L.place("J4", 65.0, Y_P, 0)
L.place("C1", 38.0, Y_P + dy - 4.6 if dy < 0 else Y_P + dy + 4.6, 90)
L.place("C2", 42.0, Y_P + dy - 4.6 if dy < 0 else Y_P + dy + 4.6, 90)
# control header beside the serial pins, on their side of the RF line, so no control line crosses it
sp = L.pads_of("U1", L.pins[("U1", "23")])[0]
L.place("J5", sp[0] - 14.0, 43.0 if sp[1] > Y_P else 25.0, 90)
L.place("R1", 52.0, 39.0, 90)

# ---------------------------------------------------------------- 1:4 Wilkinson
X_J1, X_J2 = 40.0, [20.0, 60.0]
Y_TOP = 62.0                               # output lines and second-stage arm tops
Y_J2 = Y_TOP + ARM - ARM_GAP
Y_S1 = Y_J2 + 3.5
Y_J1 = Y_S1 + ARM - ARM_GAP
L.place("J6", X_J1, Y_J1 + 9.0, 0)
for tl, x0, yj, jn in (("TL1", X_J1 - ARM_GAP, Y_J1, "DIV_IN"), ("TL2", X_J1 + ARM_GAP, Y_J1, "DIV_IN"),
                       ("TL3", X_J2[0] - ARM_GAP, Y_J2, "DIV_A"), ("TL4", X_J2[0] + ARM_GAP, Y_J2, "DIV_A"),
                       ("TL5", X_J2[1] - ARM_GAP, Y_J2, "DIV_B"), ("TL6", X_J2[1] + ARM_GAP, Y_J2, "DIV_B")):
    L.place_series(tl, x0, yj - 1.0, N[jn] if jn != "DIV_IN" else N["DIV_IN"], "bottom")
L.place_series("R2", X_J1, Y_S1, N["DIV_A"], "left")
L.place_series("R3", X_J2[0], Y_TOP, N["OUT1"], "left")
L.place_series("R4", X_J2[1], Y_TOP, N["OUT3"], "left")
SMA_X = [6.0, 34.0, 46.0, 74.0]
for i, ref in enumerate(("J7", "J8", "J9", "J10")):
    L.place(ref, SMA_X[i], Y_TOP - 8.0, 0)
L.check_placed()


def copper():
    L.seg(N["THRU"], L.pad("J1", 1), L.pad("J2", 1), W50)
    a = L.neck(N["PS_IN"], L.pads_of("U1", N["PS_IN"])[0], (-1, 0))
    L.route(N["PS_IN"], [L.pad("J3", 1), (L.pad("J3", 1)[0], a[1]), a], W50, 1.0)
    b = L.neck(N["PS_OUT"], L.pads_of("U1", N["PS_OUT"])[0], (1, 0))
    L.route(N["PS_OUT"], [b, (L.pad("J4", 1)[0], b[1]), L.pad("J4", 1)], W50, 1.0)

    def wilk(x0, yj, y_top, jn, tl_l, tl_r, n_l, n_r):
        for tl, side, n in ((tl_l, -1, n_l), (tl_r, 1, n_r)):
            L.route(jn, [(x0, yj), (x0 + side * ARM_GAP, yj), L.pads_of(tl, jn)[0]], W70, 0.4)
            L.seg(n, L.pads_of(tl, n)[0], (x0 + side * ARM_GAP, y_top), W70)
    wilk(X_J1, Y_J1, Y_S1, N["DIV_IN"], "TL1", "TL2", N["DIV_A"], N["DIV_B"])
    L.seg(N["DIV_IN"], L.pad("J6", 1), (X_J1, Y_J1), W50)
    for k, (side, name) in enumerate(((-1, "DIV_A"), (1, "DIV_B"))):
        L.route(N[name], [(X_J1 + side * ARM_GAP, Y_S1), (X_J2[k], Y_S1), (X_J2[k], Y_J2)], W50, 2.0)
    wilk(X_J2[0], Y_J2, Y_TOP, N["DIV_A"], "TL3", "TL4", N["OUT1"], N["OUT2"])
    wilk(X_J2[1], Y_J2, Y_TOP, N["DIV_B"], "TL5", "TL6", N["OUT3"], N["OUT4"])
    for i, ref in enumerate(("J7", "J8", "J9", "J10")):
        side = -1 if i % 2 == 0 else 1
        start = (X_J2[i // 2] + side * ARM_GAP, Y_TOP)
        L.route(N[f"OUT{i + 1}"], [start, (SMA_X[i], Y_TOP), L.pad(ref, 1)], W50, 1.5)


copper()
for y in (CUT1, CUT2):                     # V-cut lines across the whole panel
    ln = pcbnew.PCB_SHAPE(L.board, pcbnew.SHAPE_T_SEGMENT)
    ln.SetStart(V(-3, y))
    ln.SetEnd(V(W + 3, y))
    ln.SetLayer(pcbnew.User_1)
    ln.SetWidth(mm(0.2))
    L.board.Add(ln)
    t = pcbnew.PCB_TEXT(L.board)
    t.SetText("V-CUT")
    t.SetPosition(V(W + 8, y))
    t.SetLayer(pcbnew.User_1)
    L.board.Add(t)
    L.no_via.append((0, y - 1.2, W, y + 1.2))
    # JLCPCB wants copper 0.4 mm back from a V-cut: keep pours, tracks and vias 0.5 mm off the line on
    # every copper layer, so each strip keeps its own ground and the blade cuts only laminate
    k = pcbnew.ZONE(L.board)
    k.SetIsRuleArea(True)
    k.SetDoNotAllowZoneFills(True)
    k.SetDoNotAllowTracks(True)
    k.SetDoNotAllowVias(True)
    k.SetDoNotAllowPads(False)
    k.SetDoNotAllowFootprints(False)
    ls = pcbnew.LSET()
    for layer in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
        ls.AddLayer(layer)
    k.SetLayerSet(ls)
    k.SetZoneName(f"V-cut at y = {y:g} mm")
    ol = k.Outline()
    ol.NewOutline()
    for kx, ky in ((-1, y - 0.5), (W + 1, y - 0.5), (W + 1, y + 0.5), (-1, y + 0.5)):
        ol.Append(mm(kx), mm(ky))
    L.board.Add(k)
print("ground pads left to the pour:", L.ground_vias())
if "--no-route" in sys.argv:
    L.save()
    raise SystemExit("placed only")
L.route_all(copper, passes=15)
print("stitching vias:", L.pour_and_stitch(pitch=3.0))
print("saved", L.pcb)
