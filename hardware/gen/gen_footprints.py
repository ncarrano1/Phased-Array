"""Generate hardware/lib/phased_array.pretty (KiCad 10 footprints).

Run:  python3 hardware/gen/gen_footprints.py

Patch dimensions and the feed offset come from the HFSS design (sim/hfss, README "Patch simulation"):
tuned with copper conductors on the merged-substrate model, centred at 2.410 GHz so every FR-4
tolerance corner stays within reach of the 2.400-2.4835 GHz band.
"""
import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib", "phased_array.pretty")

PATCH_W = 36.7          # mm, non-resonant side (x)
PATCH_L = 28.22         # mm, resonant side (y): HFSS match at 2.410 GHz, centred for FR-4 spread
FEED_OFFSET = 7.5       # mm from patch centre toward +y: 50 ohm match in HFSS
L2_MARGIN = 5.0         # mm of In1.Cu cleared around the patch


def n(v):
    return f"{round(v, 4):g}"


def text(kind, val, x, y, layer, hide=False):
    h = " hide" if hide else ""
    return (f'\t(property "{kind}" "{val}"\n\t\t(at {n(x)} {n(y)} 0)\n\t\t(layer "{layer}"){h}\n'
            f'\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 1 1)\n\t\t\t\t(thickness 0.15)\n\t\t\t)\n\t\t)\n\t)\n')


def line(x1, y1, x2, y2, layer, w=0.12):
    return (f'\t(fp_line\n\t\t(start {n(x1)} {n(y1)})\n\t\t(end {n(x2)} {n(y2)})\n'
            f'\t\t(stroke\n\t\t\t(width {w})\n\t\t\t(type solid)\n\t\t)\n\t\t(layer "{layer}")\n\t)\n')


def rect(x1, y1, x2, y2, layer, w=0.12):
    return (line(x1, y1, x2, y1, layer, w) + line(x2, y1, x2, y2, layer, w) +
            line(x2, y2, x1, y2, layer, w) + line(x1, y2, x1, y1, layer, w))


def smd(num, x, y, w, h, shape="roundrect", layers='"F.Cu" "F.Mask" "F.Paste"', extra=""):
    rr = "\n\t\t(roundrect_rratio 0.25)" if shape == "roundrect" else ""
    return (f'\t(pad "{num}" smd {shape}\n\t\t(at {n(x)} {n(y)})\n\t\t(size {n(w)} {n(h)})\n'
            f'\t\t(layers {layers}){rr}{extra}\n\t)\n')


def tht(num, x, y, size, drill, shape="circle", extra=""):
    return (f'\t(pad "{num}" thru_hole {shape}\n\t\t(at {n(x)} {n(y)})\n\t\t(size {n(size)} {n(size)})\n'
            f'\t\t(drill {n(drill)})\n\t\t(layers "*.Cu" "*.Mask"){extra}\n\t)\n')


# 3D models: our own (gen_models.py) where KiCad's library has none, or a library model of the same body
MODELS = {
    "Johanson_2450LP14B100": "${KIPRJMOD}/../lib/phased_array.3dshapes/Johanson_2450LP14B100.step",
    "Sunlord_SLFB18": "${KIPRJMOD}/../lib/phased_array.3dshapes/Sunlord_SLFB18.step",
    # same 4-leg vertical jack on the same 5.08 mm square
    "SMA_BAT_BWSMA-KE-Z001_Vertical": "${KICAD10_3DMODEL_DIR}/Connector_Coaxial.3dshapes/SMA_Amphenol_132134-11_Vertical.step",
}


def footprint(name, descr, body, attr="smd", extra=""):
    model = ""
    if name in MODELS:
        model = (f'\t(model "{MODELS[name]}"\n\t\t(offset\n\t\t\t(xyz 0 0 0)\n\t\t)\n'
                 f'\t\t(scale\n\t\t\t(xyz 1 1 1)\n\t\t)\n\t\t(rotate\n\t\t\t(xyz 0 0 0)\n\t\t)\n\t)\n')
    return (f'(footprint "{name}"\n\t(version 20250114)\n\t(generator "phased_array_gen")\n'
            f'\t(layer "F.Cu")\n\t(descr "{descr}")\n{body}\t(attr {attr})\n{extra}'
            f'\t(embedded_fonts no)\n{model})\n')


fps = {}

# Johanson 2450LP14B100: 0603 LTCC low-pass filter, 6 terminals. Signal crosses the narrow width:
# pin 2 (top middle) and pin 5 (bottom middle). Lands from the datasheet's Mounting Considerations
# drawing: 0.25 mm wide (along the part), 0.55 mm long (across it), 0.5 mm pitch, 0.25 mm between the
# two rows. The part's own terminals reach only 0.15 mm in from each long edge (dimension c), so
# they sit 0.25 to 0.40 mm from the centre line; the lands run from 0.125 to 0.675 mm.
b = text("Reference", "REF**", 0, -1.5, "F.SilkS") + text("Value", "2450LP14B100", 0, 1.6, "F.Fab")
for i, (num, x) in enumerate((("3", -0.5), ("2", 0), ("1", 0.5))):
    b += smd(num, x, -0.4, 0.25, 0.55, "rect")
for num, x in (("4", -0.5), ("5", 0), ("6", 0.5)):
    b += smd(num, x, 0.4, 0.25, 0.55, "rect")
b += rect(-0.8, -0.4, 0.8, 0.4, "F.Fab", 0.1) + rect(-1.0, -0.9, 1.0, 0.9, "F.CrtYd", 0.05)
b += line(-1.0, -0.85, -0.85, -0.85, "F.SilkS")
fps["Johanson_2450LP14B100"] = footprint("Johanson_2450LP14B100",
                                         "Johanson 2450LP14B100 0603 low-pass filter, land pattern per datasheet", b)

# BAT Wireless BWSMA-KE-Z001: vertical through-hole SMA jack, 5 holes 1.4 mm on a 5.08 mm square
b = text("Reference", "REF**", 0, -4.6, "F.SilkS") + text("Value", "BWSMA-KE-Z001", 0, 4.6, "F.Fab")
b += tht("1", 0, 0, 2.0, 1.4)
for x, y in ((-2.54, -2.54), (2.54, -2.54), (-2.54, 2.54), (2.54, 2.54)):
    b += tht("2", x, y, 2.2, 1.4)
b += rect(-3.25, -3.25, 3.25, 3.25, "F.Fab", 0.1) + rect(-3.6, -3.6, 3.6, 3.6, "F.CrtYd", 0.05)
# outline as four side bars that stop short of the corner ground pins (no silk on exposed copper)
for k in (-3.4, 3.4):
    b += line(k, -1.45, k, 1.45, "F.SilkS") + line(-1.45, k, 1.45, k, "F.SilkS")
fps["SMA_BAT_BWSMA-KE-Z001_Vertical"] = footprint("SMA_BAT_BWSMA-KE-Z001_Vertical",
                                                  "BAT Wireless BWSMA-KE-Z001 vertical SMA jack, holes per datasheet",
                                                  b, attr="through_hole")

# Net tie marking the boundary between two printed-line nets (a 70.7 ohm arm and its junction)
b = text("Reference", "REF**", 0, -0.6, "F.Fab", hide=True) + text("Value", "NetTie_RF", 0, 0.6, "F.Fab", hide=True)
b += smd("1", -0.25, 0, 0.17, 0.17, "rect", '"F.Cu"')
b += smd("2", 0.25, 0, 0.17, 0.17, "rect", '"F.Cu"')
b += line(-0.25, 0, 0.25, 0, "F.Cu", 0.17)                   # the copper bridge between the two nets
fps["NetTie_RF_0.17mm"] = footprint("NetTie_RF_0.17mm", "Net tie for a 0.17 mm printed line", b, attr="smd",
                                    extra='\t(net_tie_pad_groups "1,2")\n').replace("(attr smd)",
                                                                                     "(attr smd exclude_from_pos_files exclude_from_bom)")

# Via-fed patch on F.Cu. Pad 1: feed via plus the patch copper. Pad 2: shorting via at the centre
# (the voltage null of the TM10 mode), giving the phase shifter's RF1 port a DC path to ground.
hw, hl = PATCH_W / 2, PATCH_L / 2
b = text("Reference", "REF**", 0, -hl - 2, "F.SilkS") + text("Value", "PATCH_2G45", 0, hl + 2, "F.Fab")
poly = (f'\t\t(primitives\n\t\t\t(gr_poly\n\t\t\t\t(pts\n\t\t\t\t\t(xy {n(-hw)} {n(-hl - FEED_OFFSET)}) '
        f'(xy {n(hw)} {n(-hl - FEED_OFFSET)}) (xy {n(hw)} {n(hl - FEED_OFFSET)}) (xy {n(-hw)} {n(hl - FEED_OFFSET)})\n'
        f'\t\t\t\t)\n\t\t\t\t(width 0)\n\t\t\t\t(fill yes)\n\t\t\t)\n\t\t)\n')
# Pad 1 sits at the footprint origin (the feed); the patch outline is offset so its centre is at -FEED_OFFSET in y.
b += (f'\t(pad "1" smd custom\n\t\t(at 0 0)\n\t\t(size 0.8 0.8)\n\t\t(layers "F.Cu")\n'
      f'\t\t(options\n\t\t\t(clearance outline)\n\t\t\t(anchor circle)\n\t\t)\n{poly}\t)\n')
b += tht("1", 0, 0, 0.9, 0.4, extra="\n\t\t(remove_unused_layers yes)")
b += tht("2", 0, -FEED_OFFSET, 0.9, 0.4)
b += rect(-hw, -hl - FEED_OFFSET, hw, hl - FEED_OFFSET, "F.Fab", 0.1)
m = L2_MARGIN
b += rect(-hw - m - 0.5, -hl - FEED_OFFSET - m - 0.5, hw + m + 0.5, hl - FEED_OFFSET + m + 0.5, "F.CrtYd", 0.05)
keep = (f'\t(zone\n\t\t(net 0)\n\t\t(net_name "")\n\t\t(layer "In1.Cu")\n\t\t(uuid "00000000-0000-0000-0000-00000000aa01")\n'
        f'\t\t(hatch edge 0.5)\n\t\t(connect_pads\n\t\t\t(clearance 0)\n\t\t)\n\t\t(min_thickness 0.25)\n'
        f'\t\t(filled_areas_thickness no)\n\t\t(keepout\n\t\t\t(tracks not_allowed)\n\t\t\t(vias allowed)\n'
        f'\t\t\t(pads allowed)\n\t\t\t(copperpour not_allowed)\n\t\t\t(footprints allowed)\n\t\t)\n'
        f'\t\t(placement\n\t\t\t(enabled no)\n\t\t\t(sheetname "")\n\t\t)\n\t\t(fill\n\t\t\t(thermal_gap 0.5)\n'
        f'\t\t\t(thermal_bridge_width 0.5)\n\t\t)\n\t\t(polygon\n\t\t\t(pts\n'
        f'\t\t\t\t(xy {n(-hw - m)} {n(-hl - FEED_OFFSET - m)}) (xy {n(hw + m)} {n(-hl - FEED_OFFSET - m)}) '
        f'(xy {n(hw + m)} {n(hl - FEED_OFFSET + m)}) (xy {n(-hw - m)} {n(hl - FEED_OFFSET + m)})\n'
        f'\t\t\t)\n\t\t)\n\t)\n')
# B.Cu under the patch: no tracks, except the feed line, which comes in along +y through a slot only
# wide enough for it (0.36 mm line, 0.6 mm slot). B.Cu is behind the In2.Cu ground, so this is about
# keeping supply and logic away from the RF feed, not about the patch fields.
mb, sw = 1.0, 0.30
top, bot = -hl - FEED_OFFSET - mb, hl - FEED_OFFSET + mb
keep += (f'\t(zone\n\t\t(net 0)\n\t\t(net_name "")\n\t\t(layer "B.Cu")\n\t\t(uuid "00000000-0000-0000-0000-00000000aa02")\n'
         f'\t\t(hatch edge 0.5)\n\t\t(connect_pads\n\t\t\t(clearance 0)\n\t\t)\n\t\t(min_thickness 0.25)\n'
         f'\t\t(filled_areas_thickness no)\n\t\t(keepout\n\t\t\t(tracks not_allowed)\n\t\t\t(vias allowed)\n'
         f'\t\t\t(pads allowed)\n\t\t\t(copperpour allowed)\n\t\t\t(footprints allowed)\n\t\t)\n'
         f'\t\t(placement\n\t\t\t(enabled no)\n\t\t\t(sheetname "")\n\t\t)\n\t\t(fill\n\t\t\t(thermal_gap 0.5)\n'
         f'\t\t\t(thermal_bridge_width 0.5)\n\t\t)\n\t\t(polygon\n\t\t\t(pts\n'
         f'\t\t\t\t(xy {n(-hw - mb)} {n(top)}) (xy {n(hw + mb)} {n(top)}) (xy {n(hw + mb)} {n(bot)}) '
         f'(xy {n(sw)} {n(bot)}) (xy {n(sw)} {n(-0.5)}) (xy {n(-sw)} {n(-0.5)}) (xy {n(-sw)} {n(bot)}) '
         f'(xy {n(-hw - mb)} {n(bot)})\n'
         f'\t\t\t)\n\t\t)\n\t)\n')
fps["Patch_2G45_ViaFed"] = footprint(
    "Patch_2G45_ViaFed",
    f"Via-fed patch {PATCH_W} x {PATCH_L} mm on F.Cu, feed {FEED_OFFSET} mm off centre (HFSS-tuned); "
    "In1.Cu cleared; no B.Cu tracks under it but the feed",
    b, attr="smd", extra=keep + '\t(net_tie_pad_groups "1,2")\n').replace(
    "(attr smd)", "(attr smd exclude_from_pos_files exclude_from_bom)")

# Sunlord SLFB18 series 0603 LTCC band-pass filter: 4 IN and 2 OUT on the ends, 1 and 3 GND on the
# long sides. Land pattern per the Sunlord catalogue (end lands 0.70 x 0.30, side lands 0.70 x 0.60).
b = text("Reference", "REF**", 0, -1.6, "F.SilkS") + text("Value", "SLFB18", 0, 1.6, "F.Fab")
b += smd("4", -0.95, 0, 0.70, 0.30, "rect") + smd("2", 0.95, 0, 0.70, 0.30, "rect")
b += smd("1", 0, -0.5, 0.70, 0.60, "rect") + smd("3", 0, 0.5, 0.70, 0.60, "rect")
b += rect(-0.8, -0.4, 0.8, 0.4, "F.Fab", 0.1) + rect(-1.55, -1.05, 1.55, 1.05, "F.CrtYd", 0.05)
fps["Sunlord_SLFB18"] = footprint("Sunlord_SLFB18", "Sunlord SLFB18 0603 band-pass filter, land pattern per catalogue", b)

os.makedirs(OUT, exist_ok=True)
for name, txt in fps.items():
    with open(os.path.join(OUT, name + ".kicad_mod"), "w") as f:
        f.write(txt)
print("wrote", len(fps), "footprints to", os.path.normpath(OUT))
