"""Set the patch's design values and Setup1's solution frequency, then solve.

    sim/hfss/vm.sh sim/hfss/set_design.py --L 28.22 [--fo 7.5] [--freq 2.41] [--no-solve]

The solution frequency is where HFSS refines the mesh and computes far fields, so it should be the
frequency the patch is used at. Refuses while a simulation is running.
"""
import argparse

import aedt_tools as t

p = argparse.ArgumentParser()
p.add_argument("--L", type=float)
p.add_argument("--fo", type=float)
p.add_argument("--freq", type=float, help="Setup1 solution frequency, GHz")
p.add_argument("--no-solve", action="store_true")
a = p.parse_args()

app = t.connect("patch_script")
try:
    t.require_idle(app)
    if a.L is not None:
        app["L"] = f"{a.L}mm"
    if a.fo is not None:
        app["fo"] = f"{a.fo}mm"
    if a.freq is not None:
        s = app.get_setup("Setup1")
        s.props["Frequency"] = f"{a.freq}GHz"
        s.update()
    print(f"L {app['L']}, fo {app['fo']}, Setup1 at {app.get_setup('Setup1').props['Frequency']}", flush=True)
    if not a.no_solve:
        if not app.analyze_setup("Setup1", blocking=True):
            raise SystemExit("Setup1 did not solve: run aedt_messages.py")
        print(t.describe(t.metrics(*t.s11(app), target_ghz=a.freq or 2.45)), flush=True)
    app.save_project()
finally:
    t.release(app)
