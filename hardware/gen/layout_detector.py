"""Detector board layout. Run with KiCad's Python:

  /Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 \\
      hardware/gen/layout_detector.py

Same layer use as the array board: patch on F.Cu, parts and microstrips on B.Cu over the In2.Cu ground,
In1.Cu cleared under the patch. The receive chain is drawn here; everything else is autorouted.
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
    "LNA_OUT": ("U4", "7"), "DET_IN": ("R8", "1"), "DET_INHI": ("U5", "14"), "RF_EXT": ("J3", "1")}.items()}
L.rf_nets = set(N.values())
L.no_via.append((XP - PATCH_W / 2 - 1, YP - PATCH_L / 2 - 1, XP + PATCH_W / 2 + 1, YP + PATCH_L / 2 + 1))
for i, (hx, hy) in enumerate([(4, 4), (W - 4, 4), (4, H - 4), (W - 4, H - 4)]):
    L.hole(f"H{i + 1}", hx, hy)

# ---------------------------------------------------------------- placement
L.place("AE1", XP, YP + FEED, 0, bottom=False)
# receive chain left to right along Y_RX
L.place_series("R6", 48.5, Y_RX, N["ANT"], "left")
L.place_shunt("R7", 51.5, Y_RX, N["BPF_IN"])
L.place("J3", 51.5, Y_RX + 9, 0)
L.place_oriented("FL1", 56.5, Y_RX, lambda: L.pads_of("FL1", N["BPF_IN"])[0][0] < L.pads_of("FL1", N["BPF_OUT"])[0][0],
                 rots=(0, 180))
L.place_series("C18", 60.5, Y_RX, N["BPF_OUT"], "left")
L.place_oriented("U4", 65.0, Y_RX, lambda: L.pads_of("U4", N["LNA_IN"])[0][0] < L.pads_of("U4", N["LNA_OUT"])[0][0])
dy = Y_RX - L.pads_of("U4", N["LNA_IN"])[0][1]
L.place("U4", 65.0, Y_RX + dy, L.fp["U4"].GetOrientation().AsDegrees() - 180)
L.place_shunt("L1", 69.0, Y_RX, N["LNA_OUT"], down=False)
L.place_series("C19", 71.5, Y_RX, N["LNA_OUT"], "left")
L.place_shunt("R8", 74.0, Y_RX, N["DET_IN"])
L.place_series("C20", 76.5, Y_RX, N["DET_IN"], "left")
L.place_oriented("U5", 81.0, Y_RX + 6.0, lambda: L.pad("U5", 14)[1] < Y_RX + 4.5)
L.place("C21", 77.5, Y_RX + 5.0, 90)
for i, ref in enumerate(["C22", "C23", "C24", "C25"]):
    L.place(ref, 77.0 + 2.0 * i, Y_RX + 10.5, 90)
L.place("R9", 86.0, Y_RX + 4.0, 90)
L.place("C26", 86.0, Y_RX + 7.5, 90)
L.place("R10", 88.0, Y_RX + 4.0, 90)
L.place("C27", 88.0, Y_RX + 7.5, 90)
L.place("C28", 84.5, Y_RX + 10.5, 90)
L.place("R11", 86.5, Y_RX + 10.5, 90)
# 5 V detector supply and the LNA supply
L.place("FB1", 70.0, 62.0, 90)
L.place("C3", 73.0, 62.0, 90)
L.place("C4", 75.0, 62.0, 90)
L.place("FB2", 63.0, 56.0, 90)
L.place("C8", 66.0, 56.0, 90)
L.place("C9", 68.0, 56.0, 90)
# USB and power, bottom left
L.place("J1", 15.0, H - 3.65, 0)
L.place("U1", 15.0, 68.0, 0)
L.place("R1", 9.5, 70.0, 90)
L.place("R2", 20.5, 70.0, 90)
L.place("F1", 26.0, 75.0, 90)
L.place("C1", 29.5, 75.0, 90)
L.place("C2", 32.0, 75.0, 90)
L.place("U2", 30.0, 67.0, 0)
L.place("C5", 25.5, 67.0, 90)
L.place("C6", 34.0, 67.0, 90)
L.place("C7", 36.5, 67.0, 90)
L.place("R3", 39.5, 67.0, 90)
L.place("D1", 42.0, 67.0, 90)
L.place("FB3", 52.0, 75.0, 90)
L.place("C10", 55.0, 75.0, 90)
L.place("C11", 57.0, 75.0, 90)
# microcontroller
L.place_oriented("U3", 38.0, 58.0, lambda: L.pad("U3", 7)[0] < 38.0)   # NRST toward the reset parts
for i in range(5):
    L.place(f"C{12 + i}", 32.0 + 2.0 * i, 50.5, 90)
L.place("J2", 25.0, 48.0, 0)                 # above the microcontroller, near PA13/PA14
L.place("SW1", 25.0, 56.0, 0)
n7 = L.pad("U3", 7)                         # reset capacitor right beside the NRST pin
L.place_series("C17", n7[0] - 3.2, n7[1], L.pins[("U3", "7")], "right")
L.place("SW2", 25.0, 61.0, 0)
L.place("R4", 29.0, 61.0, 90)
L.place("R5", 45.0, 66.0, 90)
L.place("D2", 47.5, 66.0, 90)
L.check_placed()


# ---------------------------------------------------------------- receive chain
def chain():
    feed = L.pad("AE1", 1)
    L.route(N["ANT"], [feed, (feed[0], Y_RX), L.pads_of("R6", N["ANT"])[0]], W50, 1.5)
    L.seg(N["BPF_IN"], L.pads_of("R6", N["BPF_IN"])[0], L.pads_of("FL1", N["BPF_IN"])[0], W50)
    L.seg(N["RF_EXT"], L.pads_of("R7", N["RF_EXT"])[0], L.pad("J3", 1), W50)
    L.seg(N["BPF_OUT"], L.pads_of("FL1", N["BPF_OUT"])[0], L.pads_of("C18", N["BPF_OUT"])[0], W50)
    a = L.neck(N["LNA_IN"], L.pads_of("U4", N["LNA_IN"])[0], (-1, 0), 0.8)
    L.seg(N["LNA_IN"], L.pads_of("C18", N["LNA_IN"])[0], a, W50)
    b = L.neck(N["LNA_OUT"], L.pads_of("U4", N["LNA_OUT"])[0], (1, 0), 0.8)
    L.seg(N["LNA_OUT"], b, L.pads_of("C19", N["LNA_OUT"])[0], W50)
    L.seg(N["DET_IN"], L.pads_of("C19", N["DET_IN"])[0], L.pads_of("C20", N["DET_IN"])[0], W50)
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
