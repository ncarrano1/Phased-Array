"""Rebuild the Smith chart report for a swept variable and export it as an image.

    sim/hfss/vm.sh sim/hfss/smith_report.py [variable] [image name]

Deletes the report "Smith vs <variable>" if there is one, makes it again with one trace per solved
value (default variable fo), and saves it as docs/hfss/<image name>.png (default
smith_vs_<variable>.png). Changes only the report, not the design. Refuses while a simulation runs.
"""
import os
import sys

import aedt_tools as t

variable = sys.argv[1] if len(sys.argv) > 1 else "fo"
image = sys.argv[2] if len(sys.argv) > 2 else f"smith_vs_{variable}"
name = f"Smith vs {variable}"
out_dir = os.path.normpath(os.path.join(t.HERE, "..", "..", "docs", "hfss"))

app = t.connect("patch_script")
try:
    if t.simulation_running(app):
        raise SystemExit("a simulation is running in AEDT: try again when it finishes")
    rep = app.post.oreportsetup
    if name in list(rep.GetAllReportNames()):
        rep.DeleteReports([name])
    rep.CreateReport(name, "Modal Solution Data", "Smith Chart", t.SWEEP, ["Domain:=", "Sweep"],
                     ["Freq:=", ["All"], variable + ":=", ["All"]], ["Polar Component:=", ["S(P1,P1)"]])
    print(f"report '{name}' rebuilt")
    os.makedirs(out_dir, exist_ok=True)
    app.post.export_report_to_jpg(out_dir, name, width=1600, height=1000, image_format="png")
    exported = [f for f in os.listdir(out_dir) if f.startswith(name) and f.endswith(".png")]
    if exported:
        src = os.path.join(out_dir, exported[0])
        dst = os.path.join(out_dir, image + ".png")
        if os.path.exists(dst):
            os.remove(dst)
        os.replace(src, dst)
        print("image:", dst)
    else:
        print("export did not produce a file in", out_dir)
finally:
    t.release(app)
