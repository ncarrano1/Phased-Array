"""Array model: element positions, steering phases and the far-field pattern of the 1x4 array.

Angles are in degrees in the plane of the array (the scan plane), measured from boresight, positive
toward ANT4. Element n (ANT n+1) sits at x_n along the array, centred on the array's middle. A
plane wave from angle theta reaches element n with phase +k x_n sin(theta), so an excitation
w_n = a_n exp(j phi_n) gives the field  E(theta) = g(theta) sum_n w_n exp(j k x_n sin theta)
where g is the element pattern. Steering to theta_s uses phi_n = -k x_n sin(theta_s).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np

C = 299_792_458.0


@dataclass
class Geometry:
    freq_hz: float = 2.45e9
    pitch_m: float = 0.0612
    n: int = 4

    @property
    def k(self) -> float:
        return 2 * np.pi * self.freq_hz / C

    @property
    def x(self) -> np.ndarray:
        return (np.arange(self.n) - (self.n - 1) / 2) * self.pitch_m


def steering_phases(theta_s_deg: float, geom: Geometry) -> np.ndarray:
    """Excitation phase per element, degrees in [0, 360), for a beam at theta_s."""
    return np.mod(-np.degrees(geom.k * geom.x * np.sin(np.radians(theta_s_deg))), 360.0)


class ElementPattern:
    """Power pattern of one element in the scan plane, in dB.

    The default is cos(theta)^q in field, a stand-in until the HFSS embedded element pattern is
    loaded from a CSV of angle (deg) and gain (dB) with load()."""

    def __init__(self, q: float = 1.0, table: Optional[np.ndarray] = None):
        self.q, self.table = q, table

    @classmethod
    def load(cls, path: str) -> "ElementPattern":
        """CSV of angle (deg) and gain (dB). An HFSS far-field report exported as CSV loads as it
        is: the header picks out the Theta column and the first dB/gain column (export the phi = 0
        cut, theta -180 to 180, with only that one trace in the report). Without a header, the
        first two columns are angle and gain."""
        rows, ia, ig = [], 0, 1
        with open(path) as f:
            for line in f:
                parts = [p.strip().strip('"') for p in line.split(",")]
                try:
                    vals = [float(p) for p in parts]
                except ValueError:                  # a header: find the Theta and dB columns
                    low = [p.lower() for p in parts]
                    ia = next((i for i, p in enumerate(low) if p.startswith("theta")), ia)
                    ig = next((i for i, p in enumerate(low) if "db(" in p or "gain" in p), ig)
                    continue
                if len(vals) > max(ia, ig):
                    rows.append((vals[ia], vals[ig]))
        t = np.array(rows)
        t = t[(t[:, 0] >= -180) & (t[:, 0] <= 180)]
        return cls(table=t[np.argsort(t[:, 0])])

    def db(self, theta_deg) -> np.ndarray:
        th = np.asarray(theta_deg, dtype=float)
        if self.table is not None:
            return np.interp(th, self.table[:, 0], self.table[:, 1])
        c = np.clip(np.cos(np.radians(th)), 1e-6, None)
        return 20 * self.q * np.log10(c)


def array_field(theta_deg, weights, geom: Geometry, element: Optional[ElementPattern] = None) -> np.ndarray:
    """Complex far field at the given angles for complex element weights."""
    th = np.radians(np.atleast_1d(np.asarray(theta_deg, dtype=float)))
    w = np.asarray(weights, dtype=complex)
    af = np.exp(1j * geom.k * np.outer(np.sin(th), geom.x)) @ w
    if element is not None:
        af = af * 10 ** (element.db(np.degrees(th)) / 20)
    return af


def pattern_db(theta_deg, weights, geom: Geometry, element: Optional[ElementPattern] = None,
               normalize: bool = True) -> np.ndarray:
    p = 20 * np.log10(np.abs(array_field(theta_deg, weights, geom, element)) + 1e-12)
    return p - p.max() if normalize else p


def weights(phases_deg, amps_db=None) -> np.ndarray:
    ph = np.radians(np.asarray(phases_deg, dtype=float))
    a = np.ones_like(ph) if amps_db is None else 10 ** (np.asarray(amps_db, dtype=float) / 20)
    return a * np.exp(1j * ph)
