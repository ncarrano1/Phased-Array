"""Tune the patch to the target frequency and 50 ohm: solve, read S11, update fo and L, repeat.

    sim/hfss/vm.sh sim/hfss/tune_patch.py [--target 2.45] [--max-iter 6] [--fo 8] [--L 27.7] [--dry-run]

Each pass solves Setup1 at the present fo and L, then
  - moves fo so the resonance loop passes through 50 ohm (aedt_tools.next_fo), and
  - scales L so the S11 minimum lands on the target (aedt_tools.next_L),
until the minimum is within 3 MHz of the target and below -20 dB, or the pass limit is reached.
--fo and --L set the starting point (for example from the fo sweep). --dry-run reads the present
results and prints the next fo and L without solving or changing anything.

It refuses to start while another simulation is running. Every pass is logged to
results/tune_log.csv and the S11 curves are plotted to results/tune_s11.png.
"""
import argparse
import csv
import os

import aedt_tools as t

p = argparse.ArgumentParser()
p.add_argument("--target", type=float, default=2.45, help="GHz")
p.add_argument("--max-iter", type=int, default=6)
p.add_argument("--fo", type=float, default=None, help="starting feed offset, mm")
p.add_argument("--L", type=float, default=None, help="starting patch length, mm")
p.add_argument("--design", default=None)
p.add_argument("--dry-run", action="store_true")
a = p.parse_args()

os.makedirs(t.RESULTS, exist_ok=True)
log_path = os.path.join(t.RESULTS, "tune_log.csv")
app = t.connect(a.design)
history = []
try:
    if t.simulation_running(app):
        raise SystemExit("a simulation is running in AEDT: wait for it to finish, then run this again")
    if a.fo is not None:
        app["fo"] = f"{a.fo}mm"
    if a.L is not None:
        app["L"] = f"{a.L}mm"
    for it in range(1, a.max_iter + 1):
        fo, L = t.mm(app["fo"]), t.mm(app["L"])
        if not a.dry_run:
            print(f"pass {it}: solving with fo = {fo:.3f} mm, L = {L:.3f} mm", flush=True)
            if not app.analyze_setup("Setup1", blocking=True):
                raise SystemExit("Setup1 did not solve: check the AEDT message window (mesh limit?)")
        f, s = t.s11(app)
        m = t.metrics(f, s, a.target)
        history.append((it, fo, L, m, f, s))
        print(f"pass {it}: fo {fo:.3f} mm, L {L:.3f} mm: {t.describe(m)}", flush=True)
        done = abs(m["f_min"] - a.target) <= 0.003 and m["s_min_db"] <= -20
        fo_new = t.next_fo(fo, L, m["r_peak"], m["x_res"])
        L_new = t.next_L(L, m["f_min"], a.target)
        if done:
            print(f"tuned: fo = {fo:.3f} mm, L = {L:.3f} mm", flush=True)
            break
        print(f"   next: fo {fo:.3f} -> {fo_new:.3f} mm, L {L:.3f} -> {L_new:.3f} mm", flush=True)
        if a.dry_run:
            break
        app["fo"] = f"{fo_new:.3f}mm"
        app["L"] = f"{L_new:.3f}mm"
    else:
        print("pass limit reached: the last values are set in the design; run again to continue")
    app.save_project()
finally:
    t.release(app)

new_file = not os.path.exists(log_path)
with open(log_path, "a", newline="") as fh:
    w = csv.writer(fh)
    if new_file:
        w.writerow(["pass", "fo_mm", "L_mm", "f_min_ghz", "s_min_db", "z_min_re", "z_min_im", "f_res_ghz",
                    "r_peak", "x_res", "s_target_db", "bw_lo_ghz", "bw_hi_ghz", "dry_run"])
    for it, fo, L, m, _, _ in history:
        w.writerow([it, fo, L, m["f_min"], m["s_min_db"], m["z_min"].real, m["z_min"].imag, m["f_res"],
                    m["r_peak"], m["x_res"], m["s_target_db"], m["bw_lo"], m["bw_hi"], a.dry_run])

if history and not a.dry_run:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for it, fo, L, m, f, s in history:
        ax.plot(f, 20 * np.log10(np.abs(s)), label=f"pass {it}: fo {fo:.2f} mm, L {L:.2f} mm")
    ax.axvline(a.target, color="0.4", ls=":", lw=1)
    ax.axhline(-10, color="0.6", ls="--", lw=0.8)
    ax.set_xlim(a.target - 0.25, a.target + 0.25)
    ax.set_xlabel("Frequency (GHz)")
    ax.set_ylabel("S11 (dB)")
    ax.set_title("Patch tuning in HFSS")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(t.RESULTS, "tune_s11.png"), dpi=150)
    print("plot:", os.path.join(t.RESULTS, "tune_s11.png"))
