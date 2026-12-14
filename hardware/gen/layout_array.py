"""Array board layout. Run with KiCad's Python:

  /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 \\
      hardware/gen/layout_array.py            (--no-route: stop after placement and RF copper;
                                               --rounds N: Freerouting rounds, default 3)

Builds hardware/array_board/array_board.kicad_pcb from the schematic netlist. The RF path is drawn
here and is the same on every run; every other net is routed by Freerouting on B.Cu and In1.Cu.

Layer use (JLC04161H-7628):
  F.Cu    patches only
  In1.Cu  ground, cleared under each patch; also carries routed signals
  In2.Cu  solid ground: reference for the B.Cu microstrips and for the patches
  B.Cu    all parts, RF microstrips, routing, ground pour

Patch size and feed offset are the HFSS design. The divider arm length is the ADS Momentum design:
arm tops Lv = ARM - ARM_GAP = 18.10 mm above each junction (sim/ads/build_wilk_em.py).

Decoupling is hand-placed: each supply pin has its capacitor standing at the pin, joined by fixed copper
(Layout.pin_cap, Layout.fix), so the autorouter only brings the supply to each group.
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
POWER = ["VBUS", "+5V", "+5V_MOT", "+3V3", "+3V3_RF", "+3V3_VCO"]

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
# power nets that carry KiCad's automatic names: the RF regulator's input and the stepper outputs
L.power_nets += [L.pins[("U2", "1")]] + [L.pins[("J5", str(n))] for n in (1, 2, 3, 4)]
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
# Each sits PS_DX from its patch centre line, which leaves room for its decoupling between the
# supply pins and the line up to the patch.
PS_DX = 6.05
Y_BUS = 62.0                             # +3V3 bus to the shifters, on In1.Cu
PS_VIA = []
for i in range(4):
    u = f"U{6 + i}"
    divider_right = i % 2 == 0
    x = XC[i] + (PS_DX if divider_right else -PS_DX)

    def ok(u=u, right=divider_right, n=i + 1):
        rf2 = L.pads_of(u, N[f"PS{n}_IN"])[0]
        rf1 = L.pads_of(u, N[f"ANT{n}"])[0]
        return abs(rf1[1] - rf2[1]) < 0.01 and ((rf2[0] > rf1[0]) == right)
    L.place_oriented(u, x, Y_RF, ok, rots=(0, 180))
    dy = Y_RF - L.pads_of(u, N[f"ANT{i + 1}"])[0][1]
    L.place(u, x, Y_RF + dy, L.fp[u].GetOrientation().AsDegrees() - 180)
    # Decoupling at VDD (pin 2) and S/P (pin 3, also +3V3): 100 pF across the two pins, 100 nF beside
    # it on the pin 1 side (pin 1 is a ground pin, tied inward to the exposed pad).
    v3 = L.pins[(u, "2")]
    c2, end, _, o = L.side(u, 2)
    c3, c1 = L.pad(u, 3), L.pad(u, 1)
    mid = (c2[1] + c3[1]) / 2
    s1 = 1 if c1[1] > c2[1] else -1
    xa = end[0] + o[0] * 0.73
    way = "E" if o[0] > 0 else "W"
    a, ga = L.at(f"C{43 + 2 * i}", v3, xa, mid, way)               # 100 pF
    xb = xa + o[0] * 0.2                                           # clear of the chip's pin 1 mark
    b, gb = L.at(f"C{42 + 2 * i}", v3, xb, mid + s1 * 1.0, way)    # 100 nF
    L.fix(v3, [c2, (xa, c2[1])], 0.2)
    L.fix(v3, [c3, (xa, c3[1])], 0.2)
    L.fix(v3, [a, b], 0.25)
    L.fix("GND", [ga, gb], 0.3)
    L.gnd_via(f"C{43 + 2 * i}", ga[0], mid - s1 * 0.86)
    L.gnd_via(f"C{42 + 2 * i}", gb[0], mid + s1 * 1.86)
    # a supply via in the group, so the router can bring +3V3 in on In1.Cu: on two of the shifters the
    # group is shut in on B.Cu by the chip and the line to the patch
    vy = mid - s1 * 1.15
    L.fix(v3, [a, (xa, vy)], 0.25)
    L.fix_via(v3, xa, vy)
    # +3V3 comes down from that via to a bus on In1.Cu that runs under the divider to all four shifters
    L.fix(v3, [(xa, vy), (xa, Y_BUS)], 0.5, layer=pcbnew.In1_Cu)
    PS_VIA.append(xa)
    # address pins strapped high (pins 32 and 31) take +3V3 from the 100 nF, round the corner of the chip
    high = [n for n in (32, 31) if L.pins[(u, str(n))] == v3]
    if high:
        yb = L.pad(u, 32)[1] + s1 * 1.05
        far = min((L.pad(u, n) for n in high), key=lambda q: -abs(q[0] - xa))
        L.fix(v3, [b, (xb, yb - s1 * 0.35), (xb - o[0] * 0.35, yb), (far[0], yb)], 0.2)
        for n in high:
            q = L.pad(u, n)
            L.fix(v3, [(q[0], yb), q], 0.2)

L.fix(L.pins[("U6", "2")], [(min(PS_VIA), Y_BUS), (max(PS_VIA), Y_BUS)], 0.5, layer=pcbnew.In1_Cu)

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
L.ldo("U3", 36, 94, 180, "C6", ["C7", "C8"])               # +5V in on the left, +3V3 out on the right
P("R3", 46, 94, 90)
P("D1", 48.5, 94, 90)
P("J3", 60, BOARD_H - 6, 0)
P("R10", 56, 97, 90)
P("R11", 59, 97, 0)
P("C20", 62.5, 97, 90)
P("J5", 82, BOARD_H - 6, 0)
P("U10", 82, 95, 90)
L.place_oriented("U4", 70, 86, lambda: L.pad("U4", 7)[0] < 70)        # NRST toward the reset parts
V3 = L.pins[("U4", "1")]
# Microcontroller decoupling: a 100 nF standing at each supply pin, moved toward the free corner so the
# neighbouring pins keep their way out. Ground pins, and VDDA, drop to a via under the body.
L.pin_cap("U4", 48, "C12", shift=-0.3)
L.pin_cap("U4", 1, "C13", shift=0.3)
L.pin_cap("U4", 24, "C14", shift=0.35)
L.pin_cap("U4", 36, "C15", shift=0.35)
L.pin_cap("U4", 9, "C18", shift=0.25)                    # VDDA: 10 nF at the pin, 1 uF (C17) close by
for pin, lat in ((8, 0.15), (23, -0.15), (35, -0.15), (47, 0)):      # moved away from the supply pin beside it
    L.pin_via("U4", pin, lateral=lat)
VIN = {pin: L.pin_via("U4", pin, depth=1.35) for pin in (9, 24, 36)}   # supply vias further in, reached on In1.Cu
# Pins 1 and 48 are both +3V3: tied around the outside of the corner, with the bulk capacitor on the tie
p1, p48 = L.pad("U4", 1), L.pad("U4", 48)
L.fix(V3, [p1, (p1[0], p48[1]), p48], 0.25)
c16, _ = L.at("C16", V3, 65.6, 92.0, "W")
L.fix(V3, [c16, L.pads_of("C12", V3)[0]], 0.3)
P("C17", 61.5, 83.4, 0)
# Stepper supply: bead and capacitors beside the motor connector and the driver's COM pin
MOT = L.pins[("J5", "5")]
bus = [L.at(ref, MOT, x, 99.1, "N")[0] for ref, x in (("FB2", 64.6), ("C9", 67.4), ("C10", 70.2), ("C11", 72.9))]
j55 = L.pad("J5", 5)
L.fix(MOT, bus, 0.5)
L.fix(MOT, [(j55[0], 99.1), j55], 0.5)
P("J2", 46, 83, 0)
P("SW1", 54, 82.5, 0)
n7 = L.pad("U4", 7)                           # reset capacitor right beside the NRST pin
L.place_series("C19", n7[0] - 4.6, n7[1], L.pins[("U4", "7")], "right")
P("SW2", 54, 88, 0)
P("R4", 58.5, 88, 90)
P("J6", 101, 82, 90)
j61 = L.pad("J6", 1)                          # +3V3 pin of the coupon header: where the shifter bus is fed
assert L.pins[("J6", "1")] == L.pins[("U6", "2")]
L.fix(L.pins[("J6", "1")], [j61, (j61[0], Y_BUS)], 0.5, layer=pcbnew.In1_Cu)
v24 = VIN[24]                                 # and it is fed from the supply via under the microcontroller's pin 24
L.fix(L.pins[("J6", "1")], [v24, (j61[0] - (v24[1] - j61[1]), v24[1]), j61], 0.5, layer=pcbnew.In1_Cu)
P("R9", 95, 88, 90)
P("R5", 77, 79.5, 90)
P("D2", 79.5, 79.5, 90)

# ---- right: synthesizer with its RF outputs facing down. Everything within about 10 mm of the chip is
# placed and wired here, pin by pin, because the autorouter cannot get a capacitor to a 0.5 mm pitch
# pin without boxing in its neighbours. Seen from the back: pins 1-8 on the right, 9-16 along the
# bottom, 17-24 on the left, 25-32 along the top.
L.place_oriented("U5", 176, 88, lambda: L.pad("U5", 12)[1] > 89.5)
U = lambda n: L.pad("U5", n)
NET = lambda n: L.pins[("U5", str(n))]
assert U(1)[0] > 178 and U(17)[0] < 174 and U(25)[1] < 86, "U5 is not in the expected orientation"
RFV, VCO = NET(6), NET(16)                    # +3V3_RF and +3V3_VCO
XR, XL, YT, YB = 178.8, 173.2, 85.2, 90.8     # where the pads end on each side

# Right side. SPI pins 1-4 run straight out to staggered vias (0.5 mm, so each clears the next lane).
for k, n in enumerate((1, 2, 3, 4)):
    vx = XR + 0.45 + 0.55 * k
    L.fix(NET(n), [U(n), (vx, U(n)[1])], 0.2)
    L.fix_via(NET(n), vx, U(n)[1], 0.5, 0.25)
# VP (pin 6, charge pump supply): 100 nF at the pin, 10 pF behind it. The supply reaches the pin along
# a narrow track below the two capacitors, since pin 4's track and CPout shut the pin in.
a30, g30 = L.pin_cap("U5", 6, "C30", shift=-0.15)
L.gnd_via("C30", g30[0] + 0.58, g30[1])
a31, g31 = L.at("C31", RFV, a30[0] + 2.25, a30[1], "E")
L.gnd_via("C31", g31[0] + 0.58, g31[1])
yw = a30[1] + 0.54
L.fix(RFV, [(a30[0] + 0.17, a30[1]), (a30[0] + 0.17, yw), (a31[0] - 0.35, yw), (a31[0], yw - 0.35), a31], 0.15)

# Bottom side. AVDD (pin 10): 10 pF and 100 nF side by side below the pin, away from the RF output.
a25, g25 = L.pin_cap("U5", 10, "C25", shift=0.25)
a24, g24 = L.at("C24", RFV, a25[0] + 1.0, a25[1], "S")
L.fix(RFV, [a25, a24], 0.25)
L.fix("GND", [g25, g24], 0.3)
L.fix("GND", [U(9), (U(9)[0] - 0.15, YB - 1.2)], 0.2)     # ground pin 9 into the corner of the exposed pad
L.grounded.add(("U5", "9"))
L.gnd_via("C24", g24[0], g24[1] + 0.83)
L.gnd_via("C25", g24[0] + 0.83, g24[1])

# Left side. Bias pins fan out to their parts on a 1 mm pitch: VREF, VCOM, RSET, then the VTUNE line,
# then TEMP straight out. Lanes are y positions; LANE_X is where each part's signal pad sits.
LANE_X = XL - 2.62
LANE = {24: 84.75, 23: 85.75, 22: 86.75, 20: 87.75, 19: 88.75}
for ref, n in (("C33", 24), ("C32", 23), ("R12", 22), ("C34", 19)):
    px, py = U(n)
    a, _ = L.at(ref, NET(n), LANE_X, LANE[n], "W")
    d = py - LANE[n]
    L.fix(NET(n), [(px, py), (XL - 0.3, py), (XL - 0.3 - d, LANE[n]), a], 0.2)
# VVCO (pins 16 and 17, tied round the corner): 10 pF at pin 17, 100 nF beside it, then the 4.7 uF and
# the bead on a track that passes below them.
L.fix(VCO, [U(17), (U(17)[0], U(16)[1]), U(16)], 0.25)
a23, g23 = L.pin_cap("U5", 17, "C23")
a22, g22 = L.at("C22", VCO, a23[0], a23[1] + 1.0, "W")
L.fix(VCO, [a23, a22], 0.25)
YF = a22[1] + 0.75                              # the feed, between C22 and the A- output line
a21, _ = L.at("C21", VCO, a22[0] - 2.82, a22[1] - 0.15, "W")
afb, _ = L.at("FB3", VCO, a21[0] - 3.0, YF - 0.3, "W")
L.fix(VCO, [a22, (a22[0], YF), (a21[0] + 0.4, YF), (a21[0], YF - 0.4), a21], 0.25)
L.fix(VCO, [(a21[0] + 0.4, YF), (afb[0], YF), afb], 0.25)
FB3_IN = L.pads_of("FB3", RFV)[0]              # the bead's supply side: joined to +3V3_RF further down, on In1.Cu

# Top side. LD and PDBRF (pins 25, 26) leave toward the corner and drop to vias, which opens a lane for
# the DVDD capacitor and its supply track.
p26, p25 = U(26), U(25)
L.fix(NET(26), [p26, (p26[0], YT - 0.15), (p26[0] - 0.25, YT - 0.4), (p26[0] - 0.25, YT - 1.2),
                (p26[0] - 0.65, YT - 1.6)], 0.2)
L.fix_via(NET(26), p26[0] - 0.65, YT - 1.6, 0.5, 0.25)
L.fix(NET(25), [p25, (p25[0], YT - 0.15), (p25[0] - 0.7, YT - 0.85)], 0.2)
L.fix_via(NET(25), p25[0] - 0.7, YT - 0.85, 0.5, 0.25)
# DVDD (pin 28): 100 nF at the pin, its via, then 10 pF; the supply runs up the left of the pair.
a26, g26 = L.pin_cap("U5", 28, "C26", shift=-0.35, w=0.2)
L.gnd_via("C26", g26[0], g26[1] - 0.83)
a27, _ = L.at("C27", RFV, a26[0], a26[1] - 2.52, "N")
xw = a26[0] - 0.53
L.fix(RFV, [(a26[0] - 0.2, a26[1] - 0.07), (xw, a26[1] - 0.4), (xw, a27[1] + 0.35), (a27[0] - 0.25, a27[1] + 0.1),
            a27], 0.15)
# REFIN (pin 29): straight up to its DC block, series resistor and the oscillator, all in one line
REFIN, REF_R, XO = NET(29), L.pins[("R17", "2")], L.pins[("Y1", "3")]
p29 = U(29)
a39, b39 = L.at("C39", REFIN, p29[0] + 0.15, YT - 1.3, "N")
L.fix(REFIN, [p29, (p29[0], YT - 0.75), a39], 0.2)
a17, b17 = L.at("R17", REF_R, b39[0], b39[1] - 0.9, "N")
L.fix(REF_R, [b39, a17], 0.2)
# The oscillator sits to the right of that line, clear of the divider's line further up the board,
# output pad level with R17. Its enable pad is tied to its supply pad, with C38 at the supply pad.
L.place_oriented("Y1", b17[0] + 3.6, b17[1] - 0.825,
                 lambda: L.pad("Y1", 3)[0] < b17[0] + 3.0 and L.pad("Y1", 3)[1] > b17[1] - 0.4)
L.fix(XO, [b17, L.pad("Y1", 3)], 0.2)
L.fix(RFV, [L.pad("Y1", 1), L.pad("Y1", 4)], 0.3)
c38, _ = L.pin_cap("Y1", 4, "C38", gap=0.7)
# +3V3_RF reaches the DVDD pair from the oscillator's capacitor, up the left of the reference parts
xl = a27[0] - 1.0
L.fix(RFV, [a27, (xl, a27[1]), (xl, c38[1] + 0.5), (xl + 0.5, c38[1]), c38], 0.3)
# The VCO bead takes +3V3_RF from that same track: a via beside the bead, round the outside of the loop
# filter on In1.Cu, and a via on the track
xv = FB3_IN[0] - 2.5
L.fix(RFV, [FB3_IN, (xv, FB3_IN[1])], 0.5)
L.fix_via(RFV, xv, FB3_IN[1])
L.fix_via(RFV, xl, a27[1] - 2.45)
L.fix(RFV, [(xv, FB3_IN[1]), (xv, a27[1] - 2.45), (xl, a27[1] - 2.45)], 0.5, layer=pcbnew.In1_Cu)
# MUXOUT (pin 30): out between the reference parts and the SDVDD capacitors to a via; test pad beyond
p30 = U(30)
L.fix(NET(30), [p30, (p30[0], YT - 0.25), (p30[0] + 0.45, YT - 0.7), (p30[0] + 0.45, YT - 1.5)], 0.2)
L.fix_via(NET(30), p30[0] + 0.45, YT - 1.5, 0.5, 0.25)
P("TP1", 181.5, 83.6, 0)
# SDVDD (pin 32): 100 nF at the pin and 10 pF beside it, toward the corner
a28, _ = L.pin_cap("U5", 32, "C28", shift=0.3, w=0.2)
a29, _ = L.at("C29", RFV, a28[0] + 0.95, a28[1], "N")
L.fix(RFV, [a28, a29], 0.25)
P("R13", 158.5, 84, 90)
P("R14", 158.5, 87.5, 90)

# Loop filter, drawn as fixed copper. The flip puts CPout (pin 7) and VTUNE (pin 20) on opposite
# sides of the chip. CPout steps down past the VP capacitors to C35, R15 and C36; the charge-pump net
# then drops through a via and crosses under the chip on In1.Cu (shielded by the In2.Cu ground),
# between the two rows of exposed-pad vias, to R16 and C37 on the VTUNE lane.
CP, VT = U(7), U(20)
N["CP_OUT"], N["VTUNE"], N["LF_RC"] = NET(7), NET(20), L.pins[("C36", "1")]
L.keep_nets |= {N["CP_OUT"], N["VTUNE"], N["LF_RC"]}
Y_CP = CP[1] + 0.5
Y_VT = LANE[20]
L.place_shunt("C35", CP[0] + 5.9, Y_CP, N["CP_OUT"], down=False)
L.place_shunt("R15", CP[0] + 7.5, Y_CP, N["CP_OUT"], down=False)
rb = L.pads_of("R15", N["LF_RC"])[0]
L.place_shunt("C36", rb[0], rb[1] - 2.0, N["LF_RC"], down=False)      # 1206: stands above R15
X_CPV = CP[0] + 8.9                              # charge-pump via, CP side
L.place_shunt("C37", VT[0] - 6.6, Y_VT, N["VTUNE"], down=False)
L.place_series("R16", VT[0] - 8.6, Y_VT, N["VTUNE"], "right")
X_VTV = VT[0] - 10.0                             # charge-pump via, VTUNE side
L.ldo("U2", 200, 94, 0, "C3", ["C4", "C5"])    # +5V_RF in on the right, +3V3_RF out toward the synthesizer
c3 = L.pads_of("C3", L.pins[("U2", "1")])[0]
afb1, _ = L.at("FB1", L.pins[("U2", "1")], c3[0] + 0.3, c3[1] - 2.0, "N")
L.fix(L.pins[("U2", "1")], [afb1, c3], 0.3)
# +5V reaches this regulator from the stepper supply's bead, 140 mm away, along the bottom of the board
# on In1.Cu
V5 = L.pins[("FB1", "1")] if L.pins[("FB1", "1")] != L.pins[("U2", "1")] else L.pins[("FB1", "2")]
f1, f2 = L.pads_of("FB2", V5)[0], L.pads_of("FB1", V5)[0]
Y_5V = 99.6
L.fix(V5, [f1, (f1[0], f1[1] - 1.1)], 0.5)
L.fix_via(V5, f1[0], f1[1] - 1.1)
L.fix(V5, [f2, (f2[0], f2[1] - 1.1)], 0.5)
L.fix_via(V5, f2[0], f2[1] - 1.1)
L.fix(V5, [(f1[0], f1[1] - 1.1), (f1[0], Y_5V), (f2[0], Y_5V), (f2[0], f2[1] - 1.1)], 0.5, layer=pcbnew.In1_Cu)
# A+ output: down from pin 12 to the chain line, pull-up R18 standing on it, then C40 and the filters
p12, p13 = U(12), U(13)
NDIR = 1 if p13[0] > p12[0] else -1               # A- leaves toward this side, away from the A+ line
Y_N = p12[1] + 2.0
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
L.place_shunt("R19", p13[0] + NDIR * 3.5, Y_N, N["RFOUT_N"])
L.place_series("C41", p13[0] + NDIR * 6.0, Y_N, N["RFOUT_N"], "left" if NDIR > 0 else "right")
L.place_shunt("R20", p13[0] + NDIR * 8.5, Y_N, N["RFN_T"])
# The supply ends of the two pull-ups are the RF ground of the output stage: one node, bypassed
# right there by C50 (10 pF, beside R18) and C51 (100 nF).
r19, r18 = L.pads_of("R19", VCO)[0], L.pads_of("R18", VCO)[0]
L.fix(VCO, [r19, (r19[0], r18[1]), r18], 0.3)
a50, g50 = L.at("C50", VCO, r19[0] + 0.05, r18[1], "W")
L.gnd_via("C50", g50[0] - 0.59, g50[1] - 0.36)
a51, _ = L.at("C51", VCO, r19[0] - 1.0, r18[1] - 1.0, "W")
L.fix(VCO, [a51, (r19[0], a51[1])], 0.3)
# That node is fed from the VVCO track above, across the A- line, by a short link on In1.Cu
j1, j2 = (a21[0] - 0.78, YF), (r19[0] + 0.6, a51[1] + 0.12)
L.fix_via(VCO, j1[0], j1[1], 0.5, 0.25)
L.fix_via(VCO, j2[0], j2[1], 0.5, 0.25)
L.fix(VCO, [(r19[0], j2[1]), j2], 0.3)
L.fix(VCO, [j1, (r19[0] - 0.25, YF), (j2[0], YF + 0.85), j2], 0.3, layer=pcbnew.In1_Cu)
L.check_placed()


# ================================================================ RF copper (drawn again after routing)
def wilkinson(x0, yj, y_top, jn, tl_l, tl_r, net_l, net_r):
    """Arms leave the junction sideways by ARM_GAP, then run to y_top; net ties split them 1 mm up."""
    for tl, side, arm_net in ((tl_l, -1, net_l), (tl_r, 1, net_r)):
        L.route(jn, [(x0, yj), (x0 + side * ARM_GAP, yj), L.pads_of(tl, jn)[0]], W70, 0.4)
        L.seg(arm_net, L.pads_of(tl, arm_net)[0], (x0 + side * ARM_GAP, y_top), W70)


def rf_copper():
    L.draw_fixed()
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
    L.route(N["CP_OUT"], [CP, (CP[0] + 0.5, CP[1]), (CP[0] + 1.0, Y_CP), (X_CPV, Y_CP)], 0.25, 0.0)
    L.seg(N["LF_RC"], L.pads_of("R15", N["LF_RC"])[0], L.pads_of("C36", N["LF_RC"])[0], 0.25)
    L.route(N["VTUNE"], [VT, (VT[0] - 0.7, VT[1]), (VT[0] - 0.7 - (VT[1] - Y_VT), Y_VT),
                         L.pads_of("R16", N["VTUNE"])[0]], 0.25, 0.0)
    L.seg(N["CP_OUT"], L.pads_of("R16", N["CP_OUT"])[0], (X_VTV, Y_VT), 0.25)
    L.via(N["CP_OUT"], X_CPV, Y_CP)
    L.via(N["CP_OUT"], X_VTV, Y_VT)
    y_mid = L.fp["U5"].GetPosition().y / 1e6            # between the two rows of exposed-pad vias
    L.route(N["CP_OUT"], [(X_CPV, Y_CP), (CP[0] + 0.25, Y_CP), (CP[0] + 0.25 - (Y_CP - y_mid), y_mid),
                          (X_VTV + 0.25, y_mid), (X_VTV, Y_VT)], 0.25, 0.0, layer=pcbnew.In1_Cu)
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
# result usually finish it.
ROUNDS = int(sys.argv[sys.argv.index("--rounds") + 1]) if "--rounds" in sys.argv else 3
L.route_all(rf_copper, passes=25, rounds=ROUNDS)
print("stitching vias:", L.pour_and_stitch())
print("saved", L.pcb)
