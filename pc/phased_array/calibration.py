"""Detector calibration (mV to dBm) and REV element calibration from power-only readings."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import List, Sequence

import numpy as np


@dataclass
class DetectorCal:
    """AD8318 transfer: V = slope x (P - intercept). Defaults are the data sheet's typical values
    at 2.2 GHz (-24.4 mV/dB, 19.6 dBm) and refer to the AD8318 input, after the LNA and filter.
    fit() replaces them with a measured line."""
    slope_mv_per_db: float = -24.4
    intercept_dbm: float = 19.6
    source: str = "AD8318 data sheet, typical at 2.2 GHz"

    def dbm(self, mv):
        return self.intercept_dbm + np.asarray(mv, dtype=float) / self.slope_mv_per_db

    def mv(self, dbm):
        return self.slope_mv_per_db * (np.asarray(dbm, dtype=float) - self.intercept_dbm)

    @classmethod
    def fit(cls, dbm: Sequence[float], mv: Sequence[float], source: str = "measured") -> "DetectorCal":
        slope, offset = np.polyfit(np.asarray(dbm, float), np.asarray(mv, float), 1)
        return cls(float(slope), float(-offset / slope), source)


# ---------------------------------------------------------------- REV

@dataclass
class RevResult:
    """REV result for one element: its field relative to the total field of the array with every
    element at its starting state, r = E_n / E_total."""
    element: int
    r: complex
    fit_rms_db: float
    applied_deg: List[float] = field(default_factory=list)
    power_mw: List[float] = field(default_factory=list)


def rev_element(applied_deg, power_mw, element: int, pick_small: bool = True, gain_db=None) -> RevResult:
    """Fit the power seen as one element's phase is stepped (Mano and Katagi's REV method).

    With the other elements fixed, total field = E0 - En + En exp(j d) for phase step d, so with
    c = 1 - r and r = En / E0:
        P(d) / |E0|^2 = |c|^2 + |r|^2 + 2 |c| |r| cos(d - d_max),   d_max = arg(c) - arg(r)
    A least-squares fit of P = A + a cos d + b sin d gives B = hypot(a, b) and d_max, then
        rho = |r| / |c| from rho + 1/rho = 2A / B,   r / c = rho exp(-j d_max),   r = q / (1 + q).
    The quadratic has two roots, rho and 1/rho. For four or more elements each element is the
    smaller part of the total, so the root with rho < 1 is the right one (pick_small).

    The PE44820's loss changes with state (about 1.3 dB across all states), so the stepped
    element's amplitude is not constant. Given gain_db, the gain of each step relative to the
    starting state (from the phase table), the classic result is refined by a least-squares fit of
        P_m = K |1 - r + r g_m exp(j d_m)|^2
    in dB, with K and complex r free."""
    d = np.radians(np.asarray(applied_deg, dtype=float))
    p = np.asarray(power_mw, dtype=float)
    m = np.column_stack([np.ones_like(d), np.cos(d), np.sin(d)])
    (A, a, b), *_ = np.linalg.lstsq(m, p, rcond=None)
    B = float(np.hypot(a, b))
    d_max = float(np.arctan2(b, a))
    ratio = max(A / B, 1.0 + 1e-9) if B > 0 else 1e9
    rho = ratio - np.sqrt(ratio * ratio - 1.0)
    if not pick_small:
        rho = 1.0 / rho
    q = rho * np.exp(-1j * d_max)
    r = q / (1 + q)
    g = np.ones_like(d) if gain_db is None else 10 ** (np.asarray(gain_db, dtype=float) / 20)

    def model(K, rr):
        return K * np.abs(1 - rr + rr * g * np.exp(1j * d)) ** 2

    K = float(np.mean(p) / np.mean(model(1.0, r)))
    if gain_db is not None:
        from scipy.optimize import least_squares
        f = lambda x: 10 * np.log10(np.clip(model(x[0], x[1] + 1j * x[2]), 1e-30, None) / p)
        sol = least_squares(f, [K, r.real, r.imag], x_scale=[K, 0.1, 0.1])
        K, r = float(sol.x[0]), complex(sol.x[1], sol.x[2])
    resid = 10 * np.log10(np.clip(model(K, r), 1e-30, None) / np.clip(p, 1e-30, None))
    return RevResult(element, complex(r), float(np.sqrt(np.mean(resid ** 2))), list(map(float, applied_deg)),
                     list(map(float, p)))


@dataclass
class ElementCal:
    """Per-element correction from REV: excitation of each element relative to element 0."""
    phase_deg: List[float]
    amp_db: List[float]
    source: str = ""

    @classmethod
    def from_rev(cls, results: List[RevResult], base_phase_deg: Sequence[float], source: str = "REV"):
        """The REV phases include the starting phase states; subtract them to get each channel's
        own error (feed network, shifter at its base state, patch)."""
        r = np.array([x.r for x in sorted(results, key=lambda x: x.element)])
        rel = r / r[0]
        ph = np.degrees(np.angle(rel)) - (np.asarray(base_phase_deg) - base_phase_deg[0])
        ph = np.mod(ph + 180.0, 360.0) - 180.0
        return cls(ph.tolist(), (20 * np.log10(np.abs(rel))).tolist(), source)

    @classmethod
    def none(cls, n: int = 4) -> "ElementCal":
        return cls([0.0] * n, [0.0] * n, "uncalibrated")

    @classmethod
    def load(cls, path: str) -> "ElementCal":
        with open(path) as f:
            return cls(**json.load(f))

    def save(self, path: str):
        with open(path, "w") as f:
            json.dump(asdict(self), f, indent=2)
