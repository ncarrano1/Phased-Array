"""Export Setup1's adaptive convergence for the present design values to results/convergence.txt
and print it (read-only).

    sim/hfss/vm.sh sim/hfss/convergence.py
"""
import os

import aedt_tools as t

app = t.connect("patch_script")
try:
    os.makedirs(t.RESULTS, exist_ok=True)
    path = os.path.join(t.RESULTS, "convergence.txt")
    variation = " ".join(f"{k}='{app[k]}'" for k in app.variable_manager.design_variable_names)
    app.odesign.ExportConvergence("Setup1", variation, path, True)
    print(open(path).read())
finally:
    t.release(app)
