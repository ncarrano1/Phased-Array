"""PyAEDT helpers for the patch model, run inside the Windows VM (see vm.sh).

They attach to the AEDT session that is already open (student edition, gRPC, same Windows user),
never start or close AEDT, and leave the project open when they finish.
"""
from __future__ import annotations

import math
import os
import re
import warnings

import numpy as np

warnings.filterwarnings("ignore", category=FutureWarning)

AEDT_VERSION = "2025.2"
SWEEP = "Setup1 : Sweep"
Z0 = 50.0
HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")


def connect(design: str | None = None):
    """Attach to the open AEDT session and its active project; design defaults to the active one."""
    from ansys.aedt.core import Hfss
    return Hfss(design=design, version=AEDT_VERSION, student_version=True, new_desktop=False,
                close_on_exit=False)


def release(app):
    """Detach without closing anything."""
    app.release_desktop(close_projects=False, close_desktop=False)


def simulation_running(app) -> bool:
    return bool(app.odesktop.AreThereSimulationsRunning())


def mm(value) -> float:
    """'28.4mm' or 28.4 -> 28.4"""
    if isinstance(value, (int, float)):
        return float(value)
    return float(re.match(r"\s*([-+0-9.eE]+)", str(value)).group(1))


def s11(app, variations: dict | None = None):
    """Frequency (GHz) and complex S11 of the sweep, for one variation (default: the nominal design)."""
    sol = app.post.get_solution_data(expressions="S(P1,P1)", setup_sweep_name=SWEEP, variations=variations)
    if not sol:
        raise RuntimeError("no sweep results for this variation: solve Setup1 first")
    f, re_ = sol.get_expression_data("S(P1,P1)", formula="real")
    _, im = sol.get_expression_data("S(P1,P1)", formula="imag")
    return np.asarray(f, float), np.asarray(re_, float) + 1j * np.asarray(im, float)


def s11_by_variation(app, variable: str):
    """{value: (freq GHz, complex S11)} for every solved value of a swept design variable."""
    sol = app.post.get_solution_data(expressions="S(P1,P1)", setup_sweep_name=SWEEP,
                                     variations={variable: ["All"]})
    out = {}
    if not sol:
        return out
    for i, _ in enumerate(sol.variations):
        sol.set_active_variation(i)
        value = mm(sol.active_variation[variable]) if variable in sol.active_variation else i
        f, re_ = sol.get_expression_data("S(P1,P1)", formula="real")
        _, im = sol.get_expression_data("S(P1,P1)", formula="imag")
        out[value] = (np.asarray(f, float), np.asarray(re_, float) + 1j * np.asarray(im, float))
    return dict(sorted(out.items()))


def metrics(f, s, target_ghz: float = 2.45) -> dict:
    """Numbers that drive the tuning.

    f_min, s_min_db:  deepest S11 and where it is (the matched frequency)
    z_min:            impedance there
    f_res, r_peak, x_res:  resonance, taken as the peak of Re(Z), with the resistance and reactance
                      there; x_res is mostly the feed probe's inductance
    s_target_db:      S11 at the target frequency
    bw_lo, bw_hi:     -10 dB band edges around the minimum (None if it never reaches -10 dB)"""
    db = 20 * np.log10(np.abs(s) + 1e-12)
    z = Z0 * (1 + s) / (1 - s)
    i = int(np.argmin(db))
    k = int(np.argmax(z.real))
    j = int(np.argmin(np.abs(f - target_ghz)))
    lo = hi = None
    if db[i] < -10:
        a = i
        while a > 0 and db[a] < -10:
            a -= 1
        b = i
        while b < len(db) - 1 and db[b] < -10:
            b += 1
        lo, hi = float(f[a]), float(f[b])
    return dict(f_min=float(f[i]), s_min_db=float(db[i]), z_min=complex(z[i]), f_res=float(f[k]),
                r_peak=float(z.real[k]), x_res=float(z.imag[k]), s_target_db=float(db[j]), bw_lo=lo, bw_hi=hi)


def next_fo(fo: float, L: float, r_peak: float, x_res: float, max_step: float = 1.5) -> float:
    """Feed offset that puts the resonance loop through 50 ohm.

    The loop is roughly a circle from 0 to r_peak on the real axis, lifted by the probe reactance x_res.
    It passes through 50 ohm when r_peak = 50 + x_res^2 / 50. The resistance of a probe-fed patch goes
    as sin^2(pi fo / L), so scale fo accordingly. The step is limited, and the loop repeats."""
    r_target = Z0 + x_res * x_res / Z0
    s = math.sqrt(r_target / max(r_peak, 1e-3)) * math.sin(math.pi * fo / L)
    new = L / math.pi * math.asin(min(max(s, 0.0), 0.999))
    return float(min(max(new, fo - max_step), fo + max_step))


def next_L(L: float, f_min: float, target_ghz: float = 2.45) -> float:
    """Resonance scales as 1/L: move the matched frequency to the target."""
    return L * f_min / target_ghz


def describe(m: dict) -> str:
    z = m["z_min"]
    bw = f", -10 dB {m['bw_lo']:.3f}-{m['bw_hi']:.3f} GHz ({(m['bw_hi'] - m['bw_lo']) * 1e3:.0f} MHz)" if m["bw_lo"] else ""
    return (f"min {m['s_min_db']:6.2f} dB at {m['f_min']:.3f} GHz (Z {z.real:5.1f}{z.imag:+5.1f}j); "
            f"resonance {m['f_res']:.3f} GHz, R {m['r_peak']:5.1f}, X {m['x_res']:+5.1f}; "
            f"at target {m['s_target_db']:6.2f} dB{bw}")


DOCS = os.path.normpath(os.path.join(HERE, "..", "..", "docs", "hfss"))


def rebuild_report(app, name, category, plot_type, solution, context, families, components):
    """Delete a report of this name if there is one and create it again (native CreateReport)."""
    rep = app.post.oreportsetup
    if name in list(rep.GetAllReportNames()):
        rep.DeleteReports([name])
    rep.CreateReport(name, category, plot_type, solution, context, families, components)


def export_png(app, report: str, filename: str, width: int = 1600, height: int = 1000) -> str:
    """Save a report as docs/hfss/<filename>.png."""
    os.makedirs(DOCS, exist_ok=True)
    app.post.export_report_to_jpg(DOCS, report, width=width, height=height, image_format="png")
    produced = [f for f in os.listdir(DOCS) if f.startswith(report) and f.endswith(".png")]
    if not produced:
        raise RuntimeError(f"report {report!r} did not export")
    dst = os.path.join(DOCS, filename + ".png")
    if os.path.exists(dst):
        os.remove(dst)
    os.replace(os.path.join(DOCS, produced[0]), dst)
    return dst


def require_idle(app):
    if simulation_running(app):
        raise SystemExit("a simulation is running in AEDT: try again when it finishes")
