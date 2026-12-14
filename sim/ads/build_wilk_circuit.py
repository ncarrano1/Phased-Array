"""Build the one-stage Wilkinson circuit model (guide Part 3) as a new schematic, wired by script.

Run it inside ADS, in the Python console (Tools > Python Console, or Ctrl+Shift+P):

    %run "\\\\Mac\\Home\\projects\\Phased-Array\\sim\\ads\\build_wilk_circuit.py"

It creates cell `wilk_circuit_py` in the open workspace's library (overwriting an earlier run),
wires every pin with ADS's DesignBuilder, then checks each connection against the intended
netlist and prints OK or FAIL for each one. Open the cell from the main window and press F7.

Values match docs/ads_wilkinson_guide.md: W50 0.36 mm, W70 0.17 mm, Larm 18 mm, JLC04161H-7628
prepreg (0.2104 mm, Er 4.4, TanD 0.02, 35 um copper), sweep 2.2-2.6 GHz in 1 MHz steps.
"""
from keysight.ads import de
from keysight.ads.de.experimental import DesignBuilder

CELL = "wilk_circuit_py"

TL = "ads_tlines"
SIM = "ads_simulation"
RF = "ads_rflib"

# name: (library, cell, origin, angle, parameters)
PARTS = {
    "MSub1": (TL, "MSUB", (-9, 6), 0, {
        "H": "0.2104 mm", "Er": "4.4", "Mur": "1", "Cond": "5.8E7", "Hu": "1e33 mm",
        "T": "0.035 mm", "TanD": "0.02", "Rough": "0 mm"}),
    "SP1": (SIM, "S_Param", (-4, 6), 0, {"Start": "2.2 GHz", "Stop": "2.6 GHz", "Step": "1.0 MHz"}),
    "Term1": (SIM, "Term", (-8, 0), -90, {"Num": "1", "Z": "50 Ohm"}),
    "G1": (RF, "GROUND", (-8, -2), -90, {}),
    "TL1": (TL, "MLIN", (-6, 0), 0, {"Subst": '"MSub1"', "W": "W50 mm", "L": "5 mm"}),
    "Tee1": (TL, "MTEE_ADS", (-2, 0), -90, {"Subst": '"MSub1"', "W1": "W70 mm", "W2": "W70 mm", "W3": "W50 mm"}),
    "TL2": (TL, "MLIN", (0, 2), 0, {"Subst": '"MSub1"', "W": "W70 mm", "L": "Larm mm"}),
    "TL3": (TL, "MLIN", (0, -2), 0, {"Subst": '"MSub1"', "W": "W70 mm", "L": "Larm mm"}),
    "R1": (RF, "R", (3, 1), -90, {"R": "100 Ohm"}),
    "TL4": (TL, "MLIN", (5, 2), 0, {"Subst": '"MSub1"', "W": "W50 mm", "L": "6 mm"}),
    "TL5": (TL, "MLIN", (5, -2), 0, {"Subst": '"MSub1"', "W": "W50 mm", "L": "6 mm"}),
    "Term2": (SIM, "Term", (9, 2), -90, {"Num": "2", "Z": "50 Ohm"}),
    "G2": (RF, "GROUND", (9, 0), -90, {}),
    "Term3": (SIM, "Term", (9, -2), -90, {"Num": "3", "Z": "50 Ohm"}),
    "G3": (RF, "GROUND", (9, -4), -90, {}),
}

# Pin pairs to wire. Pin numbers: MLIN/R/Term 1 and 2 (Term 2 is the minus side);
# MTEE_ADS 1 and 2 are the through pins (widths W1, W2), 3 is the branch (W3).
WIRES = [
    ("Term1.1", "TL1.1"), ("Term1.2", "G1.1"),
    ("TL1.2", "Tee1.3"),
    ("Tee1.1", "TL2.1"), ("Tee1.2", "TL3.1"),
    ("TL2.2", "R1.1"), ("TL3.2", "R1.2"),
    ("TL2.2", "TL4.1"), ("TL3.2", "TL5.1"),
    ("TL4.2", "Term2.1"), ("Term2.2", "G2.1"),
    ("TL5.2", "Term3.1"), ("Term3.2", "G3.1"),
]

VARS = {"W50": "0.36", "W70": "0.17", "Larm": "18"}


def main():
    ws = de.active_workspace()
    libs = list(ws.writable_libraries)
    if not libs:
        raise RuntimeError("No writable library in the open workspace.")
    lib = libs[0].name
    print(f"Library: {lib}   cell: {CELL}")

    b = DesignBuilder.build_schematic(f"{lib}:{CELL}:schematic", overwrite=True)
    b.allow_wires = True

    for name, (l, c, xy, ang, params) in PARTS.items():
        inst = b.place_instance((l, c, "symbol"), xy, name=name, angle=ang)
        for k, v in params.items():
            try:
                inst.parameters[k].value = v
            except Exception as e:  # report and carry on, so one bad name doesn't hide the rest
                print(f"  could not set {name}.{k} = {v}: {e}")

    var = b.place_instance(("ads_datacmps", "VAR", "symbol"), (-13, 6), name="VAR1", angle=90)
    for k, v in VARS.items():
        var.vars[k] = v
    try:  # a new VAR comes with a placeholder X = 1.0
        del var.vars["X"]
    except Exception:
        pass

    for a, z in WIRES:
        b.make_connection(a, z)

    b.save_design()

    # Check: every wired pair must share one net, and the five signal nodes must be distinct.
    def net_of(pin):
        n = b.find_inst_pin(pin).net
        return None if n is None else n.name

    bad = 0
    for a, z in WIRES:
        na, nz = net_of(a), net_of(z)
        ok = na is not None and na == nz
        bad += not ok
        print(f"  {'OK  ' if ok else 'FAIL'} {a:8s} -- {z:8s}  ({na} / {nz})")
    nodes = {p: net_of(p) for p in ("TL1.1", "Tee1.3", "TL2.1", "TL3.1", "TL2.2", "TL3.2", "Term2.1", "Term3.1")}
    distinct = len(set(nodes.values())) == len(nodes)
    print("  signal nodes distinct:", "OK" if distinct else f"FAIL {nodes}")
    bad += not distinct

    print("\nNetlist:\n" + b.design.generate_netlist())
    print(f"\n{'All connections OK' if bad == 0 else str(bad) + ' problem(s) above'}. "
          f"Open {lib} > {CELL} > schematic and press F7 to simulate.")


main()
