"""The two boards over USB serial: one command line out, one reply line back (firmware/README.md)."""
from __future__ import annotations

import glob
import time
from typing import List, Optional, Tuple

USB_VID, USB_PID = 0x0483, 0x5740
QUICK_S = 2.0       # reply timeout for ordinary commands
MOTION_S = 60.0     # for MOVE, HOME and STEP, which reply when the motion ends


class BoardError(RuntimeError):
    pass


class SerialTransport:
    """A board's serial port. pyserial is imported here so the rest runs without it."""

    def __init__(self, port: str):
        try:
            import serial
        except ImportError as e:
            raise BoardError("pyserial is needed for real boards: pip3 install pyserial") from e
        self.port = port
        self.ser = serial.Serial(port, 115200, timeout=QUICK_S)
        time.sleep(0.05)
        self.ser.reset_input_buffer()
        self.ser.write(b"\n")       # end any half-sent line from before
        time.sleep(0.05)
        self.ser.reset_input_buffer()

    def query(self, line: str, timeout: float = QUICK_S) -> str:
        self.ser.timeout = timeout
        self.ser.write((line + "\n").encode())
        reply = self.ser.readline().decode(errors="replace").strip()
        if not reply:
            raise BoardError(f"{self.port}: no reply to {line!r} within {timeout} s")
        return reply

    def close(self):
        self.ser.close()


class Board:
    kind = ""

    def __init__(self, transport):
        self.t = transport

    def query(self, line: str, timeout: float = QUICK_S) -> List[str]:
        """Send a command; return the reply's fields after OK. Raise BoardError on ERR."""
        reply = self.t.query(line, timeout)
        if reply.startswith("OK"):
            return reply[2:].split()
        raise BoardError(f"{self.kind} {line!r}: {reply}")

    def idn(self) -> str:
        return " ".join(self.query("*IDN?"))

    def status(self) -> dict:
        return dict(f.split("=", 1) for f in self.query("STATUS?") if "=" in f)

    def close(self):
        self.t.close()


class ArrayBoard(Board):
    kind = "ARRAY"

    def freq(self, mhz: Optional[int] = None) -> int:
        return int(self.query(f"FREQ {mhz}" if mhz is not None else "FREQ?")[0])

    def power(self, code: int):
        self.query(f"PWR {code}")

    def rf(self, on: bool):
        self.query("RF ON" if on else "RF OFF")

    def locked(self) -> bool:
        return self.query("LOCK?")[0] == "1"

    def set_phase(self, ch: int, state: int):
        self.query(f"PS {ch} {state}")

    def set_phases(self, states) -> None:
        self.query("PS ALL " + " ".join(str(int(s)) for s in states))

    def phases(self) -> List[int]:
        return [int(v) for v in self.query("PS?")]

    def home(self) -> float:
        return float(self.query("HOME", MOTION_S)[0])

    def zero(self) -> float:
        return float(self.query("ZERO")[0])

    def move(self, deg: float) -> float:
        """Absolute move; returns the angle actually reached (whole half-steps)."""
        return float(self.query(f"MOVE {deg:.3f}", MOTION_S)[0])

    def position(self) -> Tuple[float, bool]:
        f = self.query("POS?")
        return float(f[0]), f[2] == "1"


class DetectorBoard(Board):
    kind = "DETECTOR"

    def read(self, n: int = 1024) -> Tuple[float, float]:
        """Mean and standard deviation of n readings of the AD8318 output, in mV."""
        f = self.query(f"READ {n}", QUICK_S + n * 30e-6)
        return float(f[0]), float(f[1])

    def lna(self, on: bool):
        self.query("LNA ON" if on else "LNA OFF")

    def vdda(self) -> int:
        return int(self.query("VDDA?")[0])


def candidate_ports() -> List[str]:
    try:
        from serial.tools import list_ports
        ports = [p.device for p in list_ports.comports() if p.vid == USB_VID and p.pid == USB_PID]
        if ports:
            return sorted(ports)
    except ImportError:
        pass
    return sorted(glob.glob("/dev/cu.usbmodem*"))


def find_boards() -> Tuple[Optional[ArrayBoard], Optional[DetectorBoard]]:
    """Open every candidate port and sort the boards by their *IDN? reply."""
    array = detector = None
    for port in candidate_ports():
        try:
            t = SerialTransport(port)
            idn = t.query("*IDN?")
        except Exception:
            continue
        if "PHASED-ARRAY ARRAY" in idn:
            array = ArrayBoard(t)
        elif "PHASED-ARRAY DETECTOR" in idn:
            detector = DetectorBoard(t)
        else:
            t.close()
    return array, detector
