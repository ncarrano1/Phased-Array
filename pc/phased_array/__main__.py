"""Command line: python3 -m phased_array [--sim] <command> ...   (run from the pc/ folder)"""
from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict

import numpy as np

from . import plots
from .boards import ArrayBoard, BoardError, DetectorBoard, candidate_ports, find_boards
from .calibration import DetectorCal
from .lut import build_from_touchstone
from .measure import Config, Session
from .model import Geometry, steering_phases

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def connect(args, need_detector=True):
    cfg = Config.load(args.config)
    if args.sim:
        from .sim import SimWorld
        world = SimWorld(seed=args.seed)
        # simulated runs keep their data and calibrations apart from the real ones
        out = args.sim_data or "sim_out"
        cfg.data_dir = os.path.join(out, "data")
        cfg.lut_path = os.path.join(out, "phase_table.csv")
        cfg.element_cal_path = os.path.join(out, "element_cal.json")
        cfg.detector_cal_path = os.path.join(out, "detector_cal.json")
        cfg.settle_s = 0.0
        s = Session(ArrayBoard(world.array()), DetectorBoard(world.detector()), cfg)
        s.world = world
        return s
    array, detector = find_boards()
    if array is None:
        sys.exit("array board not found (ports tried: %s)" % (", ".join(candidate_ports()) or "none"))
    if need_detector and detector is None:
        sys.exit("detector board not found")
    return Session(array, detector, cfg)


def main(argv=None):
    p = argparse.ArgumentParser(prog="phased_array", description=__doc__)
    p.add_argument("--sim", action="store_true", help="use simulated boards instead of USB")
    p.add_argument("--seed", type=int, default=1, help="simulation random seed")
    p.add_argument("--sim-data", default=None, help="folder for simulated runs' data and calibration (default pc/sim_out)")
    p.add_argument("--config", default=os.path.join(HERE, "config.json"))
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("ports", help="list serial ports that look like the boards")
    sub.add_parser("status", help="identify both boards and show their state")
    sp = sub.add_parser("steer", help="point the beam (RF on)")
    sp.add_argument("deg", type=float)
    sp.add_argument("--uncorrected", action="store_true", help="ignore the REV element calibration")
    sub.add_parser("home", help="home the turntable on its sensor")
    sub.add_parser("zero", help="call the present turntable position boresight")
    sp = sub.add_parser("cut", help="pattern cut with a fixed beam")
    sp.add_argument("--steer", type=float, default=0.0)
    sp.add_argument("--start", type=float, default=-90.0)
    sp.add_argument("--stop", type=float, default=90.0)
    sp.add_argument("--step", type=float, default=2.0)
    sp.add_argument("--uncorrected", action="store_true")
    sp = sub.add_parser("track", help="beam tracking against a fixed beam")
    sp.add_argument("--start", type=float, default=-60.0)
    sp.add_argument("--stop", type=float, default=60.0)
    sp.add_argument("--step", type=float, default=5.0)
    sp = sub.add_parser("rev", help="REV element calibration at boresight")
    sp.add_argument("--steps", type=int, default=16)
    sp = sub.add_parser("coupon", help="step the coupon shifter through its states for the VNA")
    sp.add_argument("out_dir")
    sp.add_argument("--dwell", type=float, default=None, help="seconds per state instead of pressing Enter")
    sp.add_argument("--start", type=int, default=0)
    sp.add_argument("--stop", type=int, default=511)
    sp = sub.add_parser("lut-build", help="phase table from the coupon's state_NNN.s2p files")
    sp.add_argument("folder")
    sp.add_argument("-o", "--out", default=None)
    sp.add_argument("--freq-mhz", type=float, default=None, help="default: freq_mhz in config.json")
    sp = sub.add_parser("detcal", help="fit the detector from readings at known input levels")
    sp.add_argument("--csv", default=None, help="CSV of dbm,mv pairs instead of measuring")
    sp = sub.add_parser("plot", help="plot a saved measurement")
    sp.add_argument("files", nargs="+")
    sp = sub.add_parser("model", help="print the steering phases and states for an angle")
    sp.add_argument("deg", type=float)
    args = p.parse_args(argv)

    try:
        run(args)
    except (BoardError, RuntimeError, ValueError) as e:
        sys.exit(f"error: {e}")


def run(args):
    cfg = Config.load(args.config)
    if args.cmd == "ports":
        for port in candidate_ports():
            print(port)
        return
    if args.cmd == "plot":
        for f in args.files:
            print(plots.plot_any(f))
        return
    if args.cmd == "lut-build":
        t = build_from_touchstone(args.folder, (args.freq_mhz or cfg.freq_mhz) * 1e6)
        out = args.out or cfg.path(cfg.lut_path)
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        t.save(out)
        print(f"{out}: rms phase error {t.rms_error():.2f} deg over 256 targets, "
              f"loss {t.loss.min():.2f} to {t.loss.max():.2f} dB")
        return
    if args.cmd == "detcal" and args.csv:
        d = np.loadtxt(args.csv, delimiter=",", comments="#")
        save_detcal(cfg, DetectorCal.fit(d[:, 0], d[:, 1], f"fit to {os.path.basename(args.csv)}"))
        return
    if args.cmd == "model":
        g = Geometry(cfg.freq_mhz * 1e6, cfg.pitch_m)
        ph = steering_phases(args.deg, g)
        print("phases (deg):", " ".join(f"{x:7.2f}" for x in ph))
        return

    s = connect(args, need_detector=args.cmd in ("cut", "track", "rev", "detcal", "status"))
    if args.cmd == "status":
        print(s.array.idn(), s.array.status())
        if s.detector:
            print(s.detector.idn(), s.detector.status())
        print("phase table:", s.lut.source, "| element cal:", s.ecal.source, "| detector cal:", s.dcal.source)
    elif args.cmd == "home":
        print("home:", s.array.home())
    elif args.cmd == "zero":
        print("zero:", s.array.zero())
    elif args.cmd == "steer":
        s.setup_rf()
        print("states:", s.steer(args.deg, not args.uncorrected).tolist())
    elif args.cmd == "cut":
        out = s.cut(args.steer, args.start, args.stop, args.step, not args.uncorrected)
        print(out, plots.plot_cut(out, element=s.element), sep="\n")
    elif args.cmd == "track":
        out = s.track(args.start, args.stop, args.step)
        print(out, plots.plot_track(out), sep="\n")
    elif args.cmd == "rev":
        out = s.rev(args.steps)
        print(out, plots.plot_rev(out), sep="\n")
    elif args.cmd == "coupon":
        print(s.coupon(args.out_dir, args.dwell, args.start, args.stop))
    elif args.cmd == "detcal":
        dbm, mv = [], []
        s.setup_rf()
        print("Feed the detector's RF_EXT input from a known level (synthesizer test port and attenuators).")
        while True:
            v = input("input level in dBm (blank to finish): ").strip()
            if not v:
                break
            m, sd, _ = s.read(settle=False)
            dbm.append(float(v))
            mv.append(m)
            print(f"  {m:.2f} mV (std {sd:.2f})")
        if len(dbm) < 2:
            sys.exit("need at least two levels")
        save_detcal(cfg, DetectorCal.fit(dbm, mv, "detcal"))


def save_detcal(cfg: Config, cal: DetectorCal):
    path = cfg.path(cfg.detector_cal_path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(asdict(cal), f, indent=2)
    print(f"{path}: slope {cal.slope_mv_per_db:.2f} mV/dB, intercept {cal.intercept_dbm:.2f} dBm")


if __name__ == "__main__":
    main()
