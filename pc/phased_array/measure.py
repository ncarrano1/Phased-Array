"""Measurement procedures: pattern cuts, beam tracking, REV calibration and the coupon sweep.

Angles: the turntable angle is what the array board reports. The pattern angle is the direction of
the detector seen from the array, positive toward ANT4: pattern = angle_sign x turntable. Find
angle_sign on the first day by steering to +30 deg and running a cut: the peak should come out at
+30. If it comes out at -30, set angle_sign to -1 in config.json.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import time
from dataclasses import asdict, dataclass, field
from typing import Callable, List, Optional

import numpy as np

from .boards import ArrayBoard, DetectorBoard
from .calibration import DetectorCal, ElementCal, rev_element
from .lut import PhaseTable, load_or_ideal
from .model import ElementPattern, Geometry, steering_phases, weights

COUPON_CH = 4
SCAN_LIMIT_DEG = 45.0


@dataclass
class Config:
    freq_mhz: int = 2450
    pitch_m: float = 0.0612
    power_code: int = 3
    angle_sign: int = 1
    settle_s: float = 0.4          # after each move, for the board to stop swaying
    samples: int = 1024            # ADC readings averaged per point (about 21 ms)
    lut_path: str = "cal/phase_table.csv"
    element_cal_path: str = "cal/element_cal.json"
    detector_cal_path: str = "cal/detector_cal.json"
    element_pattern_path: Optional[str] = None   # HFSS embedded element pattern: CSV angle_deg, gain_db
    element_q: float = 1.0                       # cos^q stand-in until then
    data_dir: str = "data"
    base: str = field(default=".", repr=False)

    @classmethod
    def load(cls, path: str) -> "Config":
        c = cls()
        if os.path.exists(path):
            with open(path) as f:
                for k, v in json.load(f).items():
                    if hasattr(c, k):
                        setattr(c, k, v)
        c.base = os.path.dirname(os.path.abspath(path))
        return c

    def path(self, p: Optional[str]) -> Optional[str]:
        return None if p is None else (p if os.path.isabs(p) else os.path.join(self.base, p))


class Session:
    """Both boards plus everything needed to steer and to turn readings into dBm."""

    def __init__(self, array: ArrayBoard, detector: Optional[DetectorBoard], cfg: Config,
                 log: Callable[[str], None] = print):
        self.array, self.detector, self.cfg, self.log = array, detector, cfg, log
        self.geom = Geometry(cfg.freq_mhz * 1e6, cfg.pitch_m, 4)
        self.lut: PhaseTable = load_or_ideal(cfg.path(cfg.lut_path))
        ep = cfg.path(cfg.element_cal_path)
        self.ecal = ElementCal.load(ep) if ep and os.path.exists(ep) else ElementCal.none()
        dp = cfg.path(cfg.detector_cal_path)
        if dp and os.path.exists(dp):
            with open(dp) as f:
                self.dcal = DetectorCal(**json.load(f))
        else:
            self.dcal = DetectorCal()
        pp = cfg.path(cfg.element_pattern_path)
        self.element = ElementPattern.load(pp) if pp else ElementPattern(cfg.element_q)

    # ------------------------------------------------------------ basics
    def setup_rf(self):
        self.array.freq(self.cfg.freq_mhz)
        self.array.power(self.cfg.power_code)
        self.array.rf(True)
        time.sleep(0.05)
        if not self.array.locked():
            raise RuntimeError("synthesizer not locked")

    def require_homed(self):
        _, homed = self.array.position()
        if not homed:
            raise RuntimeError("turntable not homed: run 'home' (or 'zero' with the array facing the detector)")

    def states_for_beam(self, theta_s: float, corrected: bool = True) -> np.ndarray:
        target = steering_phases(theta_s, self.geom)
        if corrected:
            target = target - np.asarray(self.ecal.phase_deg)
        return self.lut.states_for(target)

    def steer(self, theta_s: float, corrected: bool = True) -> np.ndarray:
        s = self.states_for_beam(theta_s, corrected)
        self.array.set_phases(s)
        return s

    def model_weights(self, states) -> np.ndarray:
        """Excitations the model expects for these states: table phase and loss plus the REV errors."""
        ph, gain = self.lut.response(states)
        return weights(ph + np.asarray(self.ecal.phase_deg), gain - gain.mean() + np.asarray(self.ecal.amp_db))

    def read(self, settle: bool = True):
        if settle:
            time.sleep(self.cfg.settle_s)
        mv, sd = self.detector.read(self.cfg.samples)
        return mv, sd, float(self.dcal.dbm(mv))

    def pattern_angle(self, turntable_deg: float) -> float:
        return self.cfg.angle_sign * turntable_deg

    def turntable_for(self, pattern_deg: float) -> float:
        return pattern_deg / self.cfg.angle_sign

    # ------------------------------------------------------------ saving
    def meta(self, kind: str, **extra) -> dict:
        m = {"kind": kind, "time": dt.datetime.now().isoformat(timespec="seconds"),
             "array": self.array.idn(), "detector": self.detector.idn() if self.detector else None,
             "config": {k: v for k, v in asdict(self.cfg).items() if k != "base"},
             "phase_table": self.lut.source, "element_cal": asdict(self.ecal), "detector_cal": asdict(self.dcal)}
        m.update(extra)
        return m

    def save(self, kind: str, meta: dict, header: List[str], rows: List[list]) -> str:
        d = self.cfg.path(self.cfg.data_dir)
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, f"{dt.datetime.now():%Y%m%d_%H%M%S}_{kind}.csv")
        with open(path, "w", newline="") as f:
            f.write("# " + json.dumps(meta) + "\n")
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)
        return path

    # ------------------------------------------------------------ procedures
    def cut(self, steer_deg: float = 0.0, start: float = -90.0, stop: float = 90.0, step: float = 2.0,
            corrected: bool = True) -> str:
        """Pattern cut: fixed beam, rotate the array, log detector power against angle."""
        self.require_homed()
        self.setup_rf()
        states = self.steer(steer_deg, corrected)
        w = self.model_weights(states)
        rows = []
        for t in np.arange(start, stop + step / 2, step):
            actual = self.array.move(self.turntable_for(t))
            mv, sd, dbm = self.read()
            rows.append([round(actual, 3), round(self.pattern_angle(actual), 3), mv, sd, round(dbm, 3)])
            self.log(f"  {self.pattern_angle(actual):7.2f} deg  {dbm:7.2f} dBm")
        self.array.move(0.0)
        meta = self.meta("cut", steer_deg=steer_deg, corrected=corrected, states=[int(s) for s in states],
                         model_weights=[[float(x.real), float(x.imag)] for x in w])
        return self.save(f"cut_{steer_deg:+.0f}deg", meta, ["turntable_deg", "pattern_deg", "mv", "std_mv", "dbm"], rows)

    def track(self, start: float = -60.0, stop: float = 60.0, step: float = 5.0) -> str:
        """Beam tracking: at each angle, read with the beam steered at the detector and with a fixed
        broadside beam. Steering is clamped at the +/-45 deg design scan limit."""
        self.require_homed()
        self.setup_rf()
        fixed = self.states_for_beam(0.0)
        rows = []
        for t in np.arange(start, stop + step / 2, step):
            actual = self.array.move(self.turntable_for(t))
            theta = self.pattern_angle(actual)
            steer = float(np.clip(theta, -SCAN_LIMIT_DEG, SCAN_LIMIT_DEG))
            tracked = self.steer(steer)
            _, _, p_track = self.read()
            self.array.set_phases(fixed)
            _, _, p_fixed = self.read(settle=False)
            rows.append([round(actual, 3), round(theta, 3), steer, round(p_track, 3), round(p_fixed, 3),
                         " ".join(map(str, tracked))])
            self.log(f"  {theta:7.2f} deg  tracked {p_track:7.2f}  fixed {p_fixed:7.2f} dBm")
        self.array.move(0.0)
        return self.save("track", self.meta("track", fixed_states=[int(s) for s in fixed]),
                         ["turntable_deg", "pattern_deg", "steer_deg", "tracked_dbm", "fixed_dbm", "states"], rows)

    def rev(self, steps: int = 16) -> str:
        """REV calibration at boresight. Each element in turn is stepped through a full turn of
        phase while the others stay at their starting state, and the power is fitted for that
        element's amplitude and phase. Writes cal/element_cal.json, used by every later steer."""
        self.setup_rf()
        base = self.states_for_beam(0.0, corrected=False)
        base_ph, _ = self.lut.response(base)
        self.array.set_phases(base)
        results, rows = [], []
        for n in range(4):
            applied, power, gain = [], [], []
            for m in range(steps):
                s = self.lut.state_for(base_ph[n] + m * 360.0 / steps)
                states = base.copy()
                states[n] = s
                self.array.set_phases(states)
                _, _, dbm = self.read(settle=False)
                d = float(np.mod(self.lut.phase[s] - base_ph[n], 360.0))
                applied.append(d)
                power.append(10 ** (dbm / 10))
                gain.append(float(self.lut.loss[base[n]] - self.lut.loss[s]))
                rows.append([n, int(s), round(d, 3), round(dbm, 3)])
            r = rev_element(applied, power, n, gain_db=gain)
            results.append(r)
            self.log(f"  element {n}: |r| = {abs(r.r):.3f}, angle {np.degrees(np.angle(r.r)):7.2f} deg, "
                     f"fit rms {r.fit_rms_db:.2f} dB")
        self.array.set_phases(base)
        self.ecal = ElementCal.from_rev(results, base_ph, f"REV {dt.datetime.now():%Y-%m-%d %H:%M}, {steps} steps")
        cal_path = self.cfg.path(self.cfg.element_cal_path)
        os.makedirs(os.path.dirname(cal_path), exist_ok=True)
        self.ecal.save(cal_path)
        for n in range(4):
            self.log(f"  element {n}: phase {self.ecal.phase_deg[n]:7.2f} deg, amplitude {self.ecal.amp_db[n]:6.2f} dB")
        return self.save("rev", self.meta("rev", steps=steps, base_states=[int(s) for s in base],
                                          result=asdict(self.ecal)),
                         ["element", "state", "applied_deg", "dbm"], rows)

    def coupon(self, out_dir: str, dwell_s: Optional[float] = None, start: int = 0, stop: int = 511,
               wait: Callable[[str], None] = input) -> str:
        """Step the coupon's phase shifter through its states for the VNA. For each state, save the
        VNA's 2-port data as <out_dir>/state_NNN.s2p, then 'lut-build' turns the folder into the
        phase table. With dwell_s, waits that long per state instead of asking."""
        os.makedirs(out_dir, exist_ok=True)
        for s in range(start, stop + 1):
            self.array.set_phase(COUPON_CH, s)
            msg = f"state {s:3d}: save the VNA trace as {os.path.join(out_dir, f'state_{s:03d}.s2p')}"
            if dwell_s is None:
                wait(msg + ", then press Enter ")
            else:
                self.log(msg)
                time.sleep(dwell_s)
        self.array.set_phase(COUPON_CH, 0)
        return out_dir
