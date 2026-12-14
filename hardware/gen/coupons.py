"""Test coupon schematics: through line, single phase shifter, 1:4 Wilkinson.

Run:  python3 hardware/gen/coupons.py
"""
import os
from schgen import Schematic, NC

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "coupons", "coupons.kicad_sch")

R0402 = "Resistor_SMD:R_0402_1005Metric"
C0402 = "Capacitor_SMD:C_0402_1005Metric"
SMA = "phased_array:SMA_BAT_BWSMA-KE-Z001_Vertical"
QW = "70.7R quarter-wave"

s = Schematic("coupons", "2.4 GHz 1x4 phased array: test coupons", paper="A3", date="2026-12-12")


def sma(ref, x, y, net, facing_right=False):
    """Vertical SMA jack, drawn with its centre pin on the side facing the circuit."""
    s.part(ref, "Connector:Conn_Coaxial", "SMA vertical", x, y, {1: net, 2: "GND"}, footprint=SMA,
           mirror=facing_right, fields={"LCSC": "C496549"})


def tee(ref, pin, y):
    px, py = s.pin(ref, pin)
    s.wire((px, py), (px, y))
    s.junction(px, y)


def section(title, x1, y1, x2, y2):
    s.box(x1, y1, x2, y2)
    s.text(title, x1 + 2.54, y1 + 6.35, size=2.54, bold=True)


# ---------------------------------------------------------------- through line
section("Through line", 25.4, 25.4, 147.32, 81.28)
sma("J1", 45.72, 50.8, "THRU!", facing_right=True)
sma("J2", 106.68, 50.8, "THRU!")
s.wire(s.pin("J1", 1), s.pin("J2", 1))
s.label("THRU", 66.04, 50.8)
s.text("50 ohm microstrip on L4, the same length as the two lines\nof the phase shifter coupon joined end to end.\n"
       "Gives line loss and the connector launch for de-embedding.", 30.48, 76.2)

# ---------------------------------------------------------------- single phase shifter
section("Single phase shifter", 25.4, 91.44, 147.32, 195.58)
UX, UY = 86.36, 144.78
s.part("U1", "phased_array:PE44820", "PE44820", UX, UY, {
    18: "PS_IN!", 7: "PS_OUT!", 2: "+3V3!", 3: "+3V3", 1: "GND", 24: "PS_SI!", 23: "PS_CLK!", 22: "PS_LE!",
    32: "GND", 31: "GND", 30: "+3V3", 29: "GND", 28: NC, 27: NC, 26: NC, 25: NC, 20: "GND", 4: "GND"},
    footprint="Package_DFN_QFN:QFN-32-1EP_5x5mm_P0.5mm_EP3.6x3.6mm", fields={"LCSC": "C6250847"},
    fields_at=(UX + 7.62, UY + 22.86))
ry = s.pin("U1", 18)[1]
sma("J3", 53.34, ry, "PS_IN!", facing_right=True)
sma("J4", 124.46, ry, "PS_OUT!")
s.wire(s.pin("J3", 1), s.pin("U1", 18))
s.wire(s.pin("U1", 7), s.pin("J4", 1))
s.label("PS_IN", 60.96, ry)
s.label("PS_OUT", 106.68, ry)
# Supply and decoupling
vx, vy = s.pin("U1", 2)
ty = vy - 10.16
s.part("C1", "Device:C", "100n", UX + 7.62, ty + 3.81, {1: "+3V3!", 2: "GND"}, 0, C0402)
s.part("C2", "Device:C", "100p", UX + 17.78, ty + 3.81, {1: "+3V3!", 2: "GND"}, 0, C0402)
s.hbus(ty, [(vx, vy), s.pin("C1", 1), s.pin("C2", 1)], extra=[UX - 5.08, UX - 12.7])
s.power("+3V3", UX - 5.08, ty)
s.flag("+3V3", UX - 12.7, ty)
# Control header, wired straight across from the serial pins
sy = s.pin("U1", 24)[1]
s.part("J5", "Connector_Generic:Conn_01x05", "Control", 132.08, sy,
       {1: "+3V3", 2: "GND", 3: "PS_SI!", 4: "PS_CLK!", 5: "PS_LE!"},
       footprint="Connector_PinHeader_2.54mm:PinHeader_1x05_P2.54mm_Vertical", fields={"LCSC": "C492404"},
       fields_at=(134.62, sy + 10.16))
for pin, jp in ((24, 3), (23, 4), (22, 5)):
    s.wire(s.pin("U1", pin), s.pin("J5", jp))
lx, ly = s.pin("U1", 22)
s.part("R1", "Device:R_US", "10k", 114.3, ly + 3.81, {1: "PS_LE!", 2: "GND!"}, 0, R0402)
s.junction(114.3, ly)
gx, gy = s.pin("R1", 2)
s.wire((gx, gy), (gx, gy + 2.54))
s.power("GND", gx, gy + 2.54)
s.flag("GND", gx, gy)
s.text("Address 4, so it can share the array board's bus through J6 there.\n"
       "Same pin order as that header (a straight cable): 1 +3V3, 2 GND, 3 SI, 4 CLK, 5 LE.\n"
       "Used to build the 512-state lookup table at 2.45 GHz.", 30.48, 193.04)

# ---------------------------------------------------------------- 1:4 Wilkinson
section("1:4 Wilkinson divider", 157.48, 25.4, 302.26, 195.58)
YA, YB = 78.74, 134.62                        # first-stage arms
OUTY = [63.5, 93.98, 119.38, 149.86]          # second-stage arms and outputs
sma("J6", 175.26, (YA + YB) / 2, "DIV_IN!", facing_right=True)
s.part("TL1", "phased_array:MLIN_QW", QW, 205.74, YA, {1: "DIV_IN!", 2: "DIV_A!"})
s.part("TL2", "phased_array:MLIN_QW", QW, 205.74, YB, {1: "DIV_IN!", 2: "DIV_B!"})
s.wire(s.pin("J6", 1), (190.5, (YA + YB) / 2))
s.wire(s.pin("TL1", 1), (190.5, YA), (190.5, YB), s.pin("TL2", 1))
s.junction(190.5, (YA + YB) / 2)
s.label("DIV_IN", 181.61, (YA + YB) / 2)
for k, (src, yc) in enumerate((("DIV_A", YA), ("DIV_B", YB))):
    a, b = OUTY[2 * k], OUTY[2 * k + 1]
    s.part(f"TL{3 + 2 * k}", "phased_array:MLIN_QW", QW, 236.22, a, {1: src + "!", 2: f"OUT{2 * k + 1}!"})
    s.part(f"TL{4 + 2 * k}", "phased_array:MLIN_QW", QW, 236.22, b, {1: src + "!", 2: f"OUT{2 * k + 2}!"})
    s.wire(s.pin(f"TL{3 + 2 * k}", 1), (220.98, a), (220.98, b), s.pin(f"TL{4 + 2 * k}", 1))
    s.wire(s.pin(f"TL{1 + k}", 2), (220.98, yc))
    s.junction(220.98, yc)
    s.label(src, 213.36 + 1.27, yc)
    s.part(f"R{3 + k}", "Device:R_US", "100", 254, (a + b) / 2, {1: f"OUT{2 * k + 1}!", 2: f"OUT{2 * k + 2}!"},
           0, R0402)
    tee(f"R{3 + k}", 1, a)
    tee(f"R{3 + k}", 2, b)
    for n, y in ((2 * k + 1, a), (2 * k + 2, b)):
        sma(f"J{6 + n}", 279.4, y, f"OUT{n}!")
        s.wire(s.pin(f"TL{2 + n}", 2), s.pin(f"J{6 + n}", 1))
        s.label(f"OUT{n}", 259.08, y)
s.part("R2", "Device:R_US", "100", 220.98, (OUTY[1] + OUTY[2]) / 2, {1: "DIV_A!", 2: "DIV_B!"}, 0, R0402)
s.wire(s.pin("R2", 1), (220.98, OUTY[1]))
s.wire(s.pin("R2", 2), (220.98, OUTY[2]))
s.junction(220.98, OUTY[1])
s.junction(220.98, OUTY[2])
s.text("The same printed divider as on the array board, with 50 ohm lines out to the connectors.\n"
       "Measure two ports at a time on the VNA with 50 ohm loads on the others.", 162.56, 190.5)

if __name__ == "__main__":
    print("wrote", os.path.normpath(s.write(OUT)), len(s.parts), "parts")
