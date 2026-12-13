"""Tests against the simulated boards. Run from pc/: python3 -m pytest -q"""
import os

import numpy as np
import pytest

from phased_array.boards import ArrayBoard, BoardError, DetectorBoard
from phased_array.calibration import DetectorCal
from phased_array.lut import PhaseTable, build_from_touchstone
from phased_array.measure import Config, Session
from phased_array.model import Geometry, pattern_db, steering_phases, weights
from phased_array.plots import load
from phased_array.sim import SimWorld


def session(tmp_path, world=None, **cfg_kw):
    world = world or SimWorld(seed=3)
    cfg = Config(settle_s=0.0, samples=4096, base=str(tmp_path), **cfg_kw)
    s = Session(ArrayBoard(world.array()), DetectorBoard(world.detector()), cfg, log=lambda *_: None)
    return s, world


def peak_angle(path):
    _, d = load(path)
    return float(d["pattern_deg"][np.argmax(d["dbm"])])


def test_steering_model_peak():
    g = Geometry()
    th = np.linspace(-90, 90, 3601)
    for t in (-45, -20, 0, 30):
        p = pattern_db(th, weights(steering_phases(t, g)), g)
        assert abs(th[np.argmax(p)] - t) < 0.1


def test_ideal_table_quantization():
    t = PhaseTable.ideal()
    assert t.state_for(0) == 0
    assert t.state_for(359.5) == 0                      # wraps
    assert t.rms_error() < 1e-9                         # exact at its own 1.40625 deg grid
    rng = np.random.default_rng(0)
    x = rng.uniform(0, 360, 4000)
    e = [np.mod(t.phase[t.state_for(v)] - v + 180, 360) - 180 for v in x]
    assert abs(np.sqrt(np.mean(np.square(e))) - (360 / 256) / np.sqrt(12)) < 0.03


def test_rev_recovers_element_errors(tmp_path):
    s, w = session(tmp_path)
    s.lut = w.true_table()                              # as if the coupon table were loaded
    s.rev(steps=16)
    truth_ph = w.elem_phase - w.elem_phase[0]
    truth_amp = w.elem_amp_db - w.elem_amp_db[0]
    err = np.mod(np.array(s.ecal.phase_deg) - truth_ph + 180, 360) - 180
    assert np.max(np.abs(err)) < 0.5
    assert np.max(np.abs(np.array(s.ecal.amp_db) - truth_amp)) < 0.1
    assert os.path.exists(tmp_path / "cal" / "element_cal.json")


def test_cut_peaks_where_steered_after_rev(tmp_path):
    s, w = session(tmp_path)
    s.lut = w.true_table()
    s.rev()
    out = s.cut(steer_deg=30, start=0, stop=60, step=1)
    meta, _ = load(out)
    w_model = np.array([complex(a, b) for a, b in meta["model_weights"]])
    th = np.linspace(0, 60, 601)
    model_peak = th[np.argmax(pattern_db(th, w_model, s.geom, s.element))]
    assert 25 < model_peak < 30                         # the cos element pattern pulls the peak in
    assert abs(peak_angle(out) - model_peak) <= 1.0


def test_angle_sign_shows_as_mirrored_peak(tmp_path):
    s, w = session(tmp_path, SimWorld(seed=3, angle_sign=-1))
    out = s.cut(steer_deg=30, start=-60, stop=60, step=2)
    assert peak_angle(out) < -20                        # wrong sign in config: peak at -30


def test_tracking_beats_fixed_beam(tmp_path):
    s, _ = session(tmp_path)
    out = s.track(-40, 40, 10)
    _, d = load(out)
    off = np.abs(d["pattern_deg"]) >= 20
    assert np.all(d["tracked_dbm"][off] > d["fixed_dbm"][off] + 3)


def test_lut_from_touchstone_files(tmp_path):
    w = SimWorld(seed=5)
    truth = w.true_table()
    s21_0 = 0.47 * np.exp(1j * np.radians(-73.0))       # arbitrary fixture phase and loss
    for s in range(512):
        s21 = s21_0 * 10 ** (-(truth.loss[s] - truth.loss[0]) / 20) * np.exp(1j * np.radians(truth.phase[s]))
        with open(tmp_path / f"state_{s:03d}.s2p", "w") as f:
            f.write("! test\n# GHz S RI R 50\n")
            for fg in (2.40, 2.45, 2.50):
                f.write(f"{fg} 0.1 0 {s21.real} {s21.imag} {s21.real} {s21.imag} 0.1 0\n")
    t = build_from_touchstone(str(tmp_path), 2.45e9)
    dph = np.mod(t.phase - (truth.phase - truth.phase[0]) + 180, 360) - 180
    assert np.max(np.abs(dph)) < 1e-6
    assert np.allclose(t.loss - t.loss[0], truth.loss - truth.loss[0], atol=1e-6)


def test_error_replies_raise():
    a = ArrayBoard(SimWorld().array())
    with pytest.raises(BoardError):
        a.move(120)                                     # outside the +/-95 deg travel limit


def test_detector_cal_fit_roundtrip():
    true = DetectorCal(-24.0, 21.0)
    p = np.array([-50, -40, -30, -20])
    c = DetectorCal.fit(p, true.mv(p))
    assert abs(c.slope_mv_per_db + 24.0) < 1e-9 and abs(c.intercept_dbm - 21.0) < 1e-9
