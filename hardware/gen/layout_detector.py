"""Detector board layout. Run with KiCad's Python:

  /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 \\
      hardware/gen/layout_detector.py

Same layer use as the array board: patch on F.Cu, parts and microstrips on B.Cu over the In2.Cu ground,
In1.Cu cleared under the patch. The receive chain and the decoupling at each supply pin are drawn here
(Layout.pin_cap, Layout.fix); everything else is autorouted.
"""
import sys

from layout_common import Layout, W50, pcbnew

W, H = 90.0, 80.0
XP, YP, FEED = 45.0, 25.0, 7.5
PATCH_W, PATCH_L = 36.7, 28.22
Y_RX = 50.0
POWER = ["VBUS", "+5V", "+5V_A", "+3V3", "+3V3_LNA", "+3V3A"]
L = Layout("detector_board", W, H, power_nets=POWER)
# RF nets by one of their pins: wired nets without a label get KiCad's automatic names
N = {k: L.pins[pin] for k, pin in {
    "ANT": ("R6", "1"), "BPF_IN": ("FL1", "4"), "BPF_OUT": ("FL1", "2"), "LNA_IN": ("U4", "2"),
    "LNA_OUT": ("U4", "7"), "BPF2_IN": ("FL2", "4"), "DET_IN": ("R8", "1"), "DET_INHI": ("U5", "14"),
    "RF_EXT": ("J3", "1")}.items()}
L.rf_nets = set(N.values())
L.no_via.append((XP - PATCH_W / 2 - 1, YP - PATCH_L / 2 - 1, XP + PATCH_W / 2 + 1, YP + PATCH_L / 2 + 1))
for i, (hx, hy) in enumerate([(4, 4), (W - 4, 4), (4, H - 4), (W - 4, H - 4)]):
    L.hole(f"H{i + 1}", hx, hy)
P = L.place
NET = lambda ref, pin: L.pins[(ref, str(pin))]

# ---------------------------------------------------------------- placement
P("AE1", XP, YP + FEED, 0, bottom=False)
# receive chain left to right along Y_RX: link, filter, LNA, second filter, detector
L.place_series("R6", 47.5, Y_RX, N["ANT"], "left")
L.place_shunt("R7", 50.2, Y_RX, N["BPF_IN"])
P("J3", 50.2, Y_RX + 9, 0)
L.place_oriented("FL1", 54.2, Y_RX, lambda: L.pads_of("FL1", N["BPF_IN"])[0][0] < L.pads_of("FL1", N["BPF_OUT"])[0][0],
                 rots=(0, 180))
L.place_series("C18", 57.8, Y_RX, N["BPF_OUT"], "left")
L.place_oriented("U4", 61.8, Y_RX, lambda: L.pads_of("U4", N["LNA_IN"])[0][0] < L.pads_of("U4", N["LNA_OUT"])[0][0])
dy = Y_RX - L.pads_of("U4", N["LNA_IN"])[0][1]
P("U4", 61.8, Y_RX + dy, L.fp["U4"].GetOrientation().AsDegrees() - 180)
L.place_shunt("L1", 65.4, Y_RX, N["LNA_OUT"])
L.place_series("C19", 67.8, Y_RX, N["LNA_OUT"], "left")
L.place_oriented("FL2", 71.6, Y_RX, lambda: L.pads_of("FL2", N["BPF2_IN"])[0][0] < L.pads_of("FL2", N["DET_IN"])[0][0],
                 rots=(0, 180))
L.place_shunt("R8", 74.6, Y_RX, N["DET_IN"])
L.place_series("C20", 76.9, Y_RX, N["DET_IN"], "left")
L.place_oriented("U5", 81.0, Y_RX + 6.0, lambda: L.pad("U5", 14)[1] < Y_RX + 4.5)
U = lambda n: L.pad("U5", n)
assert U(3)[0] > 82 and U(9)[0] < 80 and U(5)[1] > 57, "U5 is not in the expected orientation"

# LNA supply. The choke L1 hangs below the line with its RF bypass C9 right under it and the bead
# beyond; the bias pin (1) has C8 beside it; one track under the chip joins the two.
LV = NET("U4", 1)
l1 = L.pads_of("L1", LV)[0]
a9, _ = L.at("C9", LV, l1[0], l1[1] + 1.0, "S")
afb, _ = L.at("FB2", LV, l1[0] + 1.25, a9[1], "E")
p1 = L.pad("U4", 1)
a8, _ = L.at("C8", LV, p1[0] - 0.75, p1[1] + 1.05, "S")
L.fix(LV, [l1, a9, afb], 0.3)
L.fix(LV, [p1, (p1[0] - 0.5, p1[1]), (a8[0], p1[1] + 0.25), a8], 0.2)
L.fix(LV, [a8, (a8[0] + 0.25, a8[1] + 0.25), (a9[0] - 0.25, a8[1] + 0.25), a9], 0.3)

# Detector. Each supply group has its 100 pF and 100 nF standing at the pins; INLO's capacitor, the
# TADJ resistor, the CLPF capacitor and the two output resistors each stand at their own pin.
V5A = NET("U5", 3)
c3, e3, _, _ = L.side("U5", 3)
c4 = U(4)
a23, g23 = L.at("C23", V5A, e3[0] + 0.73, (c3[1] + c4[1]) / 2, "E")          # VPSI, pins 3 and 4: 100 pF
a22, g22 = L.at("C22", V5A, a23[0], a23[1] - 1.0, "E")                      # 100 nF
L.fix(V5A, [c3, (e3[0], c3[1]), a23], 0.25)
L.fix(V5A, [c4, (e3[0], c4[1]), a23], 0.25)
L.fix(V5A, [a23, a22], 0.25)
c16 = U(16)                                                                # ENBL, tied to VPSI round the corner
L.fix(V5A, [c16, (a22[0] - 0.5, c16[1]), (a22[0], c16[1] + 0.5), a22], 0.2)
a25, g25 = L.pin_cap("U5", 9, "C25", shift=0.2)                            # VPSO, pin 9: 100 pF
a24, g24 = L.at("C24", V5A, a25[0], a25[1] + 1.0, "W")                      # 100 nF
L.fix(V5A, [a25, a24], 0.25)
c10, e10, _, _ = L.side("U5", 10)                                          # TADJ resistor
a11, _ = L.at("R11", NET("U5", 10), e10[0] - 0.72, c10[1] - 0.13, "W")
L.fix(NET("U5", 10), [c10, (e10[0], c10[1]), a11], 0.2)
a21, g21 = L.pin_cap("U5", 15, "C21", shift=0.2, w=0.2)                    # INLO to ground, at the pin
L.gnd_via("C21", g21[0] + 0.87, g21[1])
L.pin_cap("U5", 5, "C28", shift=0.2, w=0.2)                                # CLPF
VOUT = NET("U5", 6)
c6, e6, _, _ = L.side("U5", 6)
c7 = U(7)
a9r, _ = L.at("R9", VOUT, (c6[0] + c7[0]) / 2, e6[1] + 0.72, "S")           # VOUT and VSET, then 1 k to the ADC
L.fix(VOUT, [c6, (c6[0], e6[1]), a9r], 0.2)
L.fix(VOUT, [c7, (c7[0], e6[1]), a9r], 0.2)
c13, e13, _, _ = L.side("U5", 13)
a10, _ = L.at("R10", NET("U5", 13), c13[0] - 0.28, e13[1] - 0.72, "N")      # TEMP, then 1 k to the ADC
L.fix(NET("U5", 13), [c13, (c13[0], e13[1]), a10], 0.2)
# 5 V for the detector: bead and bulk capacitors beside it
P("FB1", 80.5, 64.0, 0)
P("C3", 84.0, 64.0, 0)
P("C4", 86.8, 64.0, 0)

# USB and power, bottom left
P("J1", 15.0, H - 3.65, 0)
P("U1", 15.0, 68.0, 0)
P("R1", 9.5, 70.0, 90)
P("R2", 20.5, 70.0, 90)
P("F1", 26.0, 75.0, 90)
P("C1", 29.5, 75.0, 90)
P("C2", 32.0, 75.0, 90)
L.ldo("U2", 30.0, 68.0, 180, "C5", ["C6", "C7"])        # +5V in on the left, +3V3 out on the right
P("R3", 39.5, 67.0, 90)
P("D1", 42.0, 67.0, 90)

# Microcontroller. A 100 nF stands at each supply pin, moved toward the free corner; ground pins drop
# to vias under the body.
L.place_oriented("U3", 38.0, 58.0, lambda: L.pad("U3", 7)[0] < 38.0)   # NRST toward the reset parts
V3 = NET("U3", 1)
L.pin_cap("U3", 48, "C12", shift=-0.3)
L.pin_cap("U3", 1, "C13", shift=0.3)
L.pin_cap("U3", 24, "C14", shift=0.35)
L.pin_cap("U3", 36, "C15", shift=0.35)
for pin in (8, 23, 35, 47):
    L.pin_via("U3", pin)
p1, p48 = L.pad("U3", 1), L.pad("U3", 48)
L.fix(V3, [p1, (p1[0], p48[1]), p48], 0.25)           # pins 1 and 48, tied round the corner
c16b, _ = L.at("C16", V3, 33.6, 64.0, "W")
L.fix(V3, [c16b, L.pads_of("C12", V3)[0]], 0.3)
# VDDA (pin 9) is the ADC reference: bead, 1 uF and 10 nF in a line on their own track, nothing else
# beside it. NRST (pin 7) steps down first to leave the lane free; pin 10 is not connected.
VA, NRST = NET("U3", 9), NET("U3", 7)
a11c, g11 = L.pin_cap("U3", 9, "C11", shift=0.2)
p7 = L.pad("U3", 7)
a17, _ = L.at("C17", NRST, 30.2, p7[1] + 0.6, "W")
L.fix(NRST, [p7, (p7[0] - 0.95, p7[1]), (p7[0] - 1.55, p7[1] + 0.6), a17], 0.2)
YA = a11c[1] - 0.65                                    # the VDDA track, in pin 10's lane
a10c, g10 = L.at("C10", VA, 30.2, YA, "S")
afb3, _ = L.at("FB3", VA, 28.5, YA, "W")
L.fix(VA, [a11c, (a11c[0], YA + 0.3), (a11c[0] - 0.3, YA), a10c, afb3], 0.3)
L.gnd_via("C11", 30.8, g11[1] + 0.3)
L.gnd_via("C10", 30.8, g11[1] + 0.3)
# The ADC inputs each have their filter capacitor at the pin (the 1 k resistors are at the detector)
for ref, pin, x in (("C27", 12, 32.3), ("C26", 11, 31.3)):
    c = L.pad("U3", pin)
    a, _ = L.at(ref, NET("U3", pin), x, 54.6, "N")
    L.fix(NET("U3", pin), [c, (x, c[1]), a], 0.2)
P("J2", 21.0, 48.0, 0)                       # above the microcontroller, near PA13/PA14
P("SW1", 22.0, 55.5, 0)
P("SW2", 22.0, 61.5, 0)
P("R4", 26.0, 61.5, 90)
P("R5", 45.0, 66.0, 90)
P("D2", 47.5, 66.0, 90)
L.check_placed()


# ---------------------------------------------------------------- receive chain
def chain():
    L.draw_fixed()
    feed = L.pad("AE1", 1)
    L.route(N["ANT"], [feed, (feed[0], Y_RX), L.pads_of("R6", N["ANT"])[0]], W50, 1.5)
    L.seg(N["BPF_IN"], L.pads_of("R6", N["BPF_IN"])[0], L.pads_of("FL1", N["BPF_IN"])[0], W50)
    L.seg(N["RF_EXT"], L.pads_of("R7", N["RF_EXT"])[0], L.pad("J3", 1), W50)
    L.seg(N["BPF_OUT"], L.pads_of("FL1", N["BPF_OUT"])[0], L.pads_of("C18", N["BPF_OUT"])[0], W50)
    a = L.neck(N["LNA_IN"], L.pads_of("U4", N["LNA_IN"])[0], (-1, 0), 0.8)
    L.seg(N["LNA_IN"], L.pads_of("C18", N["LNA_IN"])[0], a, W50)
    b = L.neck(N["LNA_OUT"], L.pads_of("U4", N["LNA_OUT"])[0], (1, 0), 0.8)
    L.seg(N["LNA_OUT"], b, L.pads_of("C19", N["LNA_OUT"])[0], W50)
    L.seg(N["BPF2_IN"], L.pads_of("C19", N["BPF2_IN"])[0], L.pads_of("FL2", N["BPF2_IN"])[0], W50)
    L.seg(N["DET_IN"], L.pads_of("FL2", N["DET_IN"])[0], L.pads_of("C20", N["DET_IN"])[0], W50)
    inhi = L.pads_of("C20", N["DET_INHI"])[0]
    pin = L.pad("U5", 14)
    top = L.neck(N["DET_INHI"], pin, (0, -1), 0.8)
    L.route(N["DET_INHI"], [inhi, (top[0], inhi[1]), top], 0.25, 0.4)


chain()
L.ground_vias()
if "--no-route" in sys.argv:
    L.save()
    raise SystemExit("placed only")
L.route_all(chain, passes=25)
print("stitching vias:", L.pour_and_stitch())
print("saved", L.pcb)
