"""Solve the patch at a trial length L for a few FR-4 corners, then put the design back.

    sim/hfss/vm.sh sim/hfss/check_corners.py --L 28.22 [--fo 7.5] [--corners 4.57:1,4.2:0.9,4.7:1.1]

For checking a design centre against the tolerance spread without a full 12-solve sweep. Results go
to results/corners_L<L>.csv. Restores L, fo, $er and ts afterwards (their solutions are kept).
"""
import argparse
import csv
import os

import aedt_tools as t

BAND = (2.400, 2.4835)
p = argparse.ArgumentParser()
p.add_argument("--L", type=float, required=True)
p.add_argument("--fo", type=float, default=None)
p.add_argument("--corners", default="4.57:1,4.2:0.9,4.7:1.1", help="er:ts pairs")
a = p.parse_args()
corners = [tuple(float(x) for x in c.split(":")) for c in a.corners.split(",")]

app = t.connect("patch_script")
saved = {k: app[k] for k in ("L", "fo", "$er", "ts")}
os.makedirs(t.RESULTS, exist_ok=True)
path = os.path.join(t.RESULTS, f"corners_L{a.L:g}.csv")
try:
    t.require_idle(app)
    app["L"] = f"{a.L}mm"
    if a.fo is not None:
        app["fo"] = f"{a.fo}mm"
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["L_mm", "fo_mm", "er", "ts", "f_min_ghz", "s_min_db", "bw_lo_ghz", "bw_hi_ghz", "overlaps_ism"])
        for er, ts in corners:
            app["$er"] = str(er)
            app["ts"] = str(ts)
            print(f"solving L {a.L} mm, er {er}, thickness x{ts}", flush=True)
            if not app.analyze_setup("Setup1", blocking=True):
                print("   did not solve", flush=True)
                continue
            m = t.metrics(*t.s11(app))
            ok = m["bw_lo"] is not None and m["bw_lo"] <= BAND[1] and m["bw_hi"] >= BAND[0]
            w.writerow([a.L, t.mm(app["fo"]), er, ts, m["f_min"], m["s_min_db"], m["bw_lo"], m["bw_hi"], ok])
            fh.flush()
            print(f"   {t.describe(m)}; overlaps ISM band: {ok}", flush=True)
finally:
    for k, v in saved.items():
        app[k] = v
    app.save_project()
    t.release(app)
print("design restored:", saved)
