"""Generate hardware/lib/phased_array.kicad_sym (KiCad 10 format).

Run:  python3 hardware/gen/gen_symbols.py
"""
import os

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib", "phased_array.kicad_sym")

def prop(name, val, x, y, hide=False):
    h = "\n\t\t\t(hide yes)" if hide else ""
    return f'''\t\t(property "{name}" "{val}"
\t\t\t(at {x} {y} 0)
\t\t\t(show_name no)
\t\t\t(do_not_autoplace no){h}
\t\t\t(effects
\t\t\t\t(font
\t\t\t\t\t(size 1.27 1.27)
\t\t\t\t)
\t\t\t)
\t\t)
'''

def pin(num, name, typ, x, y, ang, hide=False, length=2.54):
    h = "\n\t\t\t\t(hide yes)" if hide else ""
    return f'''\t\t\t(pin {typ} line
\t\t\t\t(at {x} {y} {ang})
\t\t\t\t(length {length}){h}
\t\t\t\t(name "{name}"
\t\t\t\t\t(effects
\t\t\t\t\t\t(font
\t\t\t\t\t\t\t(size 1.27 1.27)
\t\t\t\t\t\t)
\t\t\t\t\t)
\t\t\t\t)
\t\t\t\t(number "{num}"
\t\t\t\t\t(effects
\t\t\t\t\t\t(font
\t\t\t\t\t\t\t(size 1.27 1.27)
\t\t\t\t\t\t)
\t\t\t\t\t)
\t\t\t\t)
\t\t\t)
'''

def rect(x1, y1, x2, y2):
    return f'''\t\t\t(rectangle
\t\t\t\t(start {x1} {y1})
\t\t\t\t(end {x2} {y2})
\t\t\t\t(stroke
\t\t\t\t\t(width 0.254)
\t\t\t\t\t(type default)
\t\t\t\t)
\t\t\t\t(fill
\t\t\t\t\t(type background)
\t\t\t\t)
\t\t\t)
'''

def symbol(name, ref, fp, ds, desc, body, pins, refpos, valpos, pin_names_offset=1.016):
    s = f'''\t(symbol "{name}"
\t\t(pin_names
\t\t\t(offset {pin_names_offset})
\t\t)
\t\t(exclude_from_sim no)
\t\t(in_bom yes)
\t\t(on_board yes)
\t\t(in_pos_files yes)
\t\t(duplicate_pin_numbers_are_jumpers no)
'''
    s += prop("Reference", ref, *refpos) + prop("Value", name, *valpos)
    s += prop("Footprint", fp, 0, 0, True) + prop("Datasheet", ds, 0, 0, True) + prop("Description", desc, 0, 0, True)
    s += f'\t\t(symbol "{name}_0_1"\n' + rect(*body) + '\t\t)\n'
    s += f'\t\t(symbol "{name}_1_1"\n' + "".join(pin(*p) for p in pins) + '\t\t)\n'
    s += '\t\t(embedded_fonts no)\n\t)\n'
    return s

syms = []

# --- PE44820 (QFN-32 5x5, datasheet DOC-43214-8.01 Table 8) ---
# RF2 and the parallel/address pins on the left, RF1 and the serial interface on the right,
# so the shared serial bus can run down the right of a column of shifters clear of the RF.
L, R, T, B = -15.24, 15.24, 15.24, -20.32
p = [
    ("18", "RF2", "passive", L - 2.54, 10.16, 0),
    ("3", "S/~{P}", "input", L - 2.54, 5.08, 0),
    ("1", "OPT", "input", L - 2.54, 2.54, 0),
    ("32", "D0/A0", "input", L - 2.54, 0, 0),
    ("31", "D1/A1", "input", L - 2.54, -2.54, 0),
    ("30", "D2/A2", "input", L - 2.54, -5.08, 0),
    ("29", "D3/A3", "input", L - 2.54, -7.62, 0),
    ("28", "D4/LEO", "bidirectional", L - 2.54, -10.16, 0),
    ("27", "D5/CLKO", "bidirectional", L - 2.54, -12.7, 0),
    ("26", "D6/SDO1", "bidirectional", L - 2.54, -15.24, 0),
    ("25", "D7/SDO2", "bidirectional", L - 2.54, -17.78, 0),
    ("7", "RF1", "passive", R + 2.54, 10.16, 180),
    ("24", "SI", "input", R + 2.54, -5.08, 180),
    ("23", "CLK", "input", R + 2.54, -7.62, 180),
    ("22", "LE", "input", R + 2.54, -10.16, 180),
    ("2", "VDD", "power_in", 0, T + 2.54, 270),
    ("20", "VSS_EXT", "passive", 5.08, B - 2.54, 90),
    ("4", "GND", "power_in", 0, B - 2.54, 90),
]
for n in [5, 6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 19, 21, 33]:
    p.append((str(n), "GND", "passive", 0, B - 2.54, 90, True))
syms.append(symbol("PE44820", "U", "Package_DFN_QFN:QFN-32-1EP_5x5mm_P0.5mm_EP3.6x3.6mm",
                   "https://www.psemi.com/pdf/datasheets/pe44820ds.pdf",
                   "8-bit digital phase shifter, 1.7-2.2 GHz (1.1-3.0 GHz narrowband), QFN-32 5x5",
                   (L, T, R, B), p, (L, T + 3.81), (7.62, T + 3.81)))

# --- Johanson 2450LP14B100 low-pass filter (0603, 6 terminals) ---
L, R, T, B = -5.08, 5.08, 2.54, -5.08
p = [("2", "IN", "passive", L - 2.54, 0, 0), ("5", "OUT", "passive", R + 2.54, 0, 180),
     ("1", "GND", "passive", 0, B - 2.54, 90)]
for n in [3, 4, 6]:
    p.append((str(n), "GND", "passive", 0, B - 2.54, 90, True))
syms.append(symbol("2450LP14B100", "FL", "phased_array:Johanson_2450LP14B100", "https://www.johansontechnology.com/datasheets/2450LP14B100/2450LP14B100.pdf",
                   "2.45 GHz harmonic low-pass filter, 0603, 0.5 dB max, 35 dB at 2f0, 25 dB at 3f0",
                   (L, T, R, B), p, (L, T + 1.27), (L, B - 1.27 - 5.08)))

# --- Printed quarter-wave microstrip arm (net tie drawn in copper) ---
L, R, T, B = -5.08, 5.08, 1.27, -1.27
p = [("1", "~", "passive", L - 2.54, 0, 0), ("2", "~", "passive", R + 2.54, 0, 180)]
syms.append(symbol("MLIN_QW", "TL", "phased_array:NetTie_RF_0.17mm", "~",
                   "Printed quarter-wave line: the footprint is a net tie marking where the line starts; the line is drawn as copper",
                   (L, T, R, B), p, (L, T + 1.27), (L, B - 1.27), pin_names_offset=0))

# --- AD8318 log detector (LFCSP-16 4x4, datasheet Table 3) ---
L, R, T, B = -12.7, 12.7, 12.7, -12.7
p = [("14", "INHI", "input", L - 2.54, 5.08, 0), ("15", "INLO", "input", L - 2.54, 0, 0),
     ("6", "VOUT", "output", R + 2.54, 7.62, 180), ("7", "VSET", "input", R + 2.54, 5.08, 180),
     ("13", "TEMP", "output", R + 2.54, 0, 180), ("5", "CLPF", "passive", R + 2.54, -5.08, 180),
     ("10", "TADJ", "passive", R + 2.54, -7.62, 180),
     ("3", "VPSI", "power_in", -5.08, T + 2.54, 270), ("4", "VPSI", "passive", -5.08, T + 2.54, 270, True),
     ("16", "ENBL", "input", 0, T + 2.54, 270), ("9", "VPSO", "power_in", 5.08, T + 2.54, 270),
     ("1", "CMIP", "power_in", -2.54, B - 2.54, 90), ("8", "CMOP", "power_in", 2.54, B - 2.54, 90)]
for n in [2, 11, 12, 17]:
    p.append((str(n), "CMIP", "passive", -2.54, B - 2.54, 90, True))
syms.append(symbol("AD8318", "U", "Package_CSP:LFCSP-16-1EP_4x4mm_P0.65mm_EP2.1x2.1mm",
                   "https://www.analog.com/media/en/technical-documentation/data-sheets/AD8318.pdf",
                   "1 MHz to 8 GHz, 70 dB logarithmic detector, LFCSP-16",
                   (L, T, R, B), p, (L, T + 3.81), (5.08, T + 3.81)))

# --- TRF37D73 gain block (WSON-8 2x2). NC pads 3, 4, 6, 8 are grounded as the datasheet advises ---
L, R, T, B = -7.62, 7.62, 5.08, -7.62
p = [("2", "RFIN", "input", L - 2.54, 2.54, 0), ("5", "PWDN", "input", L - 2.54, -2.54, 0),
     ("7", "RFOUT", "output", R + 2.54, 2.54, 180), ("1", "VCC", "power_in", 0, T + 2.54, 270),
     ("9", "GND", "power_in", 0, B - 2.54, 90)]
for n in [3, 4, 6, 8]:
    p.append((str(n), "GND", "passive", 0, B - 2.54, 90, True))
syms.append(symbol("TRF37D73", "U", "Package_SON:Texas_DSG0008A_WSON-8-1EP_2x2mm_P0.5mm_EP0.9x1.6mm",
                   "https://www.ti.com/lit/ds/symlink/trf37d73.pdf",
                   "1 MHz to 6 GHz gain block, 19.5 dB, 3.3 V, WSON-8",
                   (L, T, R, B), p, (L, T + 3.81), (5.08, T + 3.81)))

# --- Sunlord SLFB18 2.45 GHz band-pass filter (0603, 4 terminals: 4 IN, 2 OUT, 1 and 3 GND) ---
L, R, T, B = -5.08, 5.08, 2.54, -5.08
p = [("4", "IN", "passive", L - 2.54, 0, 0), ("2", "OUT", "passive", R + 2.54, 0, 180),
     ("1", "GND", "passive", 0, B - 2.54, 90), ("3", "GND", "passive", 0, B - 2.54, 90, True)]
syms.append(symbol("SLFB18_2G45", "FL", "phased_array:Sunlord_SLFB18",
                   "https://jlcpcb.com/api/file/downloadByFileSystemAccessId/8755186293619724288",
                   "2.45 GHz LTCC band-pass filter, 0603, 1.8 dB max",
                   (L, T, R, B), p, (L, T + 1.27), (L, B - 1.27 - 5.08)))

# --- Via-fed patch: pin 1 feed, pin 2 the centre shorting via to ground (net-tied in the footprint) ---
L, R, T, B = -2.54, 5.08, 2.54, -2.54
p = [("1", "FEED", "passive", 0, B - 2.54, 90), ("2", "GND", "passive", 2.54, B - 2.54, 90)]
syms.append(symbol("PATCH", "AE", "phased_array:Patch_2G45_ViaFed", "~",
                   "Via-fed microstrip patch, 2.45 GHz, centre shorting via to ground",
                   (L, T, R, B), p, (R + 1.27, 1.27), (R + 1.27, -1.27), pin_names_offset=0.508))

open(out, "w").write('(kicad_symbol_lib\n\t(version 20251024)\n\t(generator "kicad_symbol_editor")\n\t(generator_version "10.0")\n'
                     + "".join(syms) + ')\n')
print("wrote", out, len(syms), "symbols")
