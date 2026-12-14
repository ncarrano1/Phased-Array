"""ADF4351 loop filter check: crossover, phase margin, settling and spur rejection.

Run from the repo root:  python3 scripts/pll_loop.py      (writes docs/pll/loop_filter.png)

The loop filter on the array board (hardware/gen/array_board.py) is the third-order passive filter
of the ADF4351 data sheet: C1 at the charge pump, R2 + C2 to ground, then R3 into C3 at VTUNE.
It was designed for 50 kHz and 50 degrees at ICP 2.5 mA, KV 40 MHz/V, fPFD 25 MHz, N = 98
(2450 MHz, integer-N). The measurement frequency is now 2410 MHz, which the firmware reaches in
fractional-N mode (INT 96, FRAC 10, MOD 25), so N = 96.4.

Values from the ADF4351 data sheet, Rev. A:
  KV = 40 MHz/V typical (specifications table; no min/max given)
  ICP = 2.50 mA for charge pump code 0111 with RSET = 5.1 kOhm (Figure 26)
  sink/source matching 2 %, ICP vs VCP 1.5 %, ICP vs temperature 2 %
  fPFD up to 32 MHz in fractional-N mode
  normalized phase noise floor -220 dBc/Hz and normalized 1/f noise -116 dBc/Hz, both at ABP 6 ns
  band selection takes 10 PFD cycles x the band select clock divider (firmware: 200)
"""
import math
import os

import numpy as np
from scipy import signal

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT = os.path.join(ROOT, "docs", "pll", "loop_filter.png")

# loop filter, array_board.py
C1, R2, C2, R3, C3 = 1.8e-9, 330.0, 27e-9, 1.3e3, 390e-12   # C35, R15, C36, R16, C37
ICP = 2.5e-3          # A, code 0111 with RSET 5.1 k
KV = 40e6             # Hz/V, data sheet typical
FPFD = 25e6           # Hz
BS_DIV = 200          # band select clock divider in the firmware


def open_loop(c1=C1, r2=R2, c2=C2, r3=R3, c3=C3, icp=ICP, kv=KV, n=96.4):
    """G(s) = ICP * KV * Z(s) / (N s), with Z = VTUNE / ICP of the filter. Returns (num, den)."""
    a, b = r2 * c2, r3 * c3
    # Z(s) = (1 + s a) / (s [(C1 + C2 + C3) + s (C1 a + C1 b + C2 b + C3 a) + s^2 C1 a b])
    z2 = c1 * a * b
    z1 = c1 * a + c1 * b + c2 * b + c3 * a
    z0 = c1 + c2 + c3
    num = np.array([0, 0, 0, icp * kv * a, icp * kv])
    den = n * np.array([z2, z1, z0, 0, 0])
    return num, den


def evaluate(num, den, f):
    s = 2j * math.pi * f
    return np.polyval(num, s) / np.polyval(den, s)


def crossover(num, den):
    f = np.logspace(2, 8, 20000)
    g = evaluate(num, den, f)
    mag = 20 * np.log10(np.abs(g))
    i = np.where(mag < 0)[0][0]
    # interpolate on log f
    lf = np.interp(0, [mag[i], mag[i - 1]], [math.log10(f[i]), math.log10(f[i - 1])])
    fc = 10 ** lf
    pm = 180 + math.degrees(np.angle(evaluate(num, den, fc)))
    return fc, pm


def closed_loop(num, den):
    return num, den + num            # T = G / (1 + G), normalized to the reference


def scaled(poly, w0):
    """Coefficients of p(s) with s = w0 * x (descending powers): keeps the numbers near 1."""
    deg = len(poly) - 1
    return np.array([c * w0 ** (deg - k) for k, c in enumerate(poly)])


def settling(num, den, tols=(1e-3, 1e-4), t_end=400e-6):
    """Step response of T = G / (1 + G). Time is scaled by w0 = 2 pi x 50 kHz, because the raw
    coefficients span about 20 decades and the solver loses accuracy on them."""
    w0 = 2 * math.pi * 50e3
    t = np.linspace(0, t_end, 40001)
    tn, td = closed_loop(num, den)
    tn, td = scaled(tn, w0), scaled(td, w0)
    tn, td = tn / td[np.nonzero(td)[0][0]], td / td[np.nonzero(td)[0][0]]
    _, y = signal.step((np.trim_zeros(tn, "f"), np.trim_zeros(td, "f")), T=t * w0)
    out = []
    for tol in tols:
        bad = np.where(np.abs(y - 1) > tol)[0]
        out.append(t[bad[-1] + 1] if len(bad) and bad[-1] + 1 < len(t) else (0.0 if not len(bad) else float("nan")))
    return out, t, y


def bandwidth(num, den):
    f = np.logspace(2, 8, 20000)
    tn, td = closed_loop(num, den)
    m = 20 * np.log10(np.abs(evaluate(tn, td, f)))
    i = np.where(m < -3)[0]
    i = i[i > np.argmax(m)][0]
    return f[i], m.max()


def main():
    n_frac, n_int = 2410e6 / FPFD, 2450e6 / FPFD
    print("ADF4351 loop filter: C1 1.8 nF, R2 330, C2 27 nF, R3 1.3 k, C3 390 pF; ICP 2.5 mA, fPFD 25 MHz")
    print(f"  zero  {1 / (2 * math.pi * R2 * C2) / 1e3:6.1f} kHz   (R2 C2)")
    print(f"  pole  {1 / (2 * math.pi * R2 * C1 * C2 / (C1 + C2)) / 1e3:6.1f} kHz   (R2, C1 in series with C2)")
    print(f"  pole  {1 / (2 * math.pi * R3 * C3) / 1e3:6.1f} kHz   (R3 C3)")

    rows = []
    print("\nCase                         N       fc (kHz)  PM (deg)  closed-loop BW (kHz)  peaking (dB)  settle 0.1% / 0.01% (us)")
    for label, n, kv in (("2410 MHz, fractional-N", n_frac, KV), ("2450 MHz, integer-N", n_int, KV)):
        num, den = open_loop(n=n, kv=kv)
        fc, pm = crossover(num, den)
        bw, peak = bandwidth(num, den)
        (t1, t2), _, _ = settling(num, den)
        rows.append((label, n, fc, pm))
        print(f"{label:28s} {n:5.1f}   {fc / 1e3:7.1f}   {pm:7.1f}    {bw / 1e3:7.1f}             {peak:5.2f}        "
              f"{t1 * 1e6:5.1f} / {t2 * 1e6:5.1f}")

    print("\nVCO gain spread at 2410 MHz (the data sheet gives KV typical only):")
    print("  KV (MHz/V)   fc (kHz)   PM (deg)")
    kv_cases = (20e6, 30e6, 40e6, 50e6, 60e6)
    for kv in kv_cases:
        fc, pm = crossover(*open_loop(n=n_frac, kv=kv))
        print(f"  {kv / 1e6:6.0f}       {fc / 1e3:7.1f}    {pm:6.1f}")

    rng = np.random.default_rng(1)
    fcs, pms = [], []
    for _ in range(5000):
        u = lambda tol: 1 + tol * (2 * rng.random() - 1)
        num, den = open_loop(c1=C1 * u(0.05), r2=R2 * u(0.01), c2=C2 * u(0.05), r3=R3 * u(0.01),
                             c3=C3 * u(0.05), icp=ICP * u(0.05), n=n_frac)
        fc, pm = crossover(num, den)
        fcs.append(fc)
        pms.append(pm)
    print(f"\nTolerances at 2410 MHz, KV 40 MHz/V (C0G caps 5 %, resistors 1 %, ICP 5 %), 5000 trials:")
    print(f"  fc {min(fcs) / 1e3:.1f} to {max(fcs) / 1e3:.1f} kHz, PM {min(pms):.1f} to {max(pms):.1f} deg")

    num, den = open_loop(n=n_frac)
    print("\nRejection of PFD-rate disturbances by the loop (open-loop gain, relative to in-band):")
    for name, fo in (("fractional spur, fPFD x 2/5 step (FRAC/MOD = 10/25)", 5e6),
                     ("integer-boundary spur, 2410 is 10 MHz from 2400", 10e6),
                     ("reference spur, fPFD", 25e6)):
        print(f"  {fo / 1e6:4.0f} MHz  {20 * math.log10(abs(evaluate(num, den, fo))):6.1f} dB   {name}")

    t_bs = 10 * BS_DIV / FPFD
    print(f"\nBand selection before the loop closes: 10 x {BS_DIV} / 25 MHz = {t_bs * 1e6:.0f} us")
    floor = -220 + 10 * math.log10(FPFD) + 20 * math.log10(n_frac)
    flick = -116 + 10 * math.log10(10e3 / 10e3) + 20 * math.log10(2.41)
    both = 10 * math.log10(10 ** (floor / 10) + 10 ** (flick / 10))
    print(f"In-band phase noise at 10 kHz: floor {floor:.1f}, 1/f {flick:.1f}, together {both:.1f} dBc/Hz")

    plot(n_frac, kv_cases)


def plot(n, kv_cases):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"
    SERIES = ["#257de0", "#f47230", "#00b894"]          # categorical slots 1-3, validated all-pairs
    cases = [(20e6, "KV 20 MHz/V (half)"), (40e6, "KV 40 MHz/V (data sheet typical)"), (60e6, "KV 60 MHz/V (1.5x)")]
    order = [1, 0, 2]                                    # typical gets slot 1 (blue)

    plt.rcParams.update({"font.size": 9, "axes.edgecolor": "#b3b3b3", "axes.labelcolor": TEXT,
                         "xtick.color": TEXT2, "ytick.color": TEXT2, "axes.titlesize": 10,
                         "axes.titleweight": "bold", "axes.titlecolor": TEXT, "axes.titlelocation": "left"})
    fig = plt.figure(figsize=(11, 7.2), dpi=150)
    gs = fig.add_gridspec(2, 2, hspace=0.42, wspace=0.22)
    ax_m = fig.add_subplot(gs[0, 0])
    ax_p = fig.add_subplot(gs[1, 0], sharex=ax_m)
    ax_c = fig.add_subplot(gs[0, 1])
    ax_s = fig.add_subplot(gs[1, 1])
    f = np.logspace(3, 7.5, 3000)
    t_us = None
    for idx, (kv, label) in enumerate(cases):
        color = SERIES[order[idx]]
        num, den = open_loop(n=n, kv=kv)
        g = evaluate(num, den, f)
        fc, pm = crossover(num, den)
        lw = 2.0 if kv == 40e6 else 1.4
        ax_m.semilogx(f, 20 * np.log10(np.abs(g)), color=color, lw=lw, label=label)
        if kv == 40e6:                                   # KV scales gain only: one phase curve serves all
            ax_p.semilogx(f, np.degrees(np.unwrap(np.angle(g))), color=color, lw=lw)
        ax_m.plot([fc], [0], "o", ms=6, color=color, mec="white", mew=1.5, zorder=5)
        ph_c = math.degrees(np.angle(evaluate(num, den, fc)))
        ax_p.plot([fc], [ph_c], "o", ms=6, color=color, mec="white", mew=1.5, zorder=5)
        if kv == 40e6:
            ax_m.annotate(f"crossover {fc / 1e3:.0f} kHz", (fc, 0), (fc * 2.2, 22), color=TEXT, fontsize=8.5,
                          arrowprops=dict(arrowstyle="-", color=TEXT2, lw=0.8))
            ax_p.annotate("", (fc, -180), (fc, ph_c), arrowprops=dict(arrowstyle="<->", color=TEXT2, lw=0.9))
            ax_p.text(fc * 1.2, (ph_c - 180) / 2, f"PM {pm:.0f}°", color=TEXT, fontsize=8.5, va="center")
        tn, td = closed_loop(num, den)
        ax_c.semilogx(f, 20 * np.log10(np.abs(evaluate(tn, td, f))), color=color, lw=lw)
        _, t, y = settling(num, den, t_end=150e-6)
        ax_s.plot(t * 1e6, y, color=color, lw=lw)

    ax_m.axhline(0, color=TEXT2, lw=0.8)
    ax_p.axhline(-180, color=TEXT2, lw=0.8)
    ax_c.axhline(-3, color=TEXT2, lw=0.8, ls=(0, (4, 3)))
    ax_c.text(1.2e3, -2.6, "−3 dB", color=TEXT2, fontsize=8)
    ax_s.axhline(1, color=TEXT2, lw=0.8)

    ax_m.set_title("Open-loop gain, 2410 MHz (N = 96.4)")
    ax_m.set_ylabel("|G| (dB)")
    ax_m.set_ylim(-80, 80)
    ax_p.set_title("Open-loop phase")
    ax_p.text(1.2e3, -112, "Phase doesn't depend on KV; dots mark each crossover.",
              color=TEXT2, fontsize=8)
    ax_p.set_ylabel("phase (deg)")
    ax_p.set_xlabel("offset frequency (Hz)")
    ax_p.set_ylim(-270, -90)
    ax_c.set_title("Closed loop, reference to output (normalized)")
    ax_c.set_ylabel("|T| (dB)")
    ax_c.set_xlabel("offset frequency (Hz)")
    ax_c.set_ylim(-40, 6)
    ax_s.set_title("Frequency step response")
    ax_s.set_ylabel("output / step")
    ax_s.set_xlabel("time after the loop closes (µs)")
    ax_s.set_xlim(0, 150)
    for ax in (ax_m, ax_p, ax_c, ax_s):
        ax.grid(True, which="major", color=GRID, lw=0.8)
        ax.grid(True, which="minor", axis="x", color=GRID, lw=0.4)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    plt.setp(ax_m.get_xticklabels(), visible=False)
    handles, labels = ax_m.get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=3, frameon=False, fontsize=9, labelcolor=TEXT,
               bbox_to_anchor=(0.5, 0.995))
    fig.text(0.5, 0.945, "ADF4351 loop: ICP 2.5 mA, fPFD 25 MHz; filter 1.8 nF, 330 Ω + 27 nF, 1.3 kΩ + 390 pF",
             ha="center", color=TEXT2, fontsize=9)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    fig.savefig(OUT, bbox_inches="tight", facecolor="white")
    print("\nwrote", os.path.relpath(OUT, ROOT))


if __name__ == "__main__":
    main()
