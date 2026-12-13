"""PE44820 phase lookup table: the measured transmission phase and loss of each of the 512 states.

"Phase" here is the change in S21 phase relative to state 0, wrapped to [0, 360). A phase shifter
adds delay, so it decreases as the state goes up. Following AN45, a target phase is reached with
the state whose measured phase is closest to it, out of all 512 (the OPT bit gives a second set of
256 states between the first). The table comes from the coupon: S21 at 2.45 GHz for every state.
"""
from __future__ import annotations

import csv
import glob
import os
import re
from typing import Optional, Tuple

import numpy as np

N_STATES = 512


class PhaseTable:
    def __init__(self, phase_deg: np.ndarray, loss_db: np.ndarray, source: str = ""):
        assert len(phase_deg) == N_STATES and len(loss_db) == N_STATES
        self.phase = np.mod(np.asarray(phase_deg, dtype=float), 360.0)
        self.loss = np.asarray(loss_db, dtype=float)
        self.source = source

    @classmethod
    def ideal(cls) -> "PhaseTable":
        """Nominal 8-bit steps of 360/256 deg (OPT ignored). For simulation and first tests only:
        at 2.45 GHz the real steps differ, which is what the coupon measurement is for."""
        s = np.arange(N_STATES) & 0xFF
        return cls(-s * 360.0 / 256.0, np.full(N_STATES, 6.5), "ideal 8-bit")

    @classmethod
    def load(cls, path: str) -> "PhaseTable":
        """CSV with columns state, phase_deg, loss_db (as written by save())."""
        d = np.genfromtxt(path, delimiter=",", names=True, comments="#")
        order = np.argsort(d["state"])
        return cls(d["phase_deg"][order], d["loss_db"][order], os.path.basename(path))

    def save(self, path: str):
        with open(path, "w", newline="") as f:
            f.write(f"# PE44820 phase table: {self.source}\n")
            w = csv.writer(f)
            w.writerow(["state", "phase_deg", "loss_db"])
            for s in range(N_STATES):
                w.writerow([s, f"{self.phase[s]:.3f}", f"{self.loss[s]:.3f}"])

    def state_for(self, target_deg: float) -> int:
        err = np.abs(np.mod(self.phase - target_deg + 180.0, 360.0) - 180.0)
        return int(np.argmin(err + 1e-9 * np.arange(N_STATES)))  # ties go to the lower state

    def states_for(self, targets_deg) -> np.ndarray:
        return np.array([self.state_for(t) for t in targets_deg], dtype=int)

    def response(self, states) -> Tuple[np.ndarray, np.ndarray]:
        """Actual (phase deg, gain dB) of the given states, for the model."""
        s = np.asarray(states, dtype=int)
        return self.phase[s], -self.loss[s]

    def rms_error(self, n_targets: int = 256) -> float:
        t = np.arange(n_targets) * 360.0 / n_targets
        e = [np.mod(self.phase[self.state_for(x)] - x + 180, 360) - 180 for x in t]
        return float(np.sqrt(np.mean(np.square(e))))


# ---------------------------------------------------------------- building the table from the coupon

def read_touchstone_s21(path: str, freq_hz: float) -> complex:
    """S21 at freq_hz from a 2-port Touchstone file (any of RI, MA, DB), linearly interpolated."""
    unit, fmt = 1e9, "MA"
    rows = []
    with open(path) as f:
        for line in f:
            line = line.split("!")[0].strip()
            if not line:
                continue
            if line.startswith("#"):
                tok = line[1:].upper().split()
                unit = {"HZ": 1.0, "KHZ": 1e3, "MHZ": 1e6, "GHZ": 1e9}.get(tok[0], 1e9) if tok else 1e9
                for t in tok:
                    if t in ("RI", "MA", "DB"):
                        fmt = t
                continue
            rows.append([float(v) for v in line.split()])
    data = np.array([r for r in rows if len(r) >= 9])
    f = data[:, 0] * unit
    a, b = data[:, 3], data[:, 4]  # S21 is the second pair in the 2-port order S11 S21 S12 S22
    if fmt == "RI":
        s21 = a + 1j * b
    else:
        mag = 10 ** (a / 20) if fmt == "DB" else a
        s21 = mag * np.exp(1j * np.radians(b))
    return complex(np.interp(freq_hz, f, s21.real) + 1j * np.interp(freq_hz, f, s21.imag))


def build_from_touchstone(folder: str, freq_hz: float = 2.45e9) -> PhaseTable:
    """Folder of state_000.s2p ... state_511.s2p from the coupon sweep (coupon command)."""
    s21 = np.full(N_STATES, np.nan, dtype=complex)
    for path in glob.glob(os.path.join(folder, "state_*.s2p")):
        m = re.search(r"state_(\d+)\.s2p$", path)
        if m and int(m.group(1)) < N_STATES:
            s21[int(m.group(1))] = read_touchstone_s21(path, freq_hz)
    missing = np.flatnonzero(np.isnan(s21.real))
    if len(missing):
        raise ValueError(f"{len(missing)} states missing from {folder}, first: {missing[:8].tolist()}")
    rel = s21 / s21[0]
    return PhaseTable(np.degrees(np.angle(rel)), -20 * np.log10(np.abs(s21)),
                      f"coupon S21 at {freq_hz / 1e9:.3f} GHz, {os.path.basename(os.path.normpath(folder))}")


def load_or_ideal(path: Optional[str]) -> PhaseTable:
    return PhaseTable.load(path) if path and os.path.exists(path) else PhaseTable.ideal()
