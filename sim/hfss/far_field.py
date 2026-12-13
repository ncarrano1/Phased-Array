"""Far-field results of the solved patch at Setup1's solution frequency: peak gain, directivity, realized gain and
radiation efficiency, plus the H-plane (phi = 0, the array's scan plane) and E-plane (phi = 90) cuts.

    sim/hfss/vm.sh sim/hfss/far_field.py

Writes results/far_field.txt, results/patch_hplane.csv and results/patch_eplane.csv (theta, gain dB:
the H-plane file is what pc/config.json's element_pattern_path takes), and exports the gain cuts and
the final S11 and Smith chart to docs/hfss/. Needs no new solve: far fields come from the saved
fields of the last adaptive pass. Adds a full-sphere setup "Sphere3D" for the directivity.
"""
import os

import numpy as np

import aedt_tools as t

ADAPTIVE = "Setup1 : LastAdaptive"
app = t.connect("patch_script")
lines = []
try:
    t.require_idle(app)
    FREQ = str(app.get_setup("Setup1").props["Frequency"]).replace(" ", "")   # far fields exist only here
    lines.append(f"at {FREQ}, L {app['L']}, fo {app['fo']}")
    spheres = [s.name for s in app.field_setups]
    if "Cuts" not in spheres:
        app.insert_infinite_sphere(phi_start=0, phi_stop=90, phi_step=90, theta_start=-180, theta_stop=180,
                                   theta_step=1, name="Cuts")
    if "Sphere3D" not in spheres:
        app.insert_infinite_sphere(phi_start=0, phi_stop=360, phi_step=5, theta_start=0, theta_stop=180,
                                   theta_step=5, name="Sphere3D")

    def cut(context, phi, quantity):
        sol = app.post.get_solution_data(expressions=quantity, setup_sweep_name=ADAPTIVE, report_category="Far Fields",
                                         context=context, primary_sweep_variable="Theta",
                                         variations={"Theta": ["All"], "Phi": [phi], "Freq": [FREQ]})
        th, v = sol.get_expression_data(quantity, formula="real")
        return np.asarray(th, float), np.asarray(v, float)

    # peak values at broadside, from the full sphere (directivity needs the radiated power over it)
    th, g = cut("Sphere3D", "0deg", "GainTotal")
    _, d = cut("Sphere3D", "0deg", "DirTotal")
    _, rg = cut("Sphere3D", "0deg", "RealizedGainTotal")
    i = int(np.argmax(g))
    gain, direc, rgain = g[i], d[i], rg[i]
    lines += [f"peak gain          {10 * np.log10(gain):6.2f} dBi (theta {th[i]:.0f} deg)",
              f"peak directivity   {10 * np.log10(direc):6.2f} dBi",
              f"realized gain      {10 * np.log10(rgain):6.2f} dBi (includes the port mismatch)",
              f"radiation efficiency {100 * gain / direc:5.1f} %"]

    # pattern cuts in dB, theta -180..180
    os.makedirs(t.RESULTS, exist_ok=True)
    for phi, fname, label in (("0deg", "patch_hplane.csv", "H-plane"), ("90deg", "patch_eplane.csv", "E-plane")):
        th, g = cut("Cuts", phi, "GainTotal")
        gdb = 10 * np.log10(np.clip(g, 1e-6, None))
        with open(os.path.join(t.RESULTS, fname), "w") as f:
            f.write(f"# HFSS patch_script {label} (phi = {phi}) gain at {FREQ}, L = {app['L']}, fo = {app['fo']}\n")
            f.write("theta_deg,gain_dbi\n")
            for a_, b_ in zip(th, gdb):
                f.write(f"{a_:.1f},{b_:.3f}\n")
        half = th[gdb >= gdb.max() - 3]
        lines.append(f"{label} 3 dB beamwidth about {half.max() - half.min():.0f} deg; gain at +/-45 deg "
                     f"{np.interp(45, th, gdb) - gdb.max():.1f} / {np.interp(-45, th, gdb) - gdb.max():.1f} dB")

    # native report images for the write-up
    t.rebuild_report(app, "Gain cuts", "Far Fields", "Rectangular Plot", ADAPTIVE, ["Context:=", "Cuts"],
                     ["Theta:=", ["All"], "Phi:=", ["0deg", "90deg"], "Freq:=", [FREQ]],
                     ["X Component:=", "Theta", "Y Component:=", ["dB(GainTotal)"]])
    t.rebuild_report(app, "S11 final", "Modal Solution Data", "Rectangular Plot", t.SWEEP, ["Domain:=", "Sweep"],
                     ["Freq:=", ["All"]], ["X Component:=", "Freq", "Y Component:=", ["dB(S(P1,P1))"]])
    t.rebuild_report(app, "Smith final", "Modal Solution Data", "Smith Chart", t.SWEEP, ["Domain:=", "Sweep"],
                     ["Freq:=", ["All"]], ["Polar Component:=", ["S(P1,P1)"]])
    for rep, fname in (("Gain cuts", "final_gain_cuts"), ("S11 final", "final_s11"), ("Smith final", "final_smith")):
        lines.append("image: " + t.export_png(app, rep, fname))
finally:
    t.release(app)

text = "\n".join(lines)
print(text)
with open(os.path.join(t.RESULTS, "far_field.txt"), "w") as f:
    f.write(text + "\n")
