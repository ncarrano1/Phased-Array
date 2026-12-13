"""PC control and measurement software for the 2.45 GHz phased array.

Talks to the array board and the detector board over USB serial (see firmware/README.md for the
command protocol), runs pattern cuts, beam tracking, REV calibration and the coupon sweep, and
compares measured patterns with the array model. Every measurement also runs against simulated
boards (--sim), so the procedures can be exercised before the hardware exists.
"""
__version__ = "0.1.0"
