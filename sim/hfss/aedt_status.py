"""Read-only look at the open AEDT session: project, design, variables, whether anything is solving,
and, if the fo sweep has results, the S11 summary for each fo. Changes nothing.

    sim/hfss/vm.sh sim/hfss/aedt_status.py [design]
"""
import sys

import aedt_tools as t

design = sys.argv[1] if len(sys.argv) > 1 else None
app = t.connect(design)
try:
    print(f"project {app.project_name}, design {app.design_name}, solution type {app.solution_type}")
    print("variables:", ", ".join(f"{k}={app[k]}" for k in app.variable_manager.design_variable_names))
    print("setups:", app.setup_names)
    if t.simulation_running(app):
        print("a simulation is running: not reading results now")
    else:
        try:
            m = t.metrics(*t.s11(app))
            print("nominal design:", t.describe(m))
        except Exception as e:
            print("nominal design: no results yet", f"({e})")
        curves = t.s11_by_variation(app, "fo")
        if len(curves) > 1:
            print("fo sweep:")
            for fo, (f, s) in curves.items():
                print(f"  fo {fo:4.1f} mm: {t.describe(t.metrics(f, s))}")
finally:
    t.release(app)
