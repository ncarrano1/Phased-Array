"""Array board schematic. Run:  python3 hardware/gen/array_board.py

Parts in a section are joined by wires; power uses power symbols. Net labels are
used only for nets that run between sections. A net name ending in "!" marks a
pin that this file wires itself.
"""
import os
from schgen import Schematic, NC

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "array_board", "array_board.kicad_sch")

R0402 = "Resistor_SMD:R_0402_1005Metric"
C0402 = "Capacitor_SMD:C_0402_1005Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
C1206 = "Capacitor_SMD:C_1206_3216Metric"
L0603 = "Inductor_SMD:L_0603_1608Metric"
QFN32 = "Package_DFN_QFN:QFN-32-1EP_5x5mm_P0.5mm_EP3.6x3.6mm"
LDO = "Regulator_Linear:LP5907MFX-3.3"

s = Schematic("array_board", "2.4 GHz 1x4 phased array: array board", date="2026-12-12")


def R(ref, val, x, y, a, b, rot=0, **kw):
    s.part(ref, "Device:R_US", val, x, y, {1: a, 2: b}, rot, R0402, **kw)


def C(ref, val, x, y, a, b="GND", rot=0, fp=C0402):
    s.part(ref, "Device:C", val, x, y, {1: a, 2: b}, rot, fp)


def hang(ref, val, x, top, net, fp=C0402, bottom="GND!"):
    """Capacitor standing with its top pin at (x, top)."""
    C(ref, val, x, top + 3.81, net, bottom, fp=fp)
    return s.pin(ref, 1), s.pin(ref, 2)


def gnd_rail(pins, y, at=None, extra=()):
    """Join pins (pointing down) to a ground wire at y, with one ground symbol at x = at."""
    xs = [p[0] for p in pins]
    at = min(xs) if at is None else at
    s.hbus(y, pins, extra=([] if at in xs else [at]) + list(extra))
    s.power("GND", at, y)


def tee(ref, pin, y):
    """Wire a pin vertically onto a horizontal wire at height y, with a junction."""
    px, py = s.pin(ref, pin)
    s.wire((px, py), (px, y))
    s.junction(px, y)


def section(title, x1, y1, x2, y2):
    s.box(x1, y1, x2, y2)
    s.text(title, x1 + 2.54, y1 + 6.35, size=2.54, bold=True)


# ================================================================ USB and power
section("USB and power", 25.4, 25.4, 213.36, 124.46)
JX, JY = 50.8, 63.5
s.part("J1", "Connector:USB_C_Receptacle_USB2.0_16P", "TYPE-C-31-M-12", JX, JY,
       {"A4": "VBUS!", "A5": "CC1!", "B5": "CC2!", "A6": "USB_DP!", "B6": "USB_DP!", "A7": "USB_DM!",
        "B7": "USB_DM!", "A8": NC, "B8": NC, "A1": "GND!", "SH": "GND!"},
       footprint="Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12", fields={"LCSC": "C165948"})
# Ground: shell and contacts to one symbol
s.hbus(JY + 25.4, [s.pin("J1", "A1"), s.pin("J1", "SH")], extra=[JX - 3.81])
s.power("GND", JX - 3.81, JY + 25.4)
# USB data through the ESD array, then by label to the microcontroller
s.part("U1", "Power_Protection:USBLC6-2SC6", "USBLC6-2SC6", 88.9, JY + 12.7,
       {1: "USB_DM!", 3: "USB_DP!", 6: "USB_DM", 4: "USB_DP", 5: "VBUS", 2: "GND"},
       footprint="Package_TO_SOT_SMD:SOT-23-6", fields={"LCSC": "C7519"}, fields_at=(99.06, JY + 20.32))
s.wire(s.pin("J1", "A7"), s.pin("J1", "B7"))
s.wire(s.pin("J1", "A6"), s.pin("J1", "B6"))
bx, by = s.pin("J1", "B7")
s.wire((bx, by), (bx + 5.08, by), (bx + 5.08, JY + 12.7), s.pin("U1", 1))
s.junction(bx, by)
s.label("USB_DM", bx + 6.35, JY + 12.7)
bx, by = s.pin("J1", "B6")
s.wire((bx, by), (bx + 2.54, by), (bx + 2.54, JY + 15.24), s.pin("U1", 3))
s.junction(bx, by)
s.label("USB_DP", bx + 6.35, JY + 15.24)
# CC pull-downs
R("R2", "5.1k", 76.2, s.pin("J1", "B5")[1] + 3.81, "CC2!", "GND")
s.wire(s.pin("J1", "B5"), s.pin("R2", 1))
R("R1", "5.1k", 86.36, s.pin("J1", "A5")[1] + 3.81, "CC1!", "GND")
s.wire(s.pin("J1", "A5"), s.pin("R1", 1))
# Row A: VBUS -> fuse -> +5V -> FB1 -> +5V_RF -> U2 -> +3V3_RF (synthesizer and reference)
YA = s.pin("J1", "A4")[1]
s.part("F1", "Device:Polyfuse", "500mA hold", 91.44, YA, {1: "VBUS!", 2: "+5V!"}, 90, "Fuse:Fuse_1206_3216Metric",
       fields={"LCSC": "C69688"})
s.hbus(YA, [s.pin("J1", "A4"), s.pin("F1", 1)], extra=[71.12, 78.74])
s.power("VBUS", 71.12, YA)
s.flag("VBUS", 78.74, YA)
DROP = 124.46
c1 = hang("C1", "10u", 101.6, YA, "+5V!", C0805)
c2 = hang("C2", "100n", 111.76, YA, "+5V!")
s.part("FB1", "Device:FerriteBead", "600R@100MHz", 134.62, YA, {1: "+5V!", 2: "+5V_RF!"}, 90, L0603)
s.hbus(YA, [s.pin("F1", 2), c1[0], c2[0], s.pin("FB1", 1)], extra=[106.68, 116.84, DROP])
s.power("+5V", 106.68, YA)
s.flag("+5V", 116.84, YA)
gnd_rail([c1[1], c2[1]], YA + 10.16)
c3 = hang("C3", "4.7u", 144.78, YA, "+5V_RF!", C0603)
s.part("U2", LDO, "LP5907MFX-3.3", 170.18, YA + 2.54,
       {1: "+5V_RF!", 3: "+5V_RF!", 5: "+3V3_RF!", 2: "GND!"}, fields={"LCSC": "C80670"})
ex, ey = s.pin("U2", 3)
s.wire((ex, ey), (ex - 2.54, ey), (ex - 2.54, YA))
s.hbus(YA, [s.pin("FB1", 2), c3[0], s.pin("U2", 1)], extra=[149.86, ex - 2.54])
s.flag("+5V_RF", 149.86, YA)
c4 = hang("C4", "1u", 185.42, YA, "+3V3_RF!")
c5 = hang("C5", "1u", 195.58, YA, "+3V3_RF!")
s.hbus(YA, [s.pin("U2", 5), c4[0], c5[0]], extra=[203.2])
s.power("+3V3_RF", 203.2, YA)
gnd_rail([c3[1], s.pin("U2", 2), c4[1], c5[1]], YA + 12.7)
# Row B: +5V -> U3 -> +3V3 (logic and phase shifters), power LED
YB = YA + 30.48
c6 = hang("C6", "1u", 132.08, YB, "+5V!")
s.part("U3", LDO, "LP5907MFX-3.3", 152.4, YB + 2.54,
       {1: "+5V!", 3: "+5V!", 5: "+3V3!", 2: "GND!"}, fields={"LCSC": "C80670"})
ex, ey = s.pin("U3", 3)
s.wire((ex, ey), (ex - 2.54, ey), (ex - 2.54, YB))
s.hbus(YB, [c6[0], s.pin("U3", 1)], extra=[DROP, ex - 2.54])
c7 = hang("C7", "1u", 167.64, YB, "+3V3!")
c8 = hang("C8", "1u", 177.8, YB, "+3V3!")
R("R3", "1k", 187.96, YB + 3.81, "+3V3!", "LED_PWR!")
s.part("D1", "Device:LED", "RED", 187.96, YB + 11.43, {2: "LED_PWR!", 1: "GND"}, 90, "LED_SMD:LED_0603_1608Metric")
s.hbus(YB, [s.pin("U3", 5), c7[0], c8[0], s.pin("R3", 1)], extra=[198.12])
s.power("+3V3", 198.12, YB)
gnd_rail([c6[1], s.pin("U3", 2), c7[1], c8[1]], YB + 12.7)
# Row C: +5V -> FB2 -> +5V_MOT (stepper only, filtered apart from the synthesizer)
YC = YB + 25.4
s.part("FB2", "Device:FerriteBead", "120R@100MHz 2A", 132.08, YC, {1: "+5V!", 2: "+5V_MOT!"}, 90, L0603)
s.wire((DROP, YA), (DROP, YB))
s.wire((DROP, YB), (DROP, YC), s.pin("FB2", 1))
s.junction(DROP, YB)
c9 = hang("C9", "10u", 142.24, YC, "+5V_MOT!", C0805)
c10 = hang("C10", "10u", 152.4, YC, "+5V_MOT!", C0805)
c11 = hang("C11", "100n", 162.56, YC, "+5V_MOT!")
s.hbus(YC, [s.pin("FB2", 2), c9[0], c10[0], c11[0]], extra=[147.32, 172.72])
s.power("+5V_MOT", 172.72, YC)
s.flag("+5V_MOT", 147.32, YC)
gnd_rail([c9[1], c10[1], c11[1]], YC + 10.16, at=172.72, extra=[167.64])
s.flag("GND", 167.64, YC + 10.16)
s.text("+3V3_RF: synthesizer and reference.  +3V3: logic and phase shifters.  +5V_MOT: stepper only.\n"
       "Each LP5907 output carries under 10 uF in total, its data sheet maximum. FB2 is a 2 A bead.",
       30.48, 119.38)

# ================================================================ microcontroller
section("Microcontroller", 25.4, 134.62, 195.58, 335.28)
UX, UY = 106.68, 228.6
s.part("U4", "MCU_ST_STM32F0:STM32F072C8Tx", "STM32F072C8T6", UX, UY, {
    1: "+3V3!", 24: "+3V3!", 48: "+3V3!", 9: "+3V3!", 36: "+3V3!", 23: "GND!", 8: "GND!",
    7: "NRST!", 44: "BOOT0!", 5: NC, 6: NC, 2: NC, 3: NC, 4: NC,
    18: "SYN_LD", 19: "SYN_CE", 20: "SYN_PDBRF",                         # synthesizer control
    39: "STEP_IN1", 40: "STEP_IN2", 41: "STEP_IN3", 42: "STEP_IN4",      # stepper
    43: NC, 45: NC, 46: NC, 21: NC, 22: NC,
    25: "PS_LE", 26: "PS_CLK", 27: NC, 28: "PS_SI!",                    # SPI2 to the phase shifters
    10: "HOME", 11: NC, 12: NC, 13: NC,
    14: "SYN_LE", 15: "SYN_CLK", 16: NC, 17: "SYN_DATA",                 # SPI1 to the synthesizer
    29: "LED_STAT", 30: NC, 31: NC, 32: "USB_DM", 33: "USB_DP",
    34: "SWDIO!", 37: "SWCLK!", 38: NC},
    footprint="Package_QFP:LQFP-48_7x7mm_P0.5mm", fields={"LCSC": "C80488"}, fields_at=(UX + 22.86, UY + 30.48))
# Supply pins and decoupling on one rail; VSS and VSSA to ground
YV = UY - 50.8
caps = [hang(f"C{12 + i}", v, UX + 12.7 + 7.62 * i, YV, "+3V3!", fp)
        for i, (v, fp) in enumerate([("100n", C0402), ("100n", C0402), ("100n", C0402), ("100n", C0402),
                                     ("4.7u", C0603), ("1u", C0402), ("10n", C0402)])]
s.hbus(YV, [s.pin("U4", n) for n in (1, 24, 48, 9, 36)] + [c[0] for c in caps], extra=[UX - 10.16])
s.power("+3V3", UX - 10.16, YV)
gnd_rail([c[1] for c in caps], YV + 10.16, at=caps[-1][1][0] + 5.08)
s.text("C12-C15: one per VDD and VBAT pin.  C17, C18 at VDDA.", UX + 10.16, YV - 5.08)
s.hbus(UY + 43.18, [s.pin("U4", 23), s.pin("U4", 8)], extra=[UX - 2.54])
s.power("GND", UX - 2.54, UY + 43.18)
# Reset: pin -> up the left side -> RC and button, then to the SWD header by label
nx, ny = s.pin("U4", 7)
YN = YV - 5.08
s.wire((nx, ny), (UX - 22.86, ny), (UX - 22.86, YN))
C("C19", "100n", UX - 30.48, YN + 3.81, "NRST!", "GND")
s.part("SW1", "Switch:SW_Push", "RESET", UX - 45.72, YN + 5.08, {1: "NRST!", 2: "GND"}, 270,
       "Button_Switch_SMD:SW_SPST_B3U-1000P", fields={"LCSC": "C231329"})
s.hbus(YN, [s.pin("C19", 1), s.pin("SW1", 1)], extra=[UX - 22.86, UX - 55.88])
s.label("NRST", UX - 55.88, YN, 180)
# BOOT0: pull-down and button to +3V3 (USB DFU bootloader)
bx, by = s.pin("U4", 44)
R("R4", "10k", UX - 30.48, by + 3.81, "BOOT0!", "GND")
s.part("SW2", "Switch:SW_Push", "BOOT (USB DFU)", UX - 40.64, by, {1: "+3V3!", 2: "BOOT0!"},
       footprint="Button_Switch_SMD:SW_SPST_B3U-1000P", fields={"LCSC": "C231329"})
s.hbus(by, [(bx, by), s.pin("R4", 1), s.pin("SW2", 2)])
px, py = s.pin("SW2", 1)
s.wire((px, py), (px - 2.54, py), (px - 2.54, py - 5.08))
s.power("+3V3", px - 2.54, py - 5.08)
# SWD header: NRST by label, SWDIO and SWCLK wired from PA13/PA14
s.part("J2", "Connector_Generic:Conn_02x05_Odd_Even", "SWD 2x5 1.27mm", UX + 48.26, UY - 20.32,
       {1: "NRST", 2: "SWCLK!", 3: NC, 4: "SWDIO!", 5: "GND", 6: "GND", 7: "+3V3", 8: "+3V3", 9: NC, 10: NC},
       footprint="Connector_PinHeader_1.27mm:PinHeader_2x05_P1.27mm_Vertical_SMD", fields={"LCSC": "C2935458"})
dx, dy = s.pin("U4", 34)
s.wire((dx, dy), (UX + 63.5, dy), (UX + 63.5, s.pin("J2", 4)[1]), s.pin("J2", 4))
s.label("SWDIO", UX + 22.86, dy)
cx, cy = s.pin("U4", 37)
s.wire((cx, cy), (UX + 66.04, cy), (UX + 66.04, s.pin("J2", 2)[1]), s.pin("J2", 2))
s.label("SWCLK", UX + 22.86, cy)
# Phase shifter bus out to the coupon header (J6) and, by label, to the phase shifters
s.part("J6", "Connector_Generic:Conn_01x05", "Coupon control", UX - 40.64, UY + 30.48,
       {1: "+3V3", 2: "GND", 3: "PS_SI!", 4: "PS_CLK", 5: "PS_LE"}, mirror=True,
       footprint="Connector_PinHeader_2.54mm:PinHeader_1x05_P2.54mm_Vertical", fields={"LCSC": "C492404"})
jx, jy = s.pin("J6", 3)
s.wire((jx, jy), (UX - 25.4, jy), (UX - 25.4, s.pin("U4", 28)[1]), s.pin("U4", 28))
s.label("PS_SI", jx + 2.54, jy)
s.text("J6 drives the phase shifter coupon (address 4)\nfrom the same bus. Same pin order as the\n"
       "coupon's header J5, so the cable is straight:\n1 +3V3, 2 GND, 3 SI, 4 CLK, 5 LE.", UX - 66.04, UY + 48.26)
# Home sensor input
hy = 299.72
s.part("J3", "Connector_Generic:Conn_01x03", "HOME sensor", 40.64, hy, {1: "+3V3", 2: "HOME_IN!", 3: "GND"},
       mirror=True, footprint="Connector_JST:JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical", fields={"LCSC": "C144394"})
R("R10", "10k", 60.96, hy - 3.81, "+3V3", "HOME_IN!")
R("R11", "1k", 71.12, hy, "HOME_IN!", "HOME!", 90)
C("C20", "100n", 81.28, hy + 3.81, "HOME!", "GND")
s.hbus(hy, [s.pin("J3", 2), s.pin("R10", 2), s.pin("R11", 1)])
s.hbus(hy, [s.pin("R11", 2), s.pin("C20", 1)], extra=[88.9])
s.label("HOME", 88.9, hy)
# Status LED
R("R5", "100", 116.84, 299.72, "LED_STAT", "LED_STAT_A!")
s.part("D2", "Device:LED", "WHITE", 116.84, 307.34, {2: "LED_STAT_A!", 1: "GND"}, 90, "LED_SMD:LED_0603_1608Metric")
s.text("SPI1 (PA4-PA7) drives the synthesizer and SPI2 (PB12-PB15) the phase shifters,\n"
       "so the synthesizer bus is quiet while the beam is steered.\n"
       "USB runs from the internal 48 MHz oscillator; no crystal.", 30.48, 330.2)

# ================================================================ stepper driver
section("Stepper driver (28BYJ-48)", 205.74, 279.4, 312.42, 335.28)
SX, SY = 241.3, 304.8
s.part("U10", "Transistor_Array:ULN2003A", "ULN2003AIPWR", SX, SY, {
    1: "STEP_IN1", 2: "STEP_IN2", 3: "STEP_IN3", 4: "STEP_IN4", 5: "GND!", 6: "GND!", 7: "GND!", 8: "GND",
    9: "+5V_MOT", 16: "STEP_OUT1!", 15: "STEP_OUT2!", 14: "STEP_OUT3!", 13: "STEP_OUT4!", 12: NC, 11: NC, 10: NC},
    footprint="Package_SO:TSSOP-16_4.4x5mm_P0.65mm", fields={"LCSC": "C141782"})
s.part("J5", "Connector_Generic:Conn_01x05", "28BYJ-48", SX + 38.1, SY,
       {1: "STEP_OUT1!", 2: "STEP_OUT2!", 3: "STEP_OUT3!", 4: "STEP_OUT4!", 5: "+5V_MOT"},
       footprint="Connector_JST:JST_XH_B5B-XH-A_1x05_P2.50mm_Vertical", fields={"LCSC": "C157991"})
for o, j in ((16, 1), (15, 2), (14, 3), (13, 4)):
    s.wire(s.pin("U10", o), s.pin("J5", j))
gx = SX - 12.7
s.vbus(gx, [s.pin("U10", n) for n in (5, 6, 7)])
s.power("GND", gx, s.pin("U10", 7)[1])
s.text("J5 follows the 28BYJ-48 plug: 1 blue, 2 pink,\n3 yellow, 4 orange, 5 red (+5 V).\n"
       "Unused inputs I5-I7 are grounded.", 210.82, 330.2)

# ================================================================ synthesizer
section("Synthesizer: ADF4351, 2.45 GHz", 200.66, 134.62, 403.86, 274.32)
X5, Y5 = 304.8, 213.36
s.part("U5", "Timer_PLL:ADF4351", "ADF4351BCPZ", X5, Y5, {
    1: "SYN_CLK", 2: "SYN_DATA", 3: "SYN_LE", 4: "SYN_CE", 26: "SYN_PDBRF", 29: "REFIN!",
    19: "SYN_TEMP!", 23: "SYN_VCOM!", 24: "SYN_VREF!", 22: "SYN_RSET!",
    6: "+3V3_RF!", 10: "+3V3_RF!", 16: "+3V3_VCO!", 17: "+3V3_VCO!", 28: "+3V3_RF!", 32: "+3V3_RF!",
    8: "GND!", 9: "GND!", 11: "GND!", 18: "GND!", 21: "GND!", 27: "GND!", 31: "GND!", 33: "GND!",
    25: "SYN_LD", 30: "SYN_MUXOUT!", 12: "RFOUT_P!", 13: "RFOUT_N!", 14: NC, 15: NC,
    20: "VTUNE!", 7: "CP_OUT!", 5: NC},
    fields={"LCSC": "C654681"}, fields_at=(X5 + 10.16, Y5 + 35.56))
# Supply pins: the two VCO pins on a higher wire, the four others in two pairs either side
s.hbus(Y5 - 33.02, [s.pin("U5", 6), s.pin("U5", 10)], extra=[X5 - 12.7])
s.power("+3V3_RF", X5 - 12.7, Y5 - 33.02)
s.hbus(Y5 - 33.02, [s.pin("U5", 28), s.pin("U5", 32)], extra=[X5 + 10.16])
s.power("+3V3_RF", X5 + 10.16, Y5 - 33.02)
s.hbus(Y5 - 38.1, [s.pin("U5", 16), s.pin("U5", 17)], extra=[X5 - 1.27])
s.power("+3V3_VCO", X5 - 1.27, Y5 - 38.1)
# Decoupling: +3V3_RF caps, FB3, +3V3_VCO caps on one row
YD = Y5 - 58.42
rf_caps = [hang(f"C{24 + i}", v, 226.06 + 7.62 * i, YD, "+3V3_RF!")
           for i, v in enumerate(["100n", "10p"] * 4)]
s.part("FB3", "Device:FerriteBead", "600R@100MHz", 294.64, YD, {1: "+3V3_RF!", 2: "+3V3_VCO!"}, 90, L0603)
vco_caps = [hang("C21", "4.7u", 304.8, YD, "+3V3_VCO!", C0603), hang("C22", "100n", 312.42, YD, "+3V3_VCO!"),
            hang("C23", "10p", 320.04, YD, "+3V3_VCO!")]
s.hbus(YD, [c[0] for c in rf_caps] + [s.pin("FB3", 1)], extra=[220.98])
s.power("+3V3_RF", 220.98, YD)
s.hbus(YD, [s.pin("FB3", 2)] + [c[0] for c in vco_caps], extra=[327.66, 335.28])
s.flag("+3V3_VCO", 327.66, YD)
s.power("+3V3_VCO", 335.28, YD)
gnd_rail([c[1] for c in rf_caps + vco_caps], YD + 10.16, at=220.98)
s.text("C21-C23 at VVCO, C24/C25 at AVDD, C26/C27 at DVDD, C28/C29 at SDVDD, C30/C31 at VP.\n"
       "Each pair sits at its pin on the board; the layout script draws those connections.", 220.98, YD - 10.16)
# Reference: 25 MHz oscillator, series resistor and DC block into REFIN
ry = s.pin("U5", 29)[1]
YX = 226.06
s.part("Y1", "Oscillator:ASE-xxxMHz", "25MHz CMOS", YX, ry,
       {1: "+3V3_RF!", 2: "GND", 3: "XO_OUT!", 4: "+3V3_RF!"}, fields={"LCSC": "C20617587"},
       fields_at=(YX + 5.08, ry + 7.62))
R("R17", "33", 238.76, ry, "XO_OUT!", "REF_R!", 90)
C("C39", "1n", 251.46, ry, "REF_R!", "REFIN!", 90)
s.wire(s.pin("Y1", 3), s.pin("R17", 1))
s.wire(s.pin("R17", 2), s.pin("C39", 1))
s.wire(s.pin("C39", 2), s.pin("U5", 29))
s.label("REFIN", 264.16, ry)
vy = ry - 10.16
C("C38", "100n", YX - 17.78, vy + 3.81, "+3V3_RF!", "GND")
s.hbus(vy, [s.pin("Y1", 4), s.pin("C38", 1)], extra=[YX - 10.16, YX - 5.08])
s.wire((YX - 10.16, vy), (YX - 10.16, ry), s.pin("Y1", 1))
s.power("+3V3_RF", YX - 5.08, vy)
# Bias pins: each fanned out to a part, all returned to the ground wire under the chip
bias_top = Y5 + 20.32
for ref, val, pin, x in (("C34", "100n", 19, X5 - 48.26), ("C32", "100n", 23, X5 - 40.64),
                         ("C33", "100n", 24, X5 - 33.02), ("R12", "5.1k", 22, X5 - 25.4)):
    net = s.netmap[("U5", str(pin))] + "!"
    if ref.startswith("R"):
        R(ref, val, x, bias_top + 3.81, net, "GND!")
    else:
        C(ref, val, x, bias_top + 3.81, net, "GND!")
    px, py = s.pin("U5", pin)
    s.wire((px, py), (x, py), s.pin(ref, 1))
gnd_pins = [s.pin("U5", n) for n in (8, 9, 11, 18, 21, 27, 31, 33)]
gnd_pins += [s.pin(r, 2) for r in ("C34", "C32", "C33", "R12")]
gnd_rail(gnd_pins, Y5 + 30.48, at=X5 - 15.24)
# MUXOUT to a test pad for probing the PLL (lock detect reaches the MCU on LD)
mx, my = s.pin("U5", 30)
s.part("TP1", "Connector:TestPoint", "MUXOUT", mx + 7.62, my - 5.08, {1: "SYN_MUXOUT!"},
       footprint="TestPoint:TestPoint_Pad_D1.0mm")
s.wire((mx, my), (mx + 7.62, my), s.pin("TP1", 1))
s.label("SYN_MUXOUT", mx + 1.27, my)
# Default-off pull-downs on CE and PDB_RF
R("R13", "10k", 248.92, 196.85, "SYN_CE", "GND")
R("R14", "10k", 259.08, 196.85, "SYN_PDBRF", "GND")
# RF output A+: pull-up and DC block, then by label to the filters
py = s.pin("U5", 12)[1]
R("R18", "49.9", X5 + 40.64, py - 3.81, "+3V3_VCO", "RFOUT_P!")
C("C40", "100p", X5 + 50.8, py, "RFOUT_P!", "RF_SYN", 90)
s.hbus(py, [s.pin("U5", 12), s.pin("R18", 2), s.pin("C40", 1)])
s.label("RFOUT_P", X5 + 25.4, py)
# RF output A-: terminated the same way as A+, drawn below and to the right of A+
nx, ny = s.pin("U5", 13)
ly = ny + 10.16
R("R19", "49.9", X5 + 71.12, ly - 3.81, "+3V3_VCO", "RFOUT_N!")
C("C41", "100p", X5 + 81.28, ly, "RFOUT_N!", "RFN_T!", 90)
R("R20", "49.9", X5 + 91.44, ly + 3.81, "RFN_T!", "GND")
s.wire((nx, ny), (X5 + 25.4, ny), (X5 + 25.4, ly))
s.hbus(ly, [s.pin("R19", 2), s.pin("C41", 1)], extra=[X5 + 25.4])
s.wire(s.pin("C41", 2), s.pin("R20", 1))
s.label("RFOUT_N", X5 + 33.02, ly)
# RF ground for the two pull-ups: their supply ends share one bypassed node beside the resistors
C("C50", "10p", X5 + 60.96, py - 12.7, "+3V3_VCO", "GND")
C("C51", "100n", X5 + 71.12, py - 12.7, "+3V3_VCO", "GND")
s.text("C50, C51: at the supply ends\nof R18 and R19.", X5 + 55.88, py - 26.67)
# Loop filter: 50 kHz bandwidth, 50 degrees phase margin, ICP 2.5 mA, KVCO 40 MHz/V
vy = s.pin("U5", 20)[1]
R("R16", "1.3k", X5 + 35.56, vy + 3.81, "VTUNE!", "CP_OUT!")
C("C37", "390p", X5 + 45.72, vy + 3.81, "VTUNE!", "GND")
s.hbus(vy, [s.pin("U5", 20), s.pin("R16", 1), s.pin("C37", 1)])
s.label("VTUNE", X5 + 22.86, vy)
cx, cy = s.pin("U5", 7)
fy = cy + 10.16
C("C35", "1.8n", X5 + 30.48, fy + 3.81, "CP_OUT!", "GND")
R("R15", "330", X5 + 40.64, fy + 3.81, "CP_OUT!", "LF_RC!")
C("C36", "27n", X5 + 40.64, fy + 11.43, "LF_RC!", "GND", fp=C1206)
s.wire((cx, cy), (X5 + 25.4, cy), (X5 + 25.4, fy))
s.hbus(fy, [s.pin("C35", 1), s.pin("R16", 2), s.pin("R15", 1)], extra=[X5 + 25.4])
s.label("CP_OUT", X5 + 26.67, fy)
s.text("Loop filter: 50 kHz, 50 deg, ICP 2.5 mA.\nC35-C37 are C0G.", X5 + 50.8, fy + 10.16)
s.text("25 MHz PFD: N = 96.4 at 2410 MHz (fractional-N),\n98 at 2450 MHz (integer-N). Checked in scripts/pll_loop.py.\n"
       "R13 and R14 hold the synthesizer off and its\noutput muted until firmware enables them.", 205.74, 269.24)

# ================================================================ RF chain to the divider
section("Harmonic filters, 7 dB pad, test port", 223.52, 25.4, 403.86, 124.46)
y0 = 76.2
s.part("FL1", "phased_array:2450LP14B100", "2450LP14B100", 254, y0, {2: "RF_SYN", 5: "RF_F1!", 1: "GND"},
       fields={"LCSC": "C3155792"})
R("R21", "130", 271.78, y0 + 7.62, "RF_F1!", "GND")
R("R22", "45.3", 281.94, y0, "RF_F1!", "RF_PAD!", 90)
R("R23", "130", 292.1, y0 + 7.62, "RF_PAD!", "GND")
s.part("FL2", "phased_array:2450LP14B100", "2450LP14B100", 309.88, y0, {2: "RF_PAD!", 5: "RF_F2!", 1: "GND"},
       fields={"LCSC": "C3155792"})
R("R24", "0R", 332.74, y0, "RF_F2!", "RF_DIV_IN!", 90)
R("R25", "0R", 342.9, y0 - 11.43, "RF_EXT!", "RF_DIV_IN!", dnp=True)
s.part("J4", "Connector:Conn_Coaxial", "SMA vertical", 353.06, y0 - 25.4, {1: "RF_EXT!", 2: "GND"},
       footprint="phased_array:SMA_BAT_BWSMA-KE-Z001_Vertical", fields={"LCSC": "C496549"})
s.hbus(y0, [s.pin("FL1", 5), s.pin("R21", 1), s.pin("R22", 1)])
s.hbus(y0, [s.pin("R22", 2), s.pin("R23", 1), s.pin("FL2", 2)])
s.wire(s.pin("FL2", 5), s.pin("R24", 1))
s.hbus(y0, [s.pin("R24", 2), s.pin("R25", 2)], extra=[355.6])
s.wire(s.pin("R25", 1), (342.9, y0 - 25.4), s.pin("J4", 1))
s.label("RF_DIV_IN", 355.6, y0)
s.label("RF_EXT", 342.9, y0 - 22.86, 90)
s.text("R21-R23: 7 dB pi pad. It sets -13 dBm total into the antennas with the ADF4351 at +5 dBm.\n"
       "R24 fitted: the synthesizer drives the array. Move it to R25 to drive the array from J4 with a VNA.\n"
       "FL1 and FL2 sit either side of the pad so their rejection adds.", 228.6, 111.76)

# ================================================================ divider, phase shifters, patches
section("Printed 1:4 Wilkinson, phase shifters, patches", 408.94, 25.4, 581.66, 360.68)
QW = "70.7R quarter-wave"
PX = 520.7
PS_Y = [91.44, 167.64, 243.84, 320.04]
LINE = [y - 10.16 for y in PS_Y]                    # height of each shifter's RF pins
BUS = {"PS_SI": (24, PX + 43.18), "PS_CLK": (23, PX + 45.72), "PS_LE": (22, PX + 48.26)}
for i, y in enumerate(PS_Y):
    n = i + 1
    a0 = "+3V3" if i & 1 else "GND"
    a1 = "+3V3" if i & 2 else "GND"
    u = f"U{6 + i}"
    s.part(u, "phased_array:PE44820", "PE44820", PX, y, {
        18: f"PS{n}_IN!", 7: f"ANT{n}!", 2: "+3V3!", 3: "+3V3", 1: "GND",
        24: "PS_SI!", 23: "PS_CLK!", 22: "PS_LE!", 32: a0, 31: a1, 30: "GND", 29: "GND",
        28: NC, 27: NC, 26: NC, 25: NC, 20: "GND", 4: "GND"},
        footprint=QFN32, fields={"LCSC": "C6250847"})
    s.text(f"address {i}", PX - 5.08, y + 30.48)
    # supply pin and its decoupling
    ty = y - 27.94
    ca = hang(f"C{42 + 2 * i}", "100n", PX + 5.08, ty, "+3V3!")
    cb = hang(f"C{43 + 2 * i}", "100p", PX + 15.24, ty, "+3V3!")
    s.hbus(ty, [s.pin(u, 2), ca[0], cb[0]], extra=[PX - 5.08])
    s.power("+3V3", PX - 5.08, ty)
    s.hbus(ty + 10.16, [ca[1], cb[1]], extra=[PX + 20.32])
    s.power("GND", PX + 20.32, ty + 10.16)
    # antenna
    s.part(f"AE{n}", "phased_array:PATCH", f"Patch {n}", PX + 27.94, LINE[i] - 5.08, {1: f"ANT{n}!", 2: "GND"},
           fields_at=(PX + 35.56, LINE[i] - 12.7))
    s.wire(s.pin(u, 7), s.pin(f"AE{n}", 1))
    s.label(f"ANT{n}", PX + 17.78, LINE[i])
    # second-stage divider arm
    s.part(f"TL{3 + i}", "phased_array:MLIN_QW", QW, 482.6, LINE[i],
           {1: "DIV_A!" if i < 2 else "DIV_B!", 2: f"PS{n}_IN!"})
    s.wire(s.pin(f"TL{3 + i}", 2), s.pin(u, 18))
    s.label(f"PS{n}_IN", 491.49, LINE[i])
# Shared serial bus down the right of the column
top = PS_Y[0] - 5.08
for net, (pin, x) in BUS.items():
    s.vbus(x, [s.pin(f"U{6 + i}", pin) for i in range(4)], extra=[top])
    s.label(net, x, top, 90)
lx, ly = BUS["PS_LE"][1], s.pin("U9", 22)[1]
R("R9", "10k", lx, ly + 7.62, "PS_LE!", "GND")
s.wire((lx, ly), s.pin("R9", 1))
s.text("R9 holds LE low\nwhile the MCU resets.", lx + 2.54, ly + 17.78)
# Divider: first stage TL1/TL2 with R26, second stage TL3-TL6 with R27/R28
for k, name in enumerate(["DIV_A", "DIV_B"]):
    ya, yb = LINE[2 * k], LINE[2 * k + 1]
    mid = (ya + yb) / 2
    R(f"R{27 + k}", "100", 495.3, mid, f"PS{2 * k + 1}_IN!", f"PS{2 * k + 2}_IN!")
    tee(f"R{27 + k}", 1, ya)
    tee(f"R{27 + k}", 2, yb)
    s.part(f"TL{1 + k}", "phased_array:MLIN_QW", QW, 452.12, mid, {1: "RF_DIV_IN!", 2: f"{name}!"})
    s.wire(s.pin(f"TL{3 + 2 * k}", 1), (467.36, ya), (467.36, yb), s.pin(f"TL{4 + 2 * k}", 1))
    s.wire(s.pin(f"TL{1 + k}", 2), (467.36, mid))
    s.junction(467.36, mid)
    s.label(name, 461.01, mid)
R("R26", "100", 467.36, (LINE[1] + LINE[2]) / 2, "DIV_A!", "DIV_B!")
s.wire(s.pin("R26", 1), (467.36, LINE[1]))
s.wire(s.pin("R26", 2), (467.36, LINE[2]))
s.junction(467.36, LINE[1])
s.junction(467.36, LINE[2])
ma, mb = (LINE[0] + LINE[1]) / 2, (LINE[2] + LINE[3]) / 2
s.wire(s.pin("TL1", 1), (436.88, ma), (436.88, mb), s.pin("TL2", 1))
s.wire((436.88, (ma + mb) / 2), (424.18, (ma + mb) / 2))
s.junction(436.88, (ma + mb) / 2)
s.label("RF_DIV_IN", 424.18, (ma + mb) / 2, 180)
s.text("TL1-TL6 are printed copper, not parts. Their dimensions\ncome from the ADS divider design.\n"
       "RF2 faces the divider; RF1, the better-matched port,\nfaces the antenna.\n"
       "OPT pin low and S/P high select serial mode;\nthe OPT bit is sent in the serial word.\n"
       "Patches are via-fed from L4. A shorting via at each\npatch centre gives RF1 a DC path to ground.",
       411.48, 355.6)

if __name__ == "__main__":
    print("wrote", os.path.normpath(s.write(OUT)), len(s.parts), "parts")
