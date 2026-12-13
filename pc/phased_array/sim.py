"""Simulated array and detector boards that answer the firmware's command protocol.

The two boards share one SimWorld: the array's phase states and rotation decide the power at the
detector. The world has hidden per-element amplitude and phase errors and a phase shifter whose
states differ from the ideal table, so REV calibration and the lookup table can be tested against
known answers. Use with ArrayBoard(world.array()) and DetectorBoard(world.detector()).
"""
from __future__ import annotations

import numpy as np

from .calibration import DetectorCal
from .lut import N_STATES, PhaseTable
from .model import ElementPattern, Geometry, array_field
from .stepper_const import HALF_STEPS_PER_REV


class SimWorld:
    def __init__(self, seed: int = 1, geom: Geometry = None, angle_sign: int = 1,
                 peak_dbm: float = -32.0, floor_dbm: float = -62.0, noise_mv: float = 1.5,
                 elem_phase_err_deg: float = 25.0, elem_amp_err_db: float = 0.7,
                 shifter_phase_err_deg: float = 2.0, shifter_loss_spread_db: float = 0.6,
                 element: ElementPattern = None):
        self.rng = np.random.default_rng(seed)
        self.geom = geom or Geometry()
        self.angle_sign = angle_sign      # pattern angle = angle_sign x turntable angle
        self.peak_dbm = peak_dbm          # AD8318 input with all four in phase at boresight
        self.floor_dbm = floor_dbm
        self.noise_mv = noise_mv
        self.element = element or ElementPattern(q=1.0)
        self.det = DetectorCal()
        n = self.geom.n
        # hidden truths
        self.elem_phase = self.rng.uniform(-elem_phase_err_deg, elem_phase_err_deg, n)
        self.elem_amp_db = self.rng.normal(0.0, elem_amp_err_db, n)
        ideal = PhaseTable.ideal()
        self.shifter_phase = ideal.phase + self.rng.normal(0.0, shifter_phase_err_deg, N_STATES)
        self.shifter_loss = 6.5 + self.rng.uniform(-shifter_loss_spread_db, shifter_loss_spread_db, N_STATES)
        # board state
        self.states = [0] * 5
        self.rf = False
        self.freq = 2450
        self.power = 3
        self.lna = True
        self.steps = 0
        self.homed = True      # each command-line run is a fresh world: start homed at boresight

    # ------------------------------------------------------------ physics
    def true_table(self) -> PhaseTable:
        return PhaseTable(self.shifter_phase, self.shifter_loss, "simulated truth")

    def weights(self) -> np.ndarray:
        s = np.array(self.states[:4])
        ph = self.shifter_phase[s] + self.elem_phase
        amp_db = -self.shifter_loss[s] + 6.5 + self.elem_amp_db
        return 10 ** (amp_db / 20) * np.exp(1j * np.radians(ph))

    def rotation_deg(self) -> float:
        return self.steps * 360.0 / HALF_STEPS_PER_REV

    def detector_dbm(self) -> float:
        if not (self.rf and self.lna):
            return self.floor_dbm
        theta = self.angle_sign * self.rotation_deg()
        geom = Geometry(self.freq * 1e6, self.geom.pitch_m, self.geom.n)   # radiate at the programmed frequency
        e = abs(array_field(theta, self.weights(), geom, self.element)[0])
        sig = self.peak_dbm + 20 * np.log10(max(e, 1e-9) / self.geom.n) + (self.power - 3) * 3.0
        return 10 * np.log10(10 ** (sig / 10) + 10 ** (self.floor_dbm / 10))

    # ------------------------------------------------------------ transports
    def array(self) -> "SimTransport":
        return SimTransport(self, self._array_cmd)

    def detector(self) -> "SimTransport":
        return SimTransport(self, self._detector_cmd)

    def _array_cmd(self, w):
        c = w[0].upper()
        if c == "*IDN?":
            return "OK PHASED-ARRAY ARRAY REV-A FW-SIM SN-SIMARRAY"
        if c == "FREQ" and len(w) == 2:
            self.freq = int(w[1])
            return f"OK {self.freq}"
        if c == "FREQ?":
            return f"OK {self.freq}"
        if c == "PWR":
            self.power = int(w[1])
            return "OK"
        if c == "RF":
            self.rf = w[1].upper() == "ON"
            return "OK"
        if c == "LOCK?":
            return "OK 1"
        if c == "PS" and len(w) == 6 and w[1].upper() == "ALL":
            self.states[:4] = [int(v) for v in w[2:6]]
            return "OK"
        if c == "PS" and len(w) == 3:
            self.states[int(w[1])] = int(w[2])
            return "OK"
        if c == "PS?":
            return "OK " + " ".join(map(str, self.states))
        if c == "HOME":
            self.steps, self.homed = 0, True
            return f"OK {self.rotation_deg():.3f}"
        if c == "ZERO":
            self.steps, self.homed = 0, True
            return "OK 0.000"
        if c == "MOVE":
            if not self.homed:
                return "ERR not homed (HOME or ZERO first)"
            deg = float(w[1])
            if abs(deg) > 95:
                return "ERR outside travel limits (LIMITS?)"
            self.steps = int(round(deg * HALF_STEPS_PER_REV / 360.0))
            return f"OK {self.rotation_deg():.3f}"
        if c == "POS?":
            return f"OK {self.rotation_deg():.3f} {self.steps} {int(self.homed)}"
        if c == "STATUS?":
            return (f"OK FREQ={self.freq} PWR={self.power} RF={int(self.rf)} LOCK=1 "
                    f"POS={self.rotation_deg():.3f} HOMED={int(self.homed)} PS={','.join(map(str, self.states))}")
        return "ERR unknown command (try HELP)"

    def _detector_cmd(self, w):
        c = w[0].upper()
        if c == "*IDN?":
            return "OK PHASED-ARRAY DETECTOR REV-A FW-SIM SN-SIMDET"
        if c == "READ":
            n = int(w[1]) if len(w) > 1 else 256
            mv = float(self.det.mv(self.detector_dbm()))
            mean = mv + self.rng.normal(0, self.noise_mv / np.sqrt(n))
            return f"OK {mean:.2f} {self.noise_mv:.2f} {n}"
        if c == "LNA":
            self.lna = w[1].upper() == "ON"
            return "OK"
        if c == "VDDA?":
            return "OK 3301"
        if c == "STATUS?":
            return f"OK LNA={int(self.lna)} VDDA=3301"
        return "ERR unknown command (try HELP)"


class SimTransport:
    def __init__(self, world: SimWorld, handler):
        self.world, self.handler = world, handler
        self.port = "sim"

    def query(self, line: str, timeout: float = 0) -> str:
        w = line.split()
        try:
            return self.handler(w) if w else "ERR empty"
        except (ValueError, IndexError):
            return "ERR bad arguments"

    def close(self):
        pass
