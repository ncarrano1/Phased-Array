"""Replace the perfect conductors on the ground and patch with copper (finite conductivity), so the
solve includes conductor loss. The vias and the coax wall stay perfect: their loss is negligible.

    sim/hfss/vm.sh sim/hfss/copper.py

Changes the boundaries only; run tune_patch.py afterwards to re-solve and retune.
"""
import aedt_tools as t

app = t.connect("patch_script")
try:
    t.require_idle(app)
    names = [b.name for b in app.boundaries]
    if "Cu_metal" in names:
        print("already copper")
    else:
        if "PerfE_metal" in names:
            app.oboundary.DeleteBoundaries(["PerfE_metal"])
        app.assign_finite_conductivity(["GND", "Patch"], material="copper", name="Cu_metal")
        app.save_project()
        print("GND and Patch are now copper (boundary Cu_metal)")
finally:
    t.release(app)
