"""FR-4 tolerance sweep: solve the tuned patch at each permittivity and thickness corner and report
where the match moves.

    sim/hfss/vm.sh sim/hfss/tolerance.py

Steps $er over 4.2, 4.4, 4.57 (nominal), 4.7 and ts over 0.9, 1.0, 1.1, solving Setup1 each time
(12 solves). Each result is appended to results/tolerance.csv as it finishes, so a stopped run keeps
what it has. Puts $er and ts back afterwards and exports docs/hfss/tolerance_s11.png.

The question it answers: for every corner, does the -10 dB band still overlap 2.400-2.4835 GHz?
The synthesizer can be retuned anywhere in that band, so a patch that comes out at 2.42 GHz is
fine; one whose band misses the ISM band is not.
"""
import csv
import os

import aedt_tools as t

ERS = [4.2, 4.4, 4.57, 4.7]
TSS = [0.9, 1.0, 1.1]
BAND = (2.400, 2.4835)

app = t.connect("patch_script")
path = os.path.join(t.RESULTS, "tolerance.csv")
os.makedirs(t.RESULTS, exist_ok=True)
er0, ts0 = app["$er"], app["ts"]
rows = []
try:
    t.require_idle(app)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["er", "ts", "f_min_ghz", "s_min_db", "bw_lo_ghz", "bw_hi_ghz", "overlaps_ism", "s_2450_db"])
        for er in ERS:
            for ts in TSS:
                app["$er"] = str(er)
                app["ts"] = str(ts)
                print(f"solving er {er}, thickness x{ts}", flush=True)
                if not app.analyze_setup("Setup1", blocking=True):
                    print("   did not solve (mesh limit?)", flush=True)
                    continue
                m = t.metrics(*t.s11(app))
                ok = m["bw_lo"] is not None and m["bw_lo"] <= BAND[1] and m["bw_hi"] >= BAND[0]
                rows.append((er, ts, m, ok))
                w.writerow([er, ts, m["f_min"], m["s_min_db"], m["bw_lo"], m["bw_hi"], ok, m["s_target_db"]])
                fh.flush()
                print(f"   {t.describe(m)}; overlaps ISM band: {ok}", flush=True)
finally:
    app["$er"] = er0
    app["ts"] = ts0
    try:
        t.rebuild_report(app, "S11 tolerance", "Modal Solution Data", "Rectangular Plot", t.SWEEP,
                         ["Domain:=", "Sweep"], ["Freq:=", ["All"], "$er:=", ["All"], "ts:=", ["All"]],
                         ["X Component:=", "Freq", "Y Component:=", ["dB(S(P1,P1))"]])
        print("image:", t.export_png(app, "S11 tolerance", "tolerance_s11"))
    except Exception as e:
        print("tolerance report not exported:", e)
    app.save_project()
    t.release(app)

if rows:
    fs = [m["f_min"] for _, _, m, _ in rows]
    print(f"match frequency spans {min(fs):.3f}-{max(fs):.3f} GHz over the corners; "
          f"{sum(ok for *_, ok in rows)}/{len(rows)} corners keep a -10 dB band inside the ISM band")
