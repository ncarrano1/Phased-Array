"""Plots of saved measurements, with the model overlaid on pattern cuts."""
from __future__ import annotations

import json
import os
from typing import Optional, Tuple

import numpy as np

from .calibration import rev_element
from .model import ElementPattern, Geometry, pattern_db, steering_phases, weights


def load(path: str) -> Tuple[dict, np.ndarray]:
    with open(path) as f:
        meta = json.loads(f.readline()[1:])
    data = np.genfromtxt(path, delimiter=",", names=True, skip_header=1, dtype=None, encoding=None)
    return meta, data


def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    return plt


def _style(ax, xlabel, ylabel):
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.grid(True, alpha=0.3)


def plot_cut(path: str, out: Optional[str] = None, element: Optional[ElementPattern] = None) -> str:
    meta, d = load(path)
    cfg = meta["config"]
    geom = Geometry(cfg["freq_mhz"] * 1e6, cfg["pitch_m"], 4)
    if element is None:
        pp = cfg.get("element_pattern_path")
        if pp:                                   # relative paths are relative to pc/, like config.json
            pp = pp if os.path.isabs(pp) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), pp)
        element = ElementPattern.load(pp) if pp and os.path.exists(pp) else ElementPattern(cfg.get("element_q", 1.0))
    th = np.linspace(-90, 90, 721)
    w_model = np.array([complex(a, b) for a, b in meta["model_weights"]])
    w_ideal = weights(steering_phases(meta["steer_deg"], geom))
    meas = d["dbm"] - d["dbm"].max()
    plt = _plt()
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(th, pattern_db(th, w_ideal, geom, element), color="0.6", lw=1.2, ls="--", label="Ideal steering")
    ax.plot(th, pattern_db(th, w_model, geom, element), color="C0", lw=1.6,
            label="Model: phase table + element calibration")
    ax.plot(d["pattern_deg"], meas, "o-", color="C3", ms=3.5, lw=1, label="Measured")
    ax.axvline(meta["steer_deg"], color="0.3", lw=0.8, ls=":")
    ax.set_xlim(-90, 90)
    ax.set_ylim(-40, 3)
    _style(ax, "Angle from boresight (deg)", "Normalized power (dB)")
    ax.set_title(f"Pattern cut, beam steered to {meta['steer_deg']:+.0f}°, {cfg['freq_mhz']} MHz")
    ax.legend(loc="lower center", fontsize=9)
    out = out or path.replace(".csv", ".png")
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def plot_track(path: str, out: Optional[str] = None) -> str:
    meta, d = load(path)
    ref = max(d["tracked_dbm"].max(), d["fixed_dbm"].max())
    plt = _plt()
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(d["pattern_deg"], d["tracked_dbm"] - ref, "o-", color="C0", ms=4, label="Beam steered at the detector")
    ax.plot(d["pattern_deg"], d["fixed_dbm"] - ref, "s--", color="C3", ms=3.5, label="Fixed broadside beam")
    for x in (-45, 45):
        ax.axvline(x, color="0.5", lw=0.8, ls=":")
    _style(ax, "Detector direction from boresight (deg)", "Power relative to peak (dB)")
    ax.set_title(f"Beam tracking, {meta['config']['freq_mhz']} MHz (dotted: ±45° scan limit)")
    ax.legend(fontsize=9)
    out = out or path.replace(".csv", ".png")
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def plot_rev(path: str, out: Optional[str] = None) -> str:
    meta, d = load(path)
    plt = _plt()
    fig, ax = plt.subplots(figsize=(8, 5))
    dd = np.linspace(0, 360, 361)
    for n in range(4):
        sel = d["element"] == n
        x, p = d["applied_deg"][sel], 10 ** (d["dbm"][sel] / 10)
        r = rev_element(x, p, n)    # classic fit, for the plot
        m = np.column_stack([np.ones_like(x), np.cos(np.radians(x)), np.sin(np.radians(x))])
        coef, *_ = np.linalg.lstsq(m, p, rcond=None)
        fit = coef[0] + coef[1] * np.cos(np.radians(dd)) + coef[2] * np.sin(np.radians(dd))
        ax.plot(x, 10 * np.log10(p), "o", color=f"C{n}", ms=4)
        ax.plot(dd, 10 * np.log10(fit), color=f"C{n}", lw=1.2, label=f"ANT{n + 1}: fit rms {r.fit_rms_db:.2f} dB")
    _style(ax, "Phase step applied to one element (deg)", "Detector power (dBm)")
    res = meta["result"]
    ax.set_title("REV calibration: " + ", ".join(f"{p:+.0f}°" for p in res["phase_deg"]) + " (relative to ANT1)")
    ax.set_xlim(0, 360)
    ax.legend(fontsize=9)
    out = out or path.replace(".csv", ".png")
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def plot_any(path: str) -> str:
    kind = load(path)[0]["kind"]
    return {"cut": plot_cut, "track": plot_track, "rev": plot_rev}[kind](path)
