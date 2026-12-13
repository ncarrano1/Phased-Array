"""Make Setup1 leaner so a lossy-conductor solve fits under the student mesh limit:
3 minimum passes, 1 converged pass, 15 % refinement per pass, delta S 0.02, at most 12 passes.

    sim/hfss/vm.sh sim/hfss/setup_lean.py
"""
import aedt_tools as t

app = t.connect("patch_script")
try:
    t.require_idle(app)
    s = app.get_setup("Setup1")
    for k, v in (("MinimumPasses", 3), ("MinimumConvergedPasses", 1), ("PercentRefinement", 15),
                 ("MaxDeltaS", 0.02), ("MaximumPasses", 12)):
        s.props[k] = v
    s.update()
    print({k: s.props[k] for k in ("MinimumPasses", "MinimumConvergedPasses", "PercentRefinement",
                                   "MaxDeltaS", "MaximumPasses")})
finally:
    t.release(app)
