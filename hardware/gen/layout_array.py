"""Array board layout. Run with KiCad's Python:

  /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 \\
      hardware/gen/layout_array.py            (--no-route: stop after placement and RF copper;
                                               --rounds N: more Freerouting rounds, default 2)

Builds hardware/array_board/array_board.kicad_pcb from the schematic netlist. The RF path is drawn
here and is the same on every run; every other net is routed by Freerouting on B.Cu and In1.Cu.

Layer use (JLC04161H-7628):
  F.Cu    patches only
  In1.Cu  ground, cleared under each patch; also carries routed signals
  In2.Cu  solid ground: reference for the B.Cu microstrips and for the patches
  B.Cu    all parts, RF microstrips, routing, ground pour

Patch size and feed offset are the HFSS design. The divider arm length is the ADS Momentum design:
arm tops Lv = ARM - ARM_GAP = 18.10 mm above each junction (sim/ads/build_wilk_em.py).
"""
import sys

from layout_common import Layout, W50, W70, xy, pcbnew

BOARD_W, BOARD_H = 250.0, 110.0
XC = [33.2, 94.4, 155.6, 216.8]          # patch centres, 61.2 mm pitch
YP = 30.0                                # patch centre row
FEED = 7.5                               # feed offset toward +y (must match gen_footprints.py)
PATCH_W, PATCH_L = 36.7, 28.22
ARM = 18.85                              # Lv 18.10 + ARM_GAP: ADS Momentum, centred at 2.41 GHz
ARM_GAP = 0.75                           # half spacing of a Wilkinson arm pair
Y_RF = 54.0                              # height of the phase shifters' RF pins
Y_J2 = Y_RF + ARM - ARM_GAP              # second-stage junctions
Y_S1 = 74.0                              # first-stage outputs
Y_J1 = Y_S1 + ARM - ARM_GAP              # first-stage junction
X_J1 = BOARD_W / 2
X_J2 = [(XC[0] + XC[1]) / 2, (XC[2] + XC[3]) / 2]
Y_CHAIN = 96.0                           # synthesizer -> filters -> pad -> divider
POWER = ["VBUS", "+5V", "+5V_RF", "+5V_MOT", "+3V3", "+3V3_RF", "+3V3_VCO", "*STEP_OUT*"]

L = Layout("array_board", BOARD_W, BOARD_H, power_nets=POWER)
# RF nets by one of their pins (wired nets without a label carry KiCad's automatic names)
PIN = {"RFOUT_P": ("U5", "12"), "RFOUT_N": ("U5", "13"), "RFN_T": ("R20", "1"), "RF_SYN": ("FL1", "2"),
       "RF_F1": ("FL1", "5"), "RF_PAD": ("FL2", "2"), "RF_F2": ("FL2", "5"), "RF_DIV_IN": ("TL1", "1"),
       "RF_EXT": ("J4", "1"), "DIV_A": ("TL1", "2"), "DIV_B": ("TL2", "2")}
for i in range(4):
    PIN[f"PS{i + 1}_IN"] = (f"U{6 + i}", "18")
    PIN[f"ANT{i + 1}"] = (f"U{6 + i}", "7")
N = {k: L.pins[p] for k, p in PIN.items()}
L.rf_nets = set(N.values())
for x in XC:
    L.no_via.append((x - PATCH_W / 2 - 1, YP - PATCH_L / 2 - 1, x + PATCH_W / 2 + 1, YP + PATCH_L / 2 + 1))
for i, (hx, hy) in enumerate([(4, 4), (BOARD_W - 4, 4), (4, BOARD_H - 4), (BOARD_W - 4, BOARD_H - 4),
                              (X_J1 - 20, BOARD_H - 5), (X_J1 + 32, BOARD_H - 5)]):
    L.hole(f"H{i + 1}", hx, hy)

# ================================================================ placement
for i, x in enumerate(XC):
    L.place(f"AE{i + 1}", x, YP + FEED, 0, bottom=False)

# Phase shifters: RF2 faces its divider arm, RF1 faces its patch; both RF pins on Y_RF.
# Shifters 1 and 3 have the divider to their right, 2 and 4 to their left; the four paths mirror.
for i in range(4):
    u = f"U{6 + i}"
    divider_right = i % 2 == 0
    x = XC[i] + (4.45 if divider_right else -4.45)

    def ok(u=u, right=divider_right, n=i + 1):
        rf2 = L.pads_of(u, N[f"PS{n}_IN"])[0]
        rf1 = L.pads_of(u, N[f"ANT{n}"])[0]
        return abs(rf1[1] - rf2[1]) < 0.01 and ((rf2[0] > rf1[0]) == right)
    L.place_oriented(u, x, Y_RF, ok, rots=(0, 180))
    dy = Y_RF - L.pads_of(u, N[f"ANT{i + 1}"])[0][1]
    L.place(u, x, Y_RF + dy, L.fp[u].GetOrientation().AsDegrees() - 180)
    cx, cy = x, Y_RF + dy
    s = 1 if cy < Y_RF else -1                     # decoupling on the side away from the RF pins
    L.place(f"C{42 + 2 * i}", cx - 1.0, cy - 4.6 * s, 90)
    L.place(f"C{43 + 2 * i}", cx + 1.0, cy - 4.6 * s, 90)

# Divider net ties sit on each arm 1 mm above its junction, where the arms are 1.5 mm apart.
# Below a tie the copper is the junction net; above it, the arm's own net.
TIE_UP = 1.0
for tl, x0, yj, jn in (("TL1", X_J1 - ARM_GAP, Y_J1, "RF_DIV_IN"), ("TL2", X_J1 + ARM_GAP, Y_J1, "RF_DIV_IN"),
                       ("TL3", X_J2[0] - ARM_GAP, Y_J2, "DIV_A"), ("TL4", X_J2[0] + ARM_GAP, Y_J2, "DIV_A"),
                       ("TL5", X_J2[1] - ARM_GAP, Y_J2, "DIV_B"), ("TL6", X_J2[1] + ARM_GAP, Y_J2, "DIV_B")):
    L.place_series(tl, x0, yj - TIE_UP, N[jn], "bottom")
# Wilkinson resistors across the arm ends
L.place_series("R26", X_J1, Y_S1, N["DIV_A"], "left")
L.place_series("R27", X_J2[0], Y_RF, N["PS1_IN"], "left")
L.place_series("R28", X_J2[1], Y_RF, N["PS3_IN"], "left")

# ---- left: USB, power, microcontroller, stepper, home sensor
P = L.place
P("J1", 20, BOARD_H - 3.65, 0)
P("U1", 20, 96, 0)
P("R1", 14.5, 98, 90)
P("R2", 25.5, 98, 90)
P("F1", 31, 103, 90)
P("C1", 35, 103, 90)
P("C2", 37.5, 103, 90)
P("U3", 36, 94, 0)
P("C6", 31.5, 94, 90)
P("C7", 40, 94, 90)
P("C8", 42.5, 94, 90)
P("R3", 46, 94, 90)
P("D1", 48.5, 94, 90)
P("FB2", 43, 103, 90)
P("C9", 46, 103, 90)
P("C10", 48.5, 103, 90)
P("C11", 51, 103, 90)
P("J3", 60, BOARD_H - 6, 0)
P("R10", 56, 97, 90)
P("R11", 59, 97, 0)
P("C20", 62.5, 97, 90)
P("J5", 82, BOARD_H - 6, 0)
P("U10", 82, 95, 90)
L.place_oriented("U4", 70, 86, lambda: L.pad("U4", 7)[0] < 70)        # NRST toward the reset parts
for i in range(7):
    P(f"C{12 + i}", 64 + 2.0 * i, 78.7, 90)
P("J2", 46, 83, 0)
P("SW1", 54, 82.5, 0)
n7 = L.pad("U4", 7)                           # reset capacitor right beside the NRST pin
L.place_series("C19", n7[0] - 3.2, n7[1], L.pins[("U4", "7")], "right")
P("SW2", 54, 88, 0)
P("R4", 58.5, 88, 90)
P("J6", 101, 82, 90)
P("R9", 95, 88, 90)
P("R5", 77, 79.5, 90)
P("D2", 79.5, 79.5, 90)

# ---- right: synthesizer with its RF outputs facing down, reference, supply, RF chain
L.place_oriented("U5", 176, 88, lambda: L.pad("U5", 12)[1] > 89.5)
P("Y1", 190, 82, 0)
P("C38", 194, 82, 90)
P("R17", 185, 82, 0)
P("C39", 181.5, 82, 0)
for i, ref in enumerate(["C24", "C25", "C26", "C27", "C28", "C29", "C30", "C31"]):
    P(ref, 166 + 2.6 * i, 80.0, 90)
P("FB3", 189, 88, 90)
P("C21", 192, 88, 90)
P("C22", 192, 91, 90)
P("C23", 189, 91.5, 90)
# Bias parts each just outside its own pin, in pin order along that side, signal pad toward the chip
ux, uy = L.fp["U5"].GetPosition().x / 1e6, L.fp["U5"].GetPosition().y / 1e6
bias = [("C34", 19), ("R12", 22), ("C32", 23), ("C33", 24), ("VTUNE", 20)]   # VTUNE keeps a slot free
pins = {ref: L.pad("U5", n) for ref, n in bias}
SLOT = {}
horiz = abs(pins["C34"][0] - ux) > abs(pins["C34"][1] - uy)      # the side is left/right of the chip
order = sorted(bias, key=lambda rn: pins[rn[0]][1] if horiz else pins[rn[0]][0])
mid = sum(pins[r][1] if horiz else pins[r][0] for r, _ in bias) / len(bias)
for k, (ref, n) in enumerate(order):                               # fanned out to 1.3 mm pitch
    px, py = pins[ref]
    along = mid + (k - (len(order) - 1) / 2) * 1.3
    SLOT[ref] = along
    if ref == "VTUNE":
        continue
    net = L.pins[("U5", str(n))]
    if horiz:
        out = 1 if px > ux else -1
        L.place_series(ref, px + out * 3.5, along, net, "left" if out > 0 else "right")
    else:
        out = 1 if py > uy else -1
        L.place_series(ref, along, py + out * 3.5, net, "top" if out > 0 else "bottom")
mx, my = L.pad("U5", 30)                      # MUXOUT test pad just outside its pin
P("TP1", mx, my + (-2.6 if my < L.fp["U5"].GetPosition().y / 1e6 else 2.6), 0)
P("R13", 158.5, 84, 90)
P("R14", 158.5, 87.5, 90)
# Loop filter, drawn as fixed copper. The flip puts CPout (pin 7) and VTUNE (pin 20) on opposite
# sides of the chip: C35, R15 and C36 stand on a short line from pin 7; the charge-pump net then
# drops through a via and crosses under the chip on In1.Cu (shielded by the In2.Cu ground) to R16
# and C37, which sit beside pin 20 in the slot left free among the bias parts. The exposed-pad vias
# are on a 1.2 mm pitch so the crossing clears them.
CP, VT = L.pad("U5", 7), L.pad("U5", 20)
N["CP_OUT"], N["VTUNE"], N["LF_RC"] = L.pins[("U5", "7")], L.pins[("U5", "20")], L.pins[("C36", "1")]
L.keep_nets |= {N["CP_OUT"], N["VTUNE"], N["LF_RC"]}
O_CP = 1 if CP[0] > ux else -1
O_VT = 1 if VT[0] > ux else -1
Y_VT = SLOT["VTUNE"]
L.place_shunt("C35", CP[0] + O_CP * 2.6, CP[1], N["CP_OUT"], down=False)
L.place_shunt("R15", CP[0] + O_CP * 4.2, CP[1], N["CP_OUT"], down=False)
rb = L.pads_of("R15", N["LF_RC"])[0]
L.place_shunt("C36", rb[0], rb[1] - 2.0, N["LF_RC"], down=False)      # 1206: stands above R15
X_CPV = CP[0] + O_CP * 5.8                       # charge-pump via, CP side
L.place_shunt("C37", VT[0] + O_VT * 6.6, Y_VT, N["VTUNE"], down=False)
L.place_series("R16", VT[0] + O_VT * 8.6, Y_VT, N["VTUNE"], "right" if O_VT < 0 else "left")
X_VTV = VT[0] + O_VT * 10.4                      # charge-pump via, VTUNE side
P("FB1", 210, 96, 90)
P("C3", 213, 96, 90)
P("U2", 220, 96, 0)
P("C4", 225, 96, 90)
P("C5", 227.5, 96, 90)
# A+ output: down from pin 12 to the chain line, pull-up R18 standing on it, then C40 and the filters
p12, p13 = L.pad("U5", 12), L.pad("U5", 13)
NDIR = 1 if p13[0] > p12[0] else -1               # A- leaves toward this side, away from the A+ line
Y_N = p12[1] + 1.4
L.place_shunt("R18", p12[0] - 3.0, Y_CHAIN, N["RFOUT_P"], down=False)
L.place_series("C40", p12[0] - 6.0, Y_CHAIN, N["RFOUT_P"], "right")
FL1_X = p12[0] - 11.0
# filters: the pad on the incoming net faces right, toward the synthesizer
L.place_oriented("FL1", FL1_X, Y_CHAIN, lambda: L.pads_of("FL1", N["RF_SYN"])[0][0] > L.pads_of("FL1", N["RF_F1"])[0][0],
                 rots=(90, 270))
L.place_series("R22", FL1_X - 5.0, Y_CHAIN, N["RF_F1"], "right")
L.place_shunt("R21", FL1_X - 2.7, Y_CHAIN, N["RF_F1"])
L.place_shunt("R23", FL1_X - 7.3, Y_CHAIN, N["RF_PAD"])
L.place_oriented("FL2", FL1_X - 12.0, Y_CHAIN,
                 lambda: L.pads_of("FL2", N["RF_PAD"])[0][0] > L.pads_of("FL2", N["RF_F2"])[0][0], rots=(90, 270))
L.place_series("R24", FL1_X - 17.0, Y_CHAIN, N["RF_F2"], "right")
L.place_shunt("R25", FL1_X - 21.0, Y_CHAIN, N["RF_DIV_IN"])
P("J4", FL1_X - 21.0, BOARD_H - 6, 0)
# A- output, terminated like A+: pull-up R19, DC block C41, 49.9 ohm R20 to ground
L.place_shunt("R19", p13[0] + NDIR * 3.5, Y_N, N["RFOUT_N"], down=False)
L.place_series("C41", p13[0] + NDIR * 6.0, Y_N, N["RFOUT_N"], "left" if NDIR > 0 else "right")
L.place_shunt("R20", p13[0] + NDIR * 8.5, Y_N, N["RFN_T"])
L.check_placed()


# ================================================================ RF copper (drawn again after routing)
def wilkinson(x0, yj, y_top, jn, tl_l, tl_r, net_l, net_r):
    """Arms leave the junction sideways by ARM_GAP, then run to y_top; net ties split them 1 mm up."""
    for tl, side, arm_net in ((tl_l, -1, net_l), (tl_r, 1, net_r)):
        L.route(jn, [(x0, yj), (x0 + side * ARM_GAP, yj), L.pads_of(tl, jn)[0]], W70, 0.4)
        L.seg(arm_net, L.pads_of(tl, arm_net)[0], (x0 + side * ARM_GAP, y_top), W70)


def once_seg(net, a, b, w):
    """A locked track, unless the router handed an identical one back (so redraws never double it)."""
    same = lambda p, q: abs(p[0] - q[0]) < 1e-3 and abs(p[1] - q[1]) < 1e-3
    if not any(n == net and ((same(s, a) and same(e, b)) or (same(s, b) and same(e, a))) for n, s, e, _ in L.tracks):
        L.seg(net, a, b, w)


def once_via(net, x, y):
    if not any(n == net and abs(vx - x) < 1e-3 and abs(vy - y) < 1e-3 for n, vx, vy, _ in L.vias):
        L.via(net, x, y, d=0.6, drill=0.3)


def rf_copper():
    # STM32 corner: pins 1 and 48 are both +3V3. Tie them around the outside of the corner so the
    # autorouter can't pass another net between them and leave +3V3 in two pieces.
    p1, p48 = L.pad("U4", 1), L.pad("U4", 48)
    v3 = L.pins[("U4", "1")]
    corner = (p1[0], p48[1]) if abs(p1[0] - 70) > abs(p1[1] - 86) else (p48[0], p1[1])
    once_seg(v3, p1, corner, 0.2)
    once_seg(v3, corner, p48, 0.2)
    # ADF4351 control pins 1-4: 0.5 mm pitch, on the side facing away from the STM32. A fixed fan-out
    # to staggered vias (the geometry of the first routed board, offsets from each pad) so the
    # autorouter can't box one of them in; it routes on from the vias.
    fan = {1: [(0.70, 0), (0.70, -0.58), (0.24, -1.04)],
           2: [(0.84, 0), (1.16, -0.32), (1.16, -1.55)],
           3: [(1.35, 0)],
           4: [(0.70, 0), (0.92, 0.22)]}
    for n, offs in fan.items():
        p = L.pad("U5", n)
        net = L.pins[("U5", str(n))]
        pts = [p] + [(p[0] + dx, p[1] + dy) for dx, dy in offs]
        for a, b in zip(pts, pts[1:]):
            once_seg(net, a, b, 0.2)
        once_via(net, *pts[-1])
    # divider tree and the shifters
    wilkinson(X_J1, Y_J1, Y_S1, N["RF_DIV_IN"], "TL1", "TL2", N["DIV_A"], N["DIV_B"])
    for k, (side, name) in enumerate(((-1, "DIV_A"), (1, "DIV_B"))):
        L.route(N[name], [(X_J1 + side * ARM_GAP, Y_S1), (X_J2[k], Y_S1), (X_J2[k], Y_J2)], W50, 2.0)
    wilkinson(X_J2[0], Y_J2, Y_RF, N["DIV_A"], "TL3", "TL4", N["PS1_IN"], N["PS2_IN"])
    wilkinson(X_J2[1], Y_J2, Y_RF, N["DIV_B"], "TL5", "TL6", N["PS3_IN"], N["PS4_IN"])
    for i in range(4):
        u, n = f"U{6 + i}", i + 1
        side = -1 if i % 2 == 0 else 1
        arm_end = (X_J2[i // 2] + side * ARM_GAP, Y_RF)
        rf2 = L.pads_of(u, N[f"PS{n}_IN"])[0]
        start = L.neck(N[f"PS{n}_IN"], rf2, (-side, 0))
        L.seg(N[f"PS{n}_IN"], arm_end, start, W50)
        rf1 = L.pads_of(u, N[f"ANT{n}"])[0]
        start = L.neck(N[f"ANT{n}"], rf1, (side, 0))
        L.route(N[f"ANT{n}"], [start, (XC[i], rf1[1]), L.pad(f"AE{n}", 1)], W50, 1.5)
    # synthesizer A+ through the filters and pad to the divider
    a = L.neck(N["RFOUT_P"], p12, (0, 1), length=Y_N - p12[1] + 0.8)
    L.route(N["RFOUT_P"], [a, (p12[0], Y_CHAIN), L.pads_of("C40", N["RFOUT_P"])[0]], W50, 1.0)
    for fl, n_in, n_out, src, dst in (("FL1", "RF_SYN", "RF_F1", "C40", "R22"), ("FL2", "RF_PAD", "RF_F2", "R22", "R24")):
        a = L.neck(N[n_in], L.pads_of(fl, N[n_in])[0], (1, 0), 0.6)      # the filter's lands are 0.15 mm
        L.seg(N[n_in], L.pads_of(src, N[n_in])[0], a, W50)
        b = L.neck(N[n_out], L.pads_of(fl, N[n_out])[0], (-1, 0), 0.6)
        L.seg(N[n_out], b, L.pads_of(dst, N[n_out])[0], W50)
    L.route(N["RF_DIV_IN"], [L.pads_of("R24", N["RF_DIV_IN"])[0], (X_J1, Y_CHAIN), (X_J1, Y_J1)], W50, 1.5)
    L.seg(N["RF_EXT"], L.pads_of("R25", N["RF_EXT"])[0], L.pad("J4", 1), W50)
    # loop filter
    a = L.neck(N["CP_OUT"], CP, (O_CP, 0), 1.0)
    L.seg(N["CP_OUT"], a, (X_CPV, CP[1]), 0.25)
    L.seg(N["LF_RC"], L.pads_of("R15", N["LF_RC"])[0], L.pads_of("C36", N["LF_RC"])[0], 0.25)
    v = L.neck(N["VTUNE"], VT, (O_VT, 0), 1.0)
    L.route(N["VTUNE"], [v, (v[0] + O_VT * 0.6, v[1]), (v[0] + O_VT * 0.6, Y_VT),
                         L.pads_of("R16", N["VTUNE"])[0]], 0.25, 0.3)
    r16 = L.pads_of("R16", N["CP_OUT"])[0]
    L.seg(N["CP_OUT"], r16, (X_VTV, Y_VT), 0.25)
    y_low = L.fp["U5"].GetPosition().y / 1e6 + 1.6          # under the chip, below its exposed-pad vias
    L.via(N["CP_OUT"], X_CPV, CP[1])
    L.via(N["CP_OUT"], X_VTV, Y_VT)
    L.route(N["CP_OUT"], [(X_CPV, CP[1]), (X_CPV, y_low), (X_VTV, y_low), (X_VTV, Y_VT)], 0.25, 0.5,
            layer=pcbnew.In1_Cu)
    # synthesizer A- into its termination
    b = L.neck(N["RFOUT_N"], p13, (0, 1), length=Y_N - p13[1])
    L.seg(N["RFOUT_N"], b, L.pads_of("C41", N["RFOUT_N"])[0], 0.25)
    L.seg(N["RFN_T"], L.pads_of("C41", N["RFN_T"])[0], L.pads_of("R20", N["RFN_T"])[0], 0.25)


rf_copper()
skipped = L.ground_vias()
print(f"ground vias: {len(L.vias)}; ground pads left to the pour: {len(skipped)} {skipped}")
if "--no-route" in sys.argv:
    L.save()
    raise SystemExit("placed only: " + L.pcb)
# Freerouting is deterministic for a given board. If it leaves a connection, more rounds from its own
# result usually finish it: --rounds 3.
ROUNDS = int(sys.argv[sys.argv.index("--rounds") + 1]) if "--rounds" in sys.argv else 2
L.route_all(rf_copper, passes=25, rounds=ROUNDS)
print("stitching vias:", L.pour_and_stitch())
print("saved", L.pcb)
