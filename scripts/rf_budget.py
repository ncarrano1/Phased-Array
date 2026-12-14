"""Stackup line widths, patch starting dimensions and the transmit loss budget.

Run from the repo root:  python3 scripts/rf_budget.py

Closed-form estimates only (Hammerstad-Jensen microstrip, cavity-model patch).
They give starting dimensions for ADS and HFSS, not final ones.
"""
import math

F = 2.45e9
C0 = 299_792_458.0
LAM0_MM = C0 / F * 1e3

# JLCPCB JLC04161H-7628, 1.6 mm, 1 oz outer / 0.5 oz inner (jlcpcb.com/impedance)
PREPREG_MM, PREPREG_ER = 0.2104, 4.4      # L1-L2 and L3-L4, 7628
CORE_MM, CORE_ER = 1.065, 4.6             # L2-L3
INNER_CU_MM, OUTER_CU_MM = 0.0152, 0.035
TAND = 0.02                               # assumed, FR-4 at 2.45 GHz
SIGMA_CU = 5.8e7
ROUGHNESS_FACTOR = 1.3                    # assumed conductor-loss multiplier


def microstrip(w, h, er, t=OUTER_CU_MM):
    """Z0 and eps_eff of a microstrip (mm), Hammerstad-Jensen with thickness."""
    we = w + t / math.pi * (1 + math.log(2 * h / t)) if t > 0 else w
    u = we / h
    a = (1 + math.log((u**4 + (u / 52) ** 2) / (u**4 + 0.432)) / 49
         + math.log(1 + (u / 18.1) ** 3) / 18.7)
    b = 0.564 * ((er - 0.9) / (er + 3)) ** 0.053
    ee = (er + 1) / 2 + (er - 1) / 2 * (1 + 10 / u) ** (-a * b)
    fu = 6 + (2 * math.pi - 6) * math.exp(-((30.666 / u) ** 0.7528))
    z0 = 60 / math.sqrt(ee) * math.log(fu / u + math.sqrt(1 + (2 / u) ** 2))
    return z0, ee


def width_for(z_target, h, er):
    lo, hi = 0.02, 5.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if microstrip(mid, h, er)[0] > z_target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def loss_db_per_mm(w, h, er):
    z0, ee = microstrip(w, h, er)
    rs = math.sqrt(math.pi * F * 4e-7 * math.pi / SIGMA_CU)
    a_c = 8.686 * rs / (z0 * w * 1e-3) * ROUGHNESS_FACTOR          # dB/m
    a_d = 27.3 * er / (er - 1) * (ee - 1) / math.sqrt(ee) * TAND / (LAM0_MM * 1e-3)
    return (a_c + a_d) * 1e-3


def patch(h, er):
    """Cavity-model starting dimensions, bandwidth and efficiency (mm)."""
    w = LAM0_MM / 2 * math.sqrt(2 / (er + 1))
    ee = (er + 1) / 2 + (er - 1) / 2 / math.sqrt(1 + 12 * h / w)
    dl = 0.412 * h * (ee + 0.3) * (w / h + 0.264) / ((ee - 0.258) * (w / h + 0.8))
    length = LAM0_MM / (2 * math.sqrt(ee)) - 2 * dl
    bw_rad = 3.77 * (er - 1) / er**2 * (w / length) * (h / LAM0_MM)
    q_rad = 1 / (math.sqrt(2) * bw_rad)
    q_d = 1 / TAND
    q_c = h * 1e-3 * math.sqrt(math.pi * F * 4e-7 * math.pi * SIGMA_CU)
    q_t = 1 / (1 / q_rad + 1 / q_d + 1 / q_c)
    return w, length, 1 / (math.sqrt(2) * q_t), q_t / q_rad


def pi_pad(att_db, z0=50.0):
    k = 10 ** (att_db / 20)
    return z0 * (k + 1) / (k - 1), z0 * (k * k - 1) / (2 * k)   # shunt, series


def main():
    print(f"f = {F/1e9:.2f} GHz, free-space wavelength = {LAM0_MM:.1f} mm\n")

    print("Microstrip on L4 over L3 ground (7628 prepreg, 0.2104 mm, er 4.4)")
    lines = {}
    for z in (50.0, 70.71):
        w = width_for(z, PREPREG_MM, PREPREG_ER)
        _, ee = microstrip(w, PREPREG_MM, PREPREG_ER)
        a = loss_db_per_mm(w, PREPREG_MM, PREPREG_ER)
        lines[z] = (w, ee, a)
        print(f"  {z:5.1f} ohm: w = {w:.3f} mm, eps_eff = {ee:.2f}, "
              f"quarter wave = {LAM0_MM/4/math.sqrt(ee):.1f} mm, loss = {a*100:.2f} dB/100 mm")

    # Patch on L1, L2 copper removed underneath, ground on L3
    h = PREPREG_MM + INNER_CU_MM + CORE_MM
    er_mix = h / (PREPREG_MM / PREPREG_ER + (INNER_CU_MM + CORE_MM) / CORE_ER)
    print(f"\nPatch on L1 over L3 ground: h = {h:.3f} mm, series-mixed er = {er_mix:.2f}")
    for er in (4.2, er_mix, 4.7):
        w, length, bw, eff = patch(h, er)
        print(f"  er {er:.2f}: W = {w:.1f} mm, L = {length:.2f} mm, "
              f"VSWR-2 bandwidth ~ {bw*100:.1f}% ({bw*F/1e6:.0f} MHz), efficiency ~ {eff*100:.0f}%")
    l_lo, l_hi = patch(h, 4.7)[1], patch(h, 4.2)[1]
    print(f"  er 4.2-4.7 moves resonance by ~{(l_hi/l_lo-1)*100:.1f}% "
          f"({(l_hi/l_lo-1)*F/1e6:.0f} MHz) for a fixed patch length")

    # Transmit loss budget, per antenna port
    a50, a70 = lines[50.0][2], lines[70.71][2]
    qw70 = LAM0_MM / 4 / math.sqrt(lines[70.71][1])
    trace_mm = 150.0            # assumed 50-ohm routing, synth to patch feed
    budget = [
        ("Two harmonic low-pass filters, 0.5 dB maximum each", 1.0),
        ("1:4 split", 10 * math.log10(4)),
        # ADS Momentum co-simulation of one stage (Lv 18.10 mm): S21 = -3.320 dB at 2.41 GHz, 0.31 dB
        # beyond the ideal split, of which 11 mm of 50 ohm port line is counted in the routing below.
        ("Two Wilkinson stages: arms, junctions, pads (ADS Momentum)", 2 * (3.320 - 10 * math.log10(2) - 11.0 * a50)),
        ("PE44820 at 2.45 GHz, mean of states (AN45 Fig. 6)", 7.0),
        (f"50 ohm microstrip, {trace_mm:.0f} mm (assumed length)", trace_mm * a50),
        ("Feed via and patch mismatch (assumed)", 0.3),
    ]
    fixed = sum(v for _, v in budget)
    print("\nLoss from synthesizer pin to one antenna port, attenuator excluded")
    for name, v in budget:
        print(f"  {v:5.2f} dB  {name}")
    print(f"  {fixed:5.2f} dB  total")

    target_total = -13.0                       # dBm into all four antennas
    target_port = target_total - 10 * math.log10(4)
    print(f"\nTarget: {target_total:.0f} dBm total into the antennas = {target_port:.1f} dBm per port")
    for p_synth in (-4, -1, 2, 5):
        att = p_synth - fixed - target_port
        note = "" if att >= 0 else "  (cannot reach target)"
        print(f"  synth {p_synth:+d} dBm -> attenuator {att:5.1f} dB{note}")

    print("\nPi attenuator, 50 ohm (shunt, series, shunt)")
    for att in (3, 4, 5, 6, 7, 8, 9, 10):
        rsh, rser = pi_pad(att)
        print(f"  {att:2d} dB: shunt {rsh:6.1f} ohm, series {rser:5.1f} ohm")


if __name__ == "__main__":
    main()
