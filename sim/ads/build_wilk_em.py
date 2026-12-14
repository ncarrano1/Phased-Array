"""Momentum model of one Wilkinson stage (guide Parts 5-7), built from the ADS Python console.

Run inside ADS: Tools > Python Console (Ctrl+Shift+P), then one of

    %run "\\\\Mac\\Home\\projects\\Phased-Array\\sim\\ads\\build_wilk_em.py"            layout, Lv 17.50
    %run "\\\\Mac\\Home\\projects\\Phased-Array\\sim\\ads\\build_wilk_em.py" 17.3       layout, Lv 17.3
    %run "\\\\Mac\\Home\\projects\\Phased-Array\\sim\\ads\\build_wilk_em.py" mask       substrate with solder mask too
    %run "\\\\Mac\\Home\\projects\\Phased-Array\\sim\\ads\\build_wilk_em.py" cosim      co-simulation schematic

Layout mode makes (or clears and redraws) cell `wilk_em`:
  - the copper exactly as KiCad has it on the board: every track segment with round ends, i.e.
    straight paths plus a circle of half the track width at each corner; the two 0402 resistor pads;
  - pins P1 (input), P2/P3 (outputs) on the line ends, and P4/P5 on the inner edges of the pads,
    for the 100 ohm resistor;
  - substrate `jlc_L4`: PEC ground (L3) / 0.2104 mm FR4_7628 (Er 4.4, TanD 0.02 at 2.41 GHz) /
    35 um thick copper on layer cond / open air. With `mask`, also `jlc_L4_mask`, which adds a
    50 um LPI mask layer (Er 3.8, TanD 0.025) on the dielectric: the 35 um copper sits in it with
    15 um of mask on top.
Rerunning with a new Lv deletes and redraws only the copper and moves the existing pins, so the
EM setup's port settings (P5 as the reference of P4) survive.

The EM setup (EM > Simulation Setup) and the P4/P5 port pairing (Port Editor) are not scriptable in
ADS 2027's Python API, so the guide does those by hand.

Cosim mode needs the EM model and symbol of wilk_em (EM setup > Model/Symbol). It builds cell
`wilk_cosim`: the wilk_em component, 50 ohm Terms on ports 1-3, a 100 ohm R across the resistor
port, and the same S-parameter sweep as the circuit model.
"""
import sys
from pathlib import Path

from keysight.ads import de
from keysight.ads import subst
from keysight.ads.de import db_uu
from keysight.ads.de.db import LayerId

LV_DEFAULT = 17.50  # circuit model: Larm 18.02 mm minus the 0.52 mm of junction stub and mitre
W50, W70 = 0.36, 0.17
PAD_W, PAD_H, PAD_X = 0.54, 0.64, 0.51  # 0402 pads, centred at (+-PAD_X, Lv)
CELL, COSIM = "wilk_em", "wilk_cosim"


def library():
    libs = list(de.active_workspace().writable_libraries)
    if not libs:
        raise RuntimeError("No writable library in the open workspace.")
    return libs[0]


def ensure_mm_tech(lib):
    """Standard ADS layers in mm. Fixes a library whose technology was never set."""
    try:
        units = lib.tech.actual_user_units if lib.has_tech else None
    except Exception:
        units = None
    print(f"Layout units: {units}")
    if units in ("mm", "millimeter"):
        return
    if units is None:
        for name in ("mm", "millimeter"):
            try:
                lib.create_layout_tech_std_ads(name, 10000)
                print(f"  created Standard ADS Layers technology in {name}")
                return
            except Exception as e:
                last = e
        raise RuntimeError(f"Could not create the layout technology: {last}")
    raise RuntimeError(
        f"This library's layout units are {units}, not mm. Use a new workspace with Standard ADS "
        "Layers, 0.0001 millimeter (guide Part 1), or change Options > Technology > Technology Setup > "
        "Layout Units to mm.")


def materials(lib, mask):
    path = Path(lib.path) / "materials.matdb"
    mats = subst.load_materials(str(path)) if path.exists() else subst.Materials()
    have = {m.name for m in mats.dielectrics}
    wanted = [("FR4_7628", "4.4", "0.02")] + ([("LPI_mask", "3.8", "0.025")] if mask else [])
    for name, er, tand in wanted:
        if name in have:
            del mats.dielectrics[name]
        d = subst.SubstrateDielectric(name)
        d.loss_type = subst.DielectricLossType.SVENSSON_DJORDJEVIC
        d.er_real, d.er_loss_tangent, d.mur_real = er, tand, "1"
        d.value_freq, d.low_freq, d.high_freq = "2.41 GHz", "1 kHz", "1 THz"
        mats.dielectrics.add(d)
    if "Copper" not in subst.get_conductor_names(lib, False) and "Copper" not in {m.name for m in mats.conductors}:
        c = subst.SubstrateConductor("Copper")
        c.parameter_type = subst.ConductorParamType.CONDUCTANCE
        c.real, c.mur_real = "5.8e7 Siemens/m", "1"
        mats.conductors.add(c)
    subst.save_materials(str(path), mats)
    print(f"Materials in {path.name}: {sorted(m.name for m in mats.dielectrics)}")
    if not set(n for n, _, _ in wanted) <= set(subst.get_dielectric_names(lib)):
        print("  ADS read this library's materials before they were written: close and reopen the "
              "workspace once, or the EM setup will report the material as missing.")


def substrate(lib, name, mask):
    if subst.substrate_exists(lib, name):
        subst.delete_substrate(lib, name)
    s = subst.create_substrate(lib, name)
    s.interfaces[0].convert_to_cover()  # PEC: the L3 ground plane
    fr4 = s.materials[0]
    fr4.material_name, fr4.thickness_expr, fr4.thickness_unit = "FR4_7628", "0.2104", subst.Unit.MILLIMETER
    cond = s.insert_layer(1, de.ProcessRole.CONDUCTOR)
    cond.layer_number = LayerId.from_name(lib, "cond", "drawing").layer
    cond.material_name = "Copper"
    cond.thickness_expr, cond.thickness_unit = "35", subst.Unit.MICRON
    cond.sheet, cond.expand, cond.is_above = False, True, True  # thick copper, grows up from the FR-4
    if mask:
        s.insert_material_and_interface_above(1)
        m = s.materials[1]
        m.material_name, m.thickness_expr, m.thickness_unit = "LPI_mask", "50", subst.Unit.MICRON
    s.save_substrate()
    print(f"Substrate {name}: " + " / ".join(
        f"{m.material_name or 'AIR'} {m.thickness_expr or ''}" for m in s.materials))


def layout(lib, lv):
    cond = LayerId.from_name(lib, "cond", "drawing")
    cv = f"{lib.name}:{CELL}:layout"
    # Open the existing layout for writing (keeps the cell's EM setup), or create it the first time.
    existed = de.design_exists(cv)
    d = db_uu.open_design(cv, "Write") if existed else db_uu.create_layout(cv)
    t = de.db.Transaction(d, f"Wilkinson stage, Lv {lv}")
    # Keep the pins (the EM setup's ports, including the P4/P5 pairing, are tied to them): delete
    # only the copper, then move each pin's dot to its new place below.
    old_pins = {}
    for sh in list(d.shapes):
        if sh.pin is not None:
            old_pins[sh.pin.term.name] = sh
        else:
            sh.delete_object()

    # (width, points) for each KiCad track; segments are drawn one by one with flush ends, and
    # every interior vertex gets a circle of half the width, as KiCad's round-ended tracks have.
    tracks = [
        (W50, [(0, -5), (0, 0)]),
        (W70, [(0, 0), (-0.35, 0), (-0.75, 0.4), (-0.75, lv)]),
        (W70, [(0, 0), (0.35, 0), (0.75, 0.4), (0.75, lv)]),
        (W50, [(-0.75, lv), (-6, lv)]),
        (W50, [(0.75, lv), (6, lv)]),
    ]
    ports = {(0, -5), (-6, lv), (6, lv)}
    for w, pts in tracks:
        for a, b in zip(pts, pts[1:]):
            d.add_path(cond, de.GenPolyline([a, b], w, de.BendStyle.SQUARE, de.CapStyle.SQUARE, 0.0))
        for p in pts:
            if p not in ports:
                d.add_circle(cond, p, w / 2)
    for sx in (-1, 1):
        x0, x1 = sorted((sx * (PAD_X - PAD_W / 2), sx * (PAD_X + PAD_W / 2)))
        d.add_rectangle(cond, (x0, lv - PAD_H / 2), (x1, lv + PAD_H / 2))

    # Pins: dot on the line or pad edge, angle pointing out of the copper.
    pins = [("P1", (0, -5), 270), ("P2", (-6, lv), 180), ("P3", (6, lv), 0),
            ("P4", (-(PAD_X - PAD_W / 2), lv), 0), ("P5", (PAD_X - PAD_W / 2, lv), 180)]
    for name, xy, ang in pins:
        dot = old_pins.get(name)
        if dot is not None:
            loc = dot.location
            dot.move((xy[0] - loc.x, xy[1] - loc.y))
        else:
            term = d.add_term(d.find_or_add_net(name), name)
            d.add_pin(term, d.add_dot(cond, xy), angle=float(ang))
    kept = sorted(n for n, _, _ in pins if n in old_pins)
    if kept:
        print(f"  kept and moved pins {kept}: port settings are unchanged")
    t.commit()
    d.save_design()
    print(f"Layout {CELL}: Lv = {lv} mm, arm centreline {lv + 0.52:.2f} mm, pins "
          + ", ".join(f"{n} {xy}" for n, xy, _ in pins))


def cosim(lib):
    from keysight.ads.de.experimental import DesignBuilder
    sym = (lib.name, CELL, "symbol")
    if not lib.cell(CELL).view_exists("symbol"):
        raise RuntimeError("wilk_em has no symbol yet: in its EM setup, Model/Symbol > Create EM Model And Symbol.")
    b = DesignBuilder.build_schematic(f"{lib.name}:{COSIM}:schematic", overwrite=True)
    b.allow_wires = True
    em = b.place_instance(sym, (0, 0), name="EM1")
    pins = em.inst_pins
    pins = list(pins.values()) if hasattr(pins, "values") else list(pins)
    terms = []
    for ip in pins:
        term = ip.master_pin.term if ip.master_pin is not None else None
        if term is not None:
            terms.append((term.name, getattr(term, "number", None)))
    print("wilk_em symbol terminals:", terms)

    def pin(n):  # match by name P<n> first, then by number
        for name, num in terms:
            if name in (f"P{n}", str(n)):
                return f"EM1.{name}"
        for name, num in terms:
            if num == n:
                return f"EM1.{num}"
        return None

    for n, xy in ((1, (-4, 0)), (2, (5, 2)), (3, (5, -2))):
        t = b.place_instance(("ads_simulation", "Term", "symbol"), xy, name=f"Term{n}", angle=-90)
        t.parameters["Num"].value, t.parameters["Z"].value = str(n), "50 Ohm"
        g = b.place_instance(("ads_rflib", "GROUND", "symbol"), (xy[0], xy[1] - 2), name=f"G{n}", angle=-90)
        b.make_connection(pin(n), f"Term{n}.1")
        b.make_connection(f"Term{n}.2", f"G{n}.1")
    used = {pin(1), pin(2), pin(3)}
    rest = [f"EM1.{name}" for name, _ in terms if f"EM1.{name}" not in used]
    print("resistor across:", rest)
    if len(rest) != 2:
        raise RuntimeError(f"Expected two terminals for the resistor port, found {rest}. Send me this output.")
    r = b.place_instance(("ads_rflib", "R", "symbol"), (0, 4), name="R1", angle=0)
    r.parameters["R"].value = "100 Ohm"
    b.make_connection(rest[0], "R1.1")
    b.make_connection(rest[1], "R1.2")
    sp = b.place_instance(("ads_simulation", "S_Param", "symbol"), (-4, 6), name="SP1")
    sp.parameters["Start"].value, sp.parameters["Stop"].value, sp.parameters["Step"].value = "2.2 GHz", "2.6 GHz", "1.0 MHz"
    b.save_design()
    print(b.design.generate_netlist())
    print(f"Open {COSIM} and press F7.")


def main(args):
    lib = library()
    print(f"Library: {lib.name}")
    if args and args[0] == "cosim":
        cosim(lib)
        return
    mask = "mask" in args
    nums = [a for a in args if a != "mask"]
    lv = float(nums[0]) if nums else LV_DEFAULT
    ensure_mm_tech(lib)
    materials(lib, mask)
    substrate(lib, "jlc_L4", False)
    if mask:
        substrate(lib, "jlc_L4_mask", True)
    layout(lib, lv)
    print("Done. Open wilk_em > layout. First time: EM > Simulation Setup (guide Part 6).")


main(sys.argv[1:])
