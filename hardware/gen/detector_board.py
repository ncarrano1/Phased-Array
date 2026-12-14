"""Detector board schematic. Run:  python3 hardware/gen/detector_board.py

Parts in a section are joined by wires; power uses power symbols. Net labels are
used only for nets that run between sections. A net name ending in "!" marks a
pin that this file wires itself.
"""
import os
from schgen import Schematic, NC

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "detector_board", "detector_board.kicad_sch")

R0402 = "Resistor_SMD:R_0402_1005Metric"
C0402 = "Capacitor_SMD:C_0402_1005Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
L0603 = "Inductor_SMD:L_0603_1608Metric"
LDO = "Regulator_Linear:LP5907MFX-3.3"
SMA = "phased_array:SMA_BAT_BWSMA-KE-Z001_Vertical"

s = Schematic("detector_board", "2.4 GHz 1x4 phased array: detector board", date="2026-12-12")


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
    px, py = s.pin(ref, pin)
    s.wire((px, py), (px, y))
    s.junction(px, y)


def section(title, x1, y1, x2, y2):
    s.box(x1, y1, x2, y2)
    s.text(title, x1 + 2.54, y1 + 6.35, size=2.54, bold=True)


# ================================================================ USB and power
section("USB and power", 25.4, 25.4, 236.22, 147.32)
JX, JY = 50.8, 63.5
s.part("J1", "Connector:USB_C_Receptacle_USB2.0_16P", "TYPE-C-31-M-12", JX, JY,
       {"A4": "VBUS!", "A5": "CC1!", "B5": "CC2!", "A6": "USB_DP!", "B6": "USB_DP!", "A7": "USB_DM!",
        "B7": "USB_DM!", "A8": NC, "B8": NC, "A1": "GND!", "SH": "GND!"},
       footprint="Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12", fields={"LCSC": "C165948"})
s.hbus(JY + 25.4, [s.pin("J1", "A1"), s.pin("J1", "SH")], extra=[JX - 3.81])
s.power("GND", JX - 3.81, JY + 25.4)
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
R("R2", "5.1k", 76.2, s.pin("J1", "B5")[1] + 3.81, "CC2!", "GND")
s.wire(s.pin("J1", "B5"), s.pin("R2", 1))
R("R1", "5.1k", 86.36, s.pin("J1", "A5")[1] + 3.81, "CC1!", "GND")
s.wire(s.pin("J1", "A5"), s.pin("R1", 1))
# Row A: VBUS -> fuse -> +5V -> FB1 -> +5V_A (log detector)
YA = s.pin("J1", "A4")[1]
s.part("F1", "Device:Polyfuse", "500mA hold", 91.44, YA, {1: "VBUS!", 2: "+5V!"}, 90, "Fuse:Fuse_1206_3216Metric",
       fields={"LCSC": "C69688"})
s.hbus(YA, [s.pin("J1", "A4"), s.pin("F1", 1)], extra=[71.12, 78.74])
s.power("VBUS", 71.12, YA)
s.flag("VBUS", 78.74, YA)
DROP = 124.46
c1 = hang("C1", "10u", 101.6, YA, "+5V!", C0805)
c2 = hang("C2", "100n", 111.76, YA, "+5V!")
s.part("FB1", "Device:FerriteBead", "600R@100MHz", 134.62, YA, {1: "+5V!", 2: "+5V_A!"}, 90, L0603)
s.hbus(YA, [s.pin("F1", 2), c1[0], c2[0], s.pin("FB1", 1)], extra=[106.68, 116.84, DROP])
s.power("+5V", 106.68, YA)
s.flag("+5V", 116.84, YA)
gnd_rail([c1[1], c2[1]], YA + 10.16, extra=[106.68])
s.flag("GND", 106.68, YA + 10.16)
c3 = hang("C3", "10u", 147.32, YA, "+5V_A!", C0805)
c4 = hang("C4", "100n", 157.48, YA, "+5V_A!")
s.hbus(YA, [s.pin("FB1", 2), c3[0], c4[0]], extra=[165.1, 172.72])
s.flag("+5V_A", 165.1, YA)
s.power("+5V_A", 172.72, YA)
gnd_rail([c3[1], c4[1]], YA + 10.16)
# Row B: +5V -> U2 -> +3V3 (microcontroller), power LED
YB = YA + 30.48
c5 = hang("C5", "1u", 132.08, YB, "+5V!")
s.part("U2", LDO, "LP5907MFX-3.3", 152.4, YB + 2.54,
       {1: "+5V!", 3: "+5V!", 5: "+3V3!", 2: "GND!"}, fields={"LCSC": "C80670"})
ex, ey = s.pin("U2", 3)
s.wire((ex, ey), (ex - 2.54, ey), (ex - 2.54, YB))
s.hbus(YB, [c5[0], s.pin("U2", 1)], extra=[DROP, ex - 2.54])
s.wire((DROP, YA), (DROP, YB))
c6 = hang("C6", "1u", 167.64, YB, "+3V3!")
c7 = hang("C7", "1u", 177.8, YB, "+3V3!")
DROP2 = 185.42
R("R3", "1k", 195.58, YB + 3.81, "+3V3!", "LED_PWR!")
s.part("D1", "Device:LED", "RED", 195.58, YB + 11.43, {2: "LED_PWR!", 1: "GND"}, 90, "LED_SMD:LED_0603_1608Metric")
s.hbus(YB, [s.pin("U2", 5), c6[0], c7[0], s.pin("R3", 1)], extra=[DROP2, 208.28])
s.power("+3V3", 208.28, YB)
gnd_rail([c5[1], s.pin("U2", 2), c6[1], c7[1]], YB + 12.7)
# Rows C and D: filtered branches of +3V3 for the LNA and for the ADC reference (VDDA)
YC, YE = YB + 25.4, YB + 48.26
for y, fb, net, ca, cb, flag in ((YC, "FB2", "+3V3_LNA", ("C8", "100n"), ("C9", "100p"), True),
                                 (YE, "FB3", "+3V3A", ("C10", "1u"), ("C11", "10n"), True)):
    s.part(fb, "Device:FerriteBead", "600R@100MHz", DROP2 + 10.16, y, {1: "+3V3!", 2: net + "!"}, 90, L0603)
    p1 = hang(ca[0], ca[1], DROP2 + 20.32, y, net + "!")
    p2 = hang(cb[0], cb[1], DROP2 + 30.48, y, net + "!")
    s.hbus(y, [s.pin(fb, 2), p1[0], p2[0]], extra=[DROP2 + 35.56, DROP2 + 43.18])
    s.flag(net, DROP2 + 35.56, y)
    s.power(net, DROP2 + 43.18, y)
    gnd_rail([p1[1], p2[1]], y + 10.16)
s.wire((DROP2, YB), (DROP2, YC), s.pin("FB2", 1))
s.wire((DROP2, YC), (DROP2, YE), s.pin("FB3", 1))
s.junction(DROP2, YB)
s.junction(DROP2, YC)
s.text("The AD8318 needs 4.5 to 5.5 V, so it runs from USB 5 V through FB1.\n"
       "+3V3_LNA feeds the LNA; +3V3A is VDDA, the ADC reference.", 30.48, 144.78)

# ================================================================ microcontroller
section("Microcontroller", 25.4, 157.48, 195.58, 335.28)
UX, UY = 106.68, 248.92
used = {1: "+3V3!", 24: "+3V3!", 48: "+3V3!", 36: "+3V3!", 9: "+3V3A!", 23: "GND!", 35: "GND!", 47: "GND!", 8: "GND!",
        7: "NRST!", 44: "BOOT0!", 11: "DET_ADC", 12: "DET_TEMP", 13: "LNA_PD",
        29: "LED_STAT", 32: "USB_DM", 33: "USB_DP", 34: "SWDIO!", 37: "SWCLK!"}
s.part("U3", "MCU_ST_STM32F0:STM32F072C8Tx", "STM32F072C8T6", UX, UY,
       {n: used.get(n, NC) for n in range(1, 49)},
       footprint="Package_QFP:LQFP-48_7x7mm_P0.5mm", fields={"LCSC": "C80488"}, fields_at=(UX + 22.86, UY + 30.48))
YV = UY - 50.8
caps = [hang(f"C{12 + i}", v, UX + 15.24 + 7.62 * i, YV, "+3V3!", fp)
        for i, (v, fp) in enumerate([("100n", C0402), ("100n", C0402), ("100n", C0402), ("100n", C0402),
                                     ("4.7u", C0603)])]
vx, vy = s.pin("U3", 36)                            # VDDIO2 jogs right, leaving room for VDDA's symbol
s.wire((vx, vy), (vx, vy - 2.54), (UX + 10.16, vy - 2.54), (UX + 10.16, YV))
s.hbus(YV, [s.pin("U3", n) for n in (1, 24, 48)] + [c[0] for c in caps], extra=[UX - 10.16, UX + 10.16])
s.power("+3V3", UX - 10.16, YV)
s.power("+3V3A", *s.pin("U3", 9), text_at=(UX + 3.81, UY - 46.99))
gnd_rail([c[1] for c in caps], YV + 10.16, at=caps[-1][1][0] + 5.08)
s.text("C12-C15: one per VDD and VBAT pin.  C10, C11 (power section) at VDDA.", UX + 10.16, YV - 5.08)
s.hbus(UY + 43.18, [s.pin("U3", 23), s.pin("U3", 8)], extra=[UX - 2.54])
s.power("GND", UX - 2.54, UY + 43.18)
nx, ny = s.pin("U3", 7)
YN = YV - 5.08
s.wire((nx, ny), (UX - 22.86, ny), (UX - 22.86, YN))
C("C17", "100n", UX - 30.48, YN + 3.81, "NRST!", "GND")
s.part("SW1", "Switch:SW_Push", "RESET", UX - 45.72, YN + 5.08, {1: "NRST!", 2: "GND"}, 270,
       "Button_Switch_SMD:SW_SPST_B3U-1000P", fields={"LCSC": "C231329"})
s.hbus(YN, [s.pin("C17", 1), s.pin("SW1", 1)], extra=[UX - 22.86, UX - 55.88])
s.label("NRST", UX - 55.88, YN, 180)
bx, by = s.pin("U3", 44)
R("R4", "10k", UX - 30.48, by + 3.81, "BOOT0!", "GND")
s.part("SW2", "Switch:SW_Push", "BOOT (USB DFU)", UX - 40.64, by, {1: "+3V3!", 2: "BOOT0!"},
       footprint="Button_Switch_SMD:SW_SPST_B3U-1000P", fields={"LCSC": "C231329"})
s.hbus(by, [(bx, by), s.pin("R4", 1), s.pin("SW2", 2)])
px, py = s.pin("SW2", 1)
s.wire((px, py), (px - 2.54, py), (px - 2.54, py - 5.08))
s.power("+3V3", px - 2.54, py - 5.08)
s.part("J2", "Connector_Generic:Conn_02x05_Odd_Even", "SWD 2x5 1.27mm", UX + 48.26, UY - 20.32,
       {1: "NRST", 2: "SWCLK!", 3: NC, 4: "SWDIO!", 5: "GND", 6: "GND", 7: "+3V3", 8: "+3V3", 9: NC, 10: NC},
       footprint="Connector_PinHeader_1.27mm:PinHeader_2x05_P1.27mm_Vertical_SMD", fields={"LCSC": "C2935458"})
dx, dy = s.pin("U3", 34)
s.wire((dx, dy), (UX + 63.5, dy), (UX + 63.5, s.pin("J2", 4)[1]), s.pin("J2", 4))
s.label("SWDIO", UX + 22.86, dy)
cx, cy = s.pin("U3", 37)
s.wire((cx, cy), (UX + 66.04, cy), (UX + 66.04, s.pin("J2", 2)[1]), s.pin("J2", 2))
s.label("SWCLK", UX + 22.86, cy)
R("R5", "100", 116.84, 312.42, "LED_STAT", "LED_STAT_A!")
s.part("D2", "Device:LED", "WHITE", 116.84, 320.04, {2: "LED_STAT_A!", 1: "GND"}, 90, "LED_SMD:LED_0603_1608Metric")
s.text("PA1 (ADC_IN1) reads detector power and PA2 (ADC_IN2) the AD8318 temperature output.\n"
       "PA3 high powers the LNA down, for reading the detector floor.", 30.48, 330.2)

# ================================================================ receive chain
section("Receive chain: patch, band-pass filter, LNA, band-pass filter, AD8318 log detector", 241.3, 25.4, 502.92, 165.1)
y0 = 101.6
s.part("AE1", "phased_array:PATCH", "RX patch", 251.46, y0 - 5.08, {1: "ANT!", 2: "GND"}, mirror=True,
       fields_at=(252.73, y0 - 12.7))
R("R6", "0R", 261.62, y0, "ANT!", "BPF_IN!", 90)
R("R7", "0R", 271.78, y0 - 7.62, "RF_EXT!", "BPF_IN!", dnp=True)
s.part("J3", "Connector:Conn_Coaxial", "SMA vertical", 284.48, y0 - 20.32, {1: "RF_EXT!", 2: "GND"}, footprint=SMA,
       fields={"LCSC": "C496549"})
s.part("FL1", "phased_array:SLFB18_2G45", "SLFB18-2R450G-07TF", 289.56, y0, {4: "BPF_IN!", 2: "BPF_OUT!", 1: "GND"},
       fields={"LCSC": "C96751"}, fields_at=(287.02, y0 - 7.62))
C("C18", "100p", 304.8, y0, "BPF_OUT!", "LNA_IN!", 90)
s.part("U4", "phased_array:TRF37D73", "TRF37D73", 322.58, y0 + 2.54,
       {2: "LNA_IN!", 7: "LNA_OUT!", 5: "LNA_PD!", 1: "+3V3_LNA", 9: "GND"}, fields={"LCSC": "C2151367"})
s.part("L1", "Device:L", "18n", 337.82, y0 - 3.81, {1: "+3V3_LNA", 2: "LNA_OUT!"}, 0, "Inductor_SMD:L_0402_1005Metric")
C("C19", "100p", 345.44, y0, "LNA_OUT!", "BPF2_IN!", 90)
s.part("FL2", "phased_array:SLFB18_2G45", "SLFB18-2R450G-07TF", 358.14, y0, {4: "BPF2_IN!", 2: "DET_IN!", 1: "GND"},
       fields={"LCSC": "C96751"}, fields_at=(355.6, y0 - 7.62))
R("R8", "52.3", 370.84, y0 + 3.81, "DET_IN!", "GND")
C("C20", "1n", 378.46, y0, "DET_IN!", "DET_INHI!", 90)
DX, DY = 406.4, y0 + 5.08
s.part("U5", "phased_array:AD8318", "AD8318ACPZ", DX, DY, {
    14: "DET_INHI!", 15: "DET_INLO!", 6: "DET_VOUT!", 7: "DET_VOUT!", 13: "DET_TEMP_RAW!", 5: "DET_CLPF!",
    10: "DET_TADJ!", 3: "+5V_A!", 16: "+5V_A!", 9: "+5V_A!", 1: "GND!", 8: "GND!"},
    fields={"LCSC": "C578694"}, fields_at=(DX - 12.7, DY + 22.86))
# RF path
s.wire(s.pin("AE1", 1), s.pin("R6", 1))
s.hbus(y0, [s.pin("R6", 2), s.pin("R7", 2), s.pin("FL1", 4)])
s.wire(s.pin("R7", 1), (271.78, y0 - 20.32), s.pin("J3", 1))
s.wire(s.pin("FL1", 2), s.pin("C18", 1))
s.wire(s.pin("C18", 2), s.pin("U4", 2))
s.hbus(y0, [s.pin("U4", 7), s.pin("L1", 2), s.pin("C19", 1)])
s.wire(s.pin("C19", 2), s.pin("FL2", 4))
s.hbus(y0, [s.pin("FL2", 2), s.pin("R8", 1), s.pin("C20", 1)])
s.wire(s.pin("C20", 2), s.pin("U5", 14))
s.label("ANT", 252.73, y0)
s.label("RF_EXT", 271.78, y0 - 17.78, 90)
# LNA power-down from the microcontroller
px, py = s.pin("U4", 5)
s.wire((px, py), (px - 2.54, py), (px - 2.54, py + 7.62))
s.label("LNA_PD", px - 2.54, py + 7.62, 180)
# Detector: INLO decoupled, supply pins and decoupling on one wire, grounds together
ix, iy = s.pin("U5", 15)
C("C21", "1n", ix - 5.08, iy + 3.81, "DET_INLO!", "GND")
s.wire((ix, iy), s.pin("C21", 1))
ty = DY - 25.4
dcaps = [hang(f"C{22 + i}", v, DX + 12.7 + 10.16 * i, ty, "+5V_A!") for i, v in enumerate(["100n", "100p", "100n", "100p"])]
s.hbus(ty, [s.pin("U5", n) for n in (3, 16, 9)] + [c[0] for c in dcaps], extra=[DX - 10.16])
s.power("+5V_A", DX - 10.16, ty)
gnd_rail([c[1] for c in dcaps], ty + 10.16, at=dcaps[-1][1][0] + 5.08)
s.hbus(DY + 17.78, [s.pin("U5", 1), s.pin("U5", 8)], extra=[DX])
s.power("GND", DX, DY + 17.78)
# Outputs: VOUT tied to VSET (measurement mode), RC filters to the ADC, CLPF and TADJ parts
ox, oy = s.pin("U5", 6)
s.wire((ox, oy), s.pin("U5", 7))
R("R11", "499", ox + 5.08, s.pin("U5", 10)[1] + 3.81, "DET_TADJ!", "GND")
s.wire(s.pin("U5", 10), s.pin("R11", 1))
C("C28", "10n", ox + 15.24, s.pin("U5", 5)[1] + 3.81, "DET_CLPF!", "GND")
s.wire(s.pin("U5", 5), s.pin("C28", 1))
tyy = s.pin("U5", 13)[1]
R("R10", "1k", ox + 30.48, tyy, "DET_TEMP_RAW!", "DET_TEMP!", 90)
C("C27", "100n", ox + 40.64, tyy + 3.81, "DET_TEMP!", "GND")
s.wire(s.pin("U5", 13), s.pin("R10", 1))
s.hbus(tyy, [s.pin("R10", 2), s.pin("C27", 1)], extra=[ox + 45.72])
s.label("DET_TEMP", ox + 45.72, tyy)
R("R9", "1k", ox + 20.32, oy, "DET_VOUT!", "DET_ADC!", 90)
C("C26", "100n", ox + 60.96, oy + 3.81, "DET_ADC!", "GND")
s.wire((ox, oy), s.pin("R9", 1))
s.hbus(oy, [s.pin("R9", 2), s.pin("C26", 1)], extra=[ox + 66.04])
s.label("DET_ADC", ox + 66.04, oy)
s.text("R6 fitted: the patch feeds the chain. Move it to R7 to inject a known signal at J3: -10 dBm at most,\n"
       "because the LNA can drive the AD8318 past its +12 dBm rating.\n"
       "FL2 keeps the LNA's wideband noise (1 MHz to 6 GHz) out of the detector, which is just as wide.\n"
       "C22/C23 at VPSI, C24/C25 at VPSO. VOUT tied to VSET: measurement mode, about -24.4 mV/dB.\n"
       "R11 = 499 ohm is the temperature compensation value the datasheet gives for 2.2 GHz.\n"
       "Line-up at the beam peak: about -48 dBm at the patch, -1.8 dB filter, +19.5 dB LNA, -1.8 dB filter,\n"
       "about -32 dBm at the AD8318.", 246.38, 152.4)

if __name__ == "__main__":
    print("wrote", os.path.normpath(s.write(OUT)), len(s.parts), "parts")
