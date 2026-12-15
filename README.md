# Phased-Array

A 2.4 GHz, 1×4 electronically steered patch array, taken from simulation to a fabricated board to measured patterns using low-cost test gear.

![Block diagram](docs/array_block_diagram.png)

## Architecture

**Array board** (4-layer FR-4, mounted on a stepper shaft)

- ADF4351 synthesizer, 2.45 GHz CW
- Low-pass filter to remove synthesizer harmonics
- 7 dB fixed attenuator to set radiated power
- Printed 1:4 Wilkinson divider
- 4 × pSemi PE44820 8-bit digital phase shifters (1.4° steps) on a shared SPI bus, each with its own 4-bit address
- 4 × via-fed patches at λ/2 pitch (about 61 mm)
- STM32F072: SPI to synthesizer and phase shifters, USB to PC, stepper control
- ULN2003 driver and header for a 28BYJ-48 stepper turntable, with a home-sensor input

**Detector board**

- Receive patch → band-pass filter → low-noise amplifier → AD8318 log detector → STM32 12-bit ADC → USB to PC

## Planned measurements

- Radiation patterns: fixed phase state, rotate the array, log received power against angle
- Beam tracking: rotate the array while steering the beam to stay on the detector
- REV (rotating element electric field vector) calibration using power-only measurements
- Coupons on the same panel: single phase shifter, Wilkinson divider, through line

## Test setup (concept)

![Test setup: array board on the turntable, detector board down the range](docs/setup/test_setup.png)

The array board stands on edge on a frame that a 28BYJ-48 turns about a vertical axis, so the four patches sweep in azimuth past the detector board. Both boards connect to the PC over USB; the stepper and the home sensor plug into the array board. The second view is from the detector end, looking at the patches.

![The same setup seen from the detector end](docs/setup/test_setup_from_detector.png)

The board faces in these pictures are KiCad's 3D renders of the real layouts. The housing, frame and detector stand are a concept only: nothing mechanical has been designed or checked for clearance yet, and the frame would need to be plastic so it does not disturb the pattern. The range is drawn at 0.9 m so both ends fit; tests run at 2–3 m. `scripts/test_setup_render.py` makes both images.

## Status

Schematics, BOM and layout of all three boards are done and have been through a design review (see Design review below). All three pass DRC with no violations and match their schematics. The array and detector boards have no unconnected nets. On the coupon panel KiCad lists two unconnected ground items: the grounds of its three strips, which are pulled back from the V-cuts and become separate boards when snapped apart. The only DRC flags left are the USB-C connector's library outline at the board edge, where the connector overhangs by design. The patch size and feed position in the layout are the HFSS design (below); the Wilkinson arm length is the ADS Momentum design (below).

Firmware for both boards builds and has been checked on the host, but not yet on hardware; see `firmware/README.md`. The PC software in `pc/` runs the pattern cuts, beam tracking, REV calibration and coupon sweep, and is tested end to end against simulated boards; see `pc/README.md`.

## Phase shifter: PE44820 at 2.45 GHz

The PE44820 replaced the MACOM MAPS-011019 on cost. Its nominal band is 1.7–2.2 GHz; 2.45 GHz operation uses the narrowband optimization in pSemi Application Note 45.

From the datasheet (DOC-43214-8.01, 09/2026):

- **OPT in serial mode.** The OPT *pin* (pin 1) is the parallel-mode input and "must be tied low" in serial mode (Table 8). The OPT *bit* is Q8 of the 13-bit serial word, between D7 and A0 (Figure 2), and is what the firmware drives. The two statements do not conflict. The EVK manual confirms it: the EVK software loads 9-bit lookup tables in serial mode.
- Serial word, LSB first: D0–D7, OPT, A0–A3. Clock period 100 ns minimum. A device latches on LE only if A0–A3 in the word match its address pins (pins 32–29), so all four shifters share SI, CLK and LE.
- Pins 25–28 (SDO2, SDO1, CLKO, LEO) are outputs in serial mode and are left floating when unused.
- S/P (pin 3) high selects serial. VSS_EXT (pin 20) to ground enables the internal negative generator. Supply current is 130 µA typical, 200 µA maximum.
- In band: insertion loss 6 dB typical, 7.1 dB maximum; return loss 13 dB typical.
- Maximum switching rate 25 kHz with VSS_EXT grounded.

From AN45 (DOC-66142-2, 09/2025), read from plots, so good to a few tenths:

| At 2.45 GHz | Value | Source |
|---|---|---|
| RMS phase error, 2.4 GHz lookup table | about 0.7° | Fig. 3 |
| RMS phase error, table built at the operating frequency | about 0.4° | Fig. 3 minimum |
| Phase range | about 361° | Fig. 3 |
| Insertion loss across states | about 6.3 to 7.6 dB | Fig. 6 |
| RMS amplitude error | about 0.33 dB (0.1 dB in band) | Fig. 7 |

For a four-element array these errors put the error sidelobe floor near −34 dB, far below the −11 dB sidelobes of a uniform array. The 1.3 dB spread of loss with state is the larger effect, and the lookup table built on the coupon will record amplitude per state so it can go into the simulated patterns.

Not verified: return loss at 2.45 GHz. The 13 dB typical figure applies to 1.7–2.2 GHz, and the datasheet plots stop at 2.2 GHz, where worst-case S22 is about −14.5 dB and rising about 1.3 dB per 100 MHz, and S11 is about −18 dB. Extrapolating gives roughly 11 dB on RF2 and 15 dB on RF1 at 2.45 GHz, which is an estimate to confirm on the coupon. RF1 faces the antenna for that reason. pSemi's S-parameter download link is dead, so the files would have to be requested from pSemi.

The lookup table follows AN45: measure all 512 states on the coupon at 2.45 GHz and, for each of the 256 target phases, keep the state closest to it.

Sourcing: JLCPCB lists PE44820B-X as C6250847 (extended), $19.40 each, 98 in stock on 2026-12-12.

## Stackup

JLCPCB **JLC04161H-7628**, 1.6 mm, 1 oz outer and 0.5 oz inner copper. It is also JLCPCB's default 4-layer stackup. Values are from jlcpcb.com/impedance.

| Layer | Thickness | εr (JLCPCB) | Use |
|---|---|---|---|
| L1 copper | 0.035 mm | | Patches |
| Prepreg 7628 | 0.2104 mm | 4.4 | |
| L2 copper | 0.0152 mm | | Cleared under patches; ground elsewhere |
| Core | 1.065 mm | 4.6 | |
| L3 copper | 0.0152 mm | | Ground for patches and feed network |
| Prepreg 7628 | 0.2104 mm | 4.4 | |
| L4 copper | 0.035 mm | | Feed network and parts |

The 3313 and 1080 stackups were rejected because their thinner prepreg makes a 70.7 Ω line narrower than JLCPCB's 0.09 mm minimum trace.

Line widths on L4 over L3, checked three ways:

| Line | Closed-form (`scripts/rf_budget.py`) | ADS LineCalc, 2.41 GHz | JLCPCB calculator | Board |
|---|---|---|---|---|
| 50 Ω | 0.36 mm | 0.372 mm, εeff 3.19, λ/4 17.41 mm | 0.3586 mm | 0.36 mm |
| 70.7 Ω | 0.17 mm | 0.182 mm, εeff 2.97, λ/4 18.05 mm | 0.1638 mm | 0.17 mm |

- **Closed-form:** thin copper, no solder mask. Loss is about 1.5 dB per 100 mm at 50 Ω and 1.9 dB per 100 mm at 70.7 Ω.
- **LineCalc:** includes the 35 µm copper thickness but not the mask ([50 Ω](docs/ads/linecalc_50ohm.png), [70.7 Ω](docs/ads/linecalc_70ohm.png)). Thick copper on a 0.21 mm dielectric lowers εeff, so the quarter waves are longer than the closed-form 16.8 and 17.2 mm (those were at 2.45 GHz).
- **JLCPCB:** JLC04161H-7628, L4 referenced to L3, single-ended non-coplanar, with solder mask ([screenshot](docs/ads/jlcpcb_impedance_7628.webp)). JLCPCB builds to this calculator.
- **Board:** all three agree within 0.02 mm, which is inside etch tolerance, so the board keeps 0.36 and 0.17 mm. The arm length comes from the Momentum simulation of the divider.

Patch starting point for HFSS, with the patch on L1 and ground on L3:

- Substrate height 1.29 mm, series-combined εr 4.57
- W 36.7 mm, L 28.4 mm
- Estimated bandwidth for VSWR 2: about 2.4% (58 MHz)
- Estimated radiation efficiency: about 37%, assuming tan δ = 0.02
- εr anywhere from 4.2 to 4.7 moves resonance by about 140 MHz, more than twice the bandwidth, so the tolerance sweep matters
- The 2.0 mm version of the same stackup (JLC04201H-7628, core 1.465 mm) is worth one HFSS run for comparison

## Patch simulation (HFSS)

The model is built by `sim/hfss/build_patch.py`. `docs/hfss_patch_guide.md` walks through the same model by hand. `sim/hfss/README.md` lists all the scripts, including the PyAEDT ones that run the tuning from the Mac.

**Model:**
- **Patch:** one patch on a 70 mm square board, with the board's vias: a 0.4 mm feed via 4.2 mm off centre, and a shorting via at the centre.
- **Ground:** the 1.05 mm clearance hole in L3 around the feed.
- **Feed:** a coax wave port, de-embedded to the ground plane.
- **Substrate:** the two FR-4 layers are merged into one 1.2754 mm substrate at the series-combined εr of 4.57, with tan δ 0.02. Two separate layers exceed the student licence's mesh limit.

### Pass 1: starting dimensions (W 36.7 mm, L 28.4 mm, fo 4.2 mm)

![HFSS model, pass 1: substrate, patch and feed inside the air box](docs/hfss/pass1_model.webp)

The model: the 70 mm FR-4 board with the patch on top, the feed coax below the ground plane, and the air box (radiation boundary) around everything.

| S11 | Smith chart |
|---|---|
| ![S11, pass 1](docs/hfss/pass1_s11.webp) | ![Smith chart, pass 1](docs/hfss/pass1_smith.webp) |

| Result | Value |
|---|---|
| Resonance (S11 minimum) | 2.385 GHz, 2.7 % below target |
| S11 at resonance | −6.93 dB (\|Γ\| = 0.45) |
| Input impedance there | 20.3 + j12.4 Ω |

**What it shows:**
- **Resonance:** the closed-form starting length is 2.7 % long, which is typical. L comes down to about 28.4 × 2.385 / 2.45 ≈ 27.65 mm.
- **Undercoupled:** the resonance loop on the Smith chart is small, reaching only about 20–25 Ω, because the feed is too close to the patch centre. The input resistance of a probe-fed patch goes roughly as sin²(π·fo/L). Reaching 50 Ω, with some margin for the reactance below, needs fo of about 8 mm.
- **Inductive offset:** the whole loop sits on the inductive side. That's the feed via's own reactance, a 0.4 mm probe through 1.28 mm of substrate: about +j18 Ω by the standard probe formula, close to what HFSS shows. The board has it too. The best match will therefore fall slightly above the resonance peak, where the patch turns capacitive and cancels it.

**Next:** sweep fo from 6 to 9 mm (`sim/hfss/sweep_fo.py`), then set L from the new resonance, and repeat until S11 is at least 15 dB down at 2.45 GHz.

### Pass 2: feed offset sweep (L 28.4 mm, fo 6.5–9 mm)

`sim/hfss/sweep_fo.py` swept fo. `sim/hfss/aedt_status.py` read the results, and `sim/hfss/smith_report.py` drew the Smith chart.

| S11 | Smith chart |
|---|---|
| ![S11 for each feed offset](docs/hfss/pass2_fo_sweep_s11.webp) | ![Smith chart for each feed offset](docs/hfss/pass2_fo_sweep_smith.png) |

| fo | Deepest S11 | At | Impedance there | −10 dB band |
|---|---|---|---|---|
| 4.2 mm (pass 1) | −6.9 dB | 2.385 GHz | 20.3 + j12.4 Ω | — |
| 6.5 mm | −20.4 dB | 2.395 GHz | 42.1 + j3.9 Ω | 50 MHz |
| 7.0 mm | −29.3 dB | 2.395 GHz | 46.9 + j1.1 Ω | 60 MHz |
| **7.5 mm** | **−32.9 dB** | **2.395 GHz** | **52.2 − j0.7 Ω** | **60 MHz** |
| 8.0 mm | −22.9 dB | 2.400 GHz | 55.0 − j5.7 Ω | 65 MHz |
| 8.5 mm | −18.9 dB | 2.400 GHz | 60.0 − j7.6 Ω | 60 MHz |
| 9.0 mm | −16.3 dB | 2.400 GHz | 64.9 − j9.5 Ω | 65 MHz |

**What it shows:**
- **Coupling:** the resonance loop grows as the feed moves outward. It passes through 50 Ω at fo ≈ 7.5 mm, the critically coupled point. Below that the feed is undercoupled, and above it overcoupled.
- **Match frequency:** the resonance (the peak of the resistance) stays at 2.385 GHz throughout. The best match sits 10 MHz above it, where the patch's capacitive reactance cancels the probe's +j12–15 Ω, as predicted.
- **Bandwidth:** about 60 MHz (2.5 %) at −10 dB, in line with the closed-form estimate of 2.4 %.

**Next:** keep fo = 7.5 mm and shorten L to move the match from 2.395 to 2.45 GHz: L ≈ 28.4 × 2.395 / 2.45 ≈ 27.76 mm. `sim/hfss/tune_patch.py` iterates this.

### Pass 3: tuned (W 36.7 mm, L 27.76 mm, fo 7.5 mm)

`sim/hfss/tune_patch.py` started from fo = 7.5 mm and L = 27.76 mm and stopped after one solve: that point was already on target. `copper.py` then replaced the perfect conductors on the patch and ground with copper. The dimensions held. The tolerance sweep below then moved the design centre to 2.41 GHz (pass 4).

| Result | Perfect conductors | Copper |
|---|---|---|
| S11 minimum | −28.6 dB at 2.450 GHz | −34.4 dB at 2.450 GHz |
| Impedance there | 53.7 − j1.0 Ω | 51.8 − j0.8 Ω |
| −10 dB band | 2.420–2.485 GHz (65 MHz) | 2.420–2.485 GHz (65 MHz) |

**Convergence:** the copper solve took 11 adaptive passes, ending at a Delta S of 0.0066 with 54,689 elements (`sim/hfss/results/convergence.txt`). Copper makes HFSS refine harder, and with the earlier settings (at least 5 passes, 2 converged) it ran past the student mesh limit. The final settings are at least 3 passes, 1 converged and 15 % refinement per pass (`setup_lean.py`). They are safe here because the tuned patch converges on its own. The stricter settings only mattered for the badly matched first runs, where S barely changes between passes.

### Far field (final design, copper, 2.41 GHz)

![Gain cuts](docs/hfss/final_gain_cuts.png)

`sim/hfss/far_field.py`, results in `sim/hfss/results/far_field.txt`. The 2.45 GHz design gave the same figures to within 0.1 dB (`far_field_L27.76.txt`).

| Quantity | Value |
|---|---|
| Peak gain (broadside) | 3.27 dBi |
| Peak directivity | 6.90 dBi |
| Radiation efficiency | 43.4 % |
| H-plane (φ = 0°, the array's scan plane) 3 dB beamwidth | about 83° |
| E-plane (φ = 90°) 3 dB beamwidth | about 87° |
| H-plane gain at ±45° | −3.4 dB relative to broadside |

- **Efficiency:** the low efficiency is FR-4. A thin substrate stores a lot of energy relative to what it radiates, so loss takes more than half the power.
  - **Total Q:** the 60–65 MHz bandwidth implies about 27.
  - **Radiation Q:** at about 43 % efficiency, about 61, which puts the combined loss Q near 47.
  - **Where the loss is:** that's close to 1/tan δ = 50 for the dielectric alone, so the FR-4 accounts for most of it and the copper for little. The 0.02 loss tangent is an assumption, which makes it the main uncertainty in the efficiency.
- **Realized gain:** HFSS reports 2.79 dBi, but that figure is referenced to the feed coax's own impedance (about 100 Ω) rather than 50 Ω. Field quantities ignore the port renormalization. Referenced to 50 Ω, where S11 is −40 dB, the realized gain equals the gain to within 0.01 dB.
- **Scan loss:** a beam steered to ±45° loses about 3.4 dB of element gain, on top of the array factor's own scan loss. The measured patterns will show it.
- **Feeds the PC model:** the H-plane cut is saved as `sim/hfss/results/patch_hplane.csv`. `pc/config.json` points the PC software's array model at it, so the "simulated" curve in the measured-versus-simulated plots uses the HFSS element pattern rather than cos θ. It's the isolated patch on a 70 mm ground. The embedded pattern inside the four-element array is still to do (see Open items).

### FR-4 tolerance (copper model, L = 27.76 mm, tuned at εr 4.57)

`sim/hfss/tolerance.py` solved the tuned patch at εr 4.2, 4.4, 4.57 and 4.7, at 0.9×, 1.0× and 1.1× the nominal thickness (results in `sim/hfss/results/tolerance.csv`).

![S11 across the FR-4 corners](docs/hfss/tolerance_s11.png)

Frequency of the S11 minimum (GHz). ✗ means the −10 dB band misses the 2.400–2.4835 GHz ISM band:

| εr | 0.9× thickness | 1.0× | 1.1× |
|---|---|---|---|
| 4.2 | 2.550 ✗ | 2.545 ✗ | 2.540 ✗ |
| 4.4 | 2.495 | 2.490 | 2.485 |
| 4.57 (nominal) | 2.455 | 2.450 | 2.440 |
| 4.7 | 2.420 | 2.415 | 2.410 |

- **Match depth:** −27 dB or better at every corner, so the feed position is robust. Only the frequency moves.
- **Permittivity:** the frequency shifts about −26 MHz per 0.1 of εr. Thickness matters far less, 5–10 MHz for ±10 %.
- **Overlap with the band:** 9 of 12 corners keep part of the −10 dB band inside the ISM band. The synthesizer can be retuned anywhere in the band, so for those the measurement just moves to where the patch matches.
- **The εr 4.2 corners miss.** This is the likeliest way the board could go wrong. FR-4's permittivity falls with frequency, and JLCPCB's 4.4/4.6 figures are probably specified below 2.45 GHz, so the real board is more likely to come out low-εr, with the match high, than the other way.

**A lower design centre.** The synthesizer can run anywhere in the band, so the nominal design doesn't have to match at 2.45 GHz. Centring it lower spreads the corners across the band instead of off its top. `sim/hfss/check_corners.py` tried L = 28.22 mm (fo unchanged at 7.5 mm), with results in `sim/hfss/results/corners_L28.22.csv`:

| L = 28.22 mm | S11 minimum | −10 dB band | Overlaps ISM band? |
|---|---|---|---|
| εr 4.57, nominal thickness | −35.6 dB at 2.410 GHz | 2.375–2.440 GHz | yes |
| εr 4.2, 0.9× thickness (highest corner) | −45.7 dB at 2.515 GHz | 2.485–2.550 GHz | misses by 1.5 MHz |
| εr 4.7, 1.1× thickness (lowest corner) | −31.8 dB at 2.370 GHz | 2.335–2.400 GHz | just touches |

- **Spread vs window:** the corners span about 145 MHz, nearly the whole window that keeps a 65 MHz band overlapping the 83.5 MHz ISM band. No single centre covers every corner with margin.
- **What recentring buys:** at L ≈ 28.2 mm, the worst case misses by 1.5 MHz instead of about 35 MHz. Every corner is then measurable near one band edge, with S11 around −9 dB.
- **Effect on the patterns:** the four patches share one board, so they share its εr. A mismatch then costs all four the same power, which lowers the detector level a little but doesn't change the shape of the normalized patterns.
- **Effect on the model:** the measurement frequency moves the electrical pitch slightly. At 2.41 GHz the pitch is 0.49 λ instead of 0.50 λ. The PC model takes the frequency from `pc/config.json`, so it follows.
- **Decision:** the design is recentred at L = 28.22 mm (pass 4 below). The boards, the HFSS model and the PC software's default frequency (2410 MHz in `pc/config.json`) all use it.

### Pass 4: final design, recentred (W 36.7 mm, L 28.22 mm, fo 7.5 mm)

`sim/hfss/set_design.py` set L = 28.22 mm and moved Setup1's solution frequency, where HFSS refines the mesh and computes far fields, to 2.41 GHz. It then solved the copper model.

| S11 | Smith chart |
|---|---|
| ![Final S11](docs/hfss/final_s11.png) | ![Final Smith chart](docs/hfss/final_smith.png) |

| Result | Value |
|---|---|
| S11 minimum | −40.5 dB at 2.410 GHz |
| Impedance there | 50.9 − j0.4 Ω |
| −10 dB band | 2.380–2.440 GHz (60 MHz) |
| Convergence | 10 passes, Delta S 0.015, 44,651 elements |

**Measurement frequency:** 2.410 GHz at nominal FR-4. The real board will differ. The first bench step is to measure one patch's S11 with the VNA (a detector-board patch through its SMA is easiest) and set `freq_mhz` in `pc/config.json` to the match. The coupon's phase table is built at that same frequency.


## Wilkinson divider (ADS)

One stage of the divider, in Keysight ADS 2027 on the L4-over-L3 microstrip (0.2104 mm 7628 prepreg, εr 4.4, tan δ 0.02, 35 µm copper). The steps are in [docs/ads_wilkinson_guide.md](docs/ads_wilkinson_guide.md).

### Circuit model

`MTEE_ADS` junction, two `MLIN` 70.7 Ω arms (0.17 mm) of length Larm, a 100 Ω resistor across the arm ends, 50 Ω (0.36 mm) lines to the three ports. [`sim/ads/build_wilk_circuit.py`](sim/ads/build_wilk_circuit.py) builds the schematic from the ADS Python console and checks every connection.

![Circuit model schematic](docs/ads/circuit_schematic.webp)

Larm tuned to put the S11 minimum at 2.41 GHz: **Larm = 18.02 mm**.

![Circuit model results](docs/ads/circuit_results.webp)

| At 2.41 GHz | Result | Target |
|---|---|---|
| S11 | −34.9 dB | below −20 dB |
| S22 (= S33 by symmetry) | −39.6 dB | below −20 dB |
| Isolation S32 | −32.3 dB | below −20 dB |
| S21, S31 | −3.318 dB each, 0.32 dB below an ideal split | equal within 0.1 dB |
| Output phase difference | 0° | within 1° |

S11 and S32 stay below −25 dB across the whole 2.2–2.6 GHz sweep, and S21 varies by only 0.04 dB over it, so the stage is far wider than the patch's 2.38–2.44 GHz band.

This model ignores the coupling between the two arms (1.33 mm apart), the mitred corners and the resistor pads. It predicts an arm height of about Lv = Larm − 0.52 ≈ 17.5 mm in the layout.

### Momentum (EM) with the resistor co-simulated

[`sim/ads/build_wilk_em.py`](sim/ads/build_wilk_em.py) draws the stage exactly as the board's copper: KiCad's round-ended tracks (0.36 mm input and outputs, 0.17 mm arms 1.5 mm apart with 45° mitres), and the two 0402 pads at the arm tops. It also builds the substrate (PEC ground, 0.2104 mm FR4_7628 at εr 4.4 and tan δ 0.02, 35 µm thick copper, open top) and the pins. Ports 1–3 are TML-calibrated edge ports; port 4 is a direct port from pad to pad (P5 as the reference of P4), and the co-simulation puts the 100 Ω resistor across it. Momentum Microwave, adaptive 2.2–2.6 GHz, edge mesh, 30 cells per wavelength. No solder mask.

![Momentum layout and ports](docs/ads/em_layout.png)

![Co-simulation schematic](docs/ads/em_cosim_schematic.png)

The first run, at the circuit model's Lv = 17.50 mm, put the isolation dip at 2.50 GHz: the real arms are electrically about 3.5 % short of the circuit model's. Lengthening them by 17.5 × 0.09 / 2.41 ≈ 0.6 mm moved it onto 2.41 GHz. **Final: Lv = 18.10 mm** (arm centreline 18.62 mm, against 18.02 mm in the circuit model).

![Co-simulation, Lv 18.10 mm](docs/ads/em_cosim_results_Lv18.10.webp)

| | Lv 17.50 mm | **Lv 18.10 mm** | Target |
|---|---|---|---|
| S11 at 2.41 GHz (worst in 2.38–2.44) | −24.8 (−24.0) dB | **−26.4 (−25.8) dB** | below −20 dB |
| S22 = S33 | −30.5 dB | **−30.2 dB** | below −20 dB |
| Isolation S32 | −28.9 dB, dip at 2.50 GHz | **−30.2 dB, dip at 2.41 GHz** | below −20 dB |
| S21, S31 | −3.318 dB, −3.317 dB | **−3.320 dB each** | equal within 0.1 dB |

- **Symmetry check:** in the 4-port EM data before the resistor goes in, S41 is −95 dB. Driving the input puts no voltage across the resistor port, so the drawn copper and the pad-to-pad port are symmetric. ([4-port data, Lv 18.10](docs/ads/em_4port_Lv18.10.webp); [Lv 17.50](docs/ads/em_4port_Lv17.50.webp); [co-simulation, Lv 17.50](docs/ads/em_cosim_results_Lv17.50.png))
- **Loss:** 0.31 dB per stage beyond the ideal 3.01 dB split, including the 11 mm of 50 Ω port line. The loss budget uses this.
- **Balance:** the outputs match to 0.001 dB. By the symmetry above, the phase difference is zero to within the simulation's accuracy.
- **On the board:** `ARM = Lv + ARM_GAP = 18.85` in `layout_array.py` and `layout_coupons.py`. Both stages and the coupon divider use it.
- **Not modelled:** solder mask (it raises εeff slightly, which would lower the centre a little; `build_wilk_em.py mask` builds the substrate for that run), the 0402 resistor's own parasitics, and stage-to-stage interaction in the full 1:4.

## Loss budget

From the synthesizer pin to one antenna port, without the attenuator:

| Item | Loss | Basis |
|---|---|---|
| Two harmonic low-pass filters | 1.0 dB | Datasheet maximum, 0.5 dB each |
| 1:4 split | 6.0 dB | Exact |
| Two Wilkinson stages: arms, junctions, resistor pads | 0.3 dB | ADS Momentum, 0.31 dB per stage beyond the ideal split, less the 11 mm of 50 Ω port line counted below |
| PE44820, mean over states | 7.0 dB | AN45 Fig. 6 |
| 50 Ω microstrip, 150 mm | 2.3 dB | Calculated, length assumed |
| Feed via and patch mismatch | 0.3 dB | Assumed |
| **Total** | **16.9 dB** | |

The target is −13 dBm into the four antennas together, which is −19 dBm per port. With the ADF4351 at its +5 dBm setting that leaves 7.1 dB for the attenuator. A **7 dB** pi pad (130 Ω shunt, 45.3 Ω series, 130 Ω shunt, in 0402) gives −12.9 dBm. (Before the divider was simulated, its loss was estimated at 0.95 dB, which gave −13.6 dBm with the same pad.)

- +5 dBm is the synthesizer's highest setting, so no firmware setting can raise radiated power above the design value.
- The −13 dBm target assumed 12 dBi of array gain. HFSS gives 3.27 dBi per patch (43.4 % efficiency), so the array gives about 9.3 dBi at broadside. With the 7 dB pad that is −12.9 + 9.3 ≈ −3.6 dBm EIRP, 2.6 dB under the −1 dBm limit. The pad stays at 7 dB: the margin covers the ADF4351's ±1 dB output tolerance and the model's uncertainty, and the detector still has enough signal (next section).
- The ADF4351 output is specified as ±1 dB, and whether the programmed level is per pin or differential is ambiguous in its datasheet. The pad resistors are the adjustment for both.

**Harmonics.** The ADF4351's third harmonic is −13 dBc and its second −19 dBc. Part 15.249 limits harmonics to 500 µV/m at 3 m, which is −41 dBm EIRP, about 40 dB below the fundamental limit. The Johanson 2450LP14B100 low-pass filter (C3155792) rejects 35 dB at the second harmonic and 25 dB at the third. One filter leaves the third harmonic about 38 dB below the fundamental, short of the 40 dB needed, and there is no spectrum analyzer here to check it. The board therefore has two, one each side of the pad so the pad isolates them and their rejection adds: about 63 dB at the third harmonic and 89 dB at the second, on paper.

**Supply current from USB, array board:**

| Load | Current |
|---|---|
| ADF4351 | 112 mA typical, 133 mA maximum |
| STM32F072 and reference oscillator | about 35 mA |
| Four PE44820 | under 1 mA |
| 28BYJ-48, two phases on | about 180 mA, assuming 50 Ω coils |
| **Total** | about 350 mA moving, 170 mA with the coils off |

The gearbox holds position unpowered, so the coils are switched off for each reading. That also removes motor noise from the measurement.

## Detector range

The AD8318 holds ±1 dB down to −60 dBm. With about −48 dBm at the beam peak at 2.5 m (−3.6 dBm EIRP, 48.0 dB of free-space loss at 2.41 GHz, 3.27 dBi receive patch), the detector alone would measure only about 13 dB of the pattern, which barely reaches the first sidelobe. The receive chain ahead of the AD8318 raises that to about 28 dB:

| Stage | Part | Gain | Level at the beam peak |
|---|---|---|---|
| Patch | | | −48 dBm |
| Band-pass filter FL1 | Sunlord SLFB18-2R450G-07TF (C96751) | −1.8 dB | −49.8 dBm |
| LNA | TI TRF37D73 (C2151367), 3.3 V | +19.5 dB | −30.3 dBm |
| Band-pass filter FL2 | the same part | −1.8 dB | −32.1 dBm at the AD8318 |

- **Why a second filter.** The LNA has gain from 1 MHz to 6 GHz (22 dB at 0.4 GHz, 10 dB at 6 GHz, noise figure 3.25 dB) and the AD8318 detects from 1 MHz to 8 GHz. Without FL2 the detector would see all of the LNA's output noise: kT + 3.25 dB + the gain integrated over 0.4–6 GHz (115 dB-Hz) ≈ −56 dBm, which is above the −60 dBm the range figure assumes and would cost about 4 dB of it. FL2 passes only the in-band part, about −66 dBm for an assumed 500 MHz noise bandwidth. These are calculated from data sheet figures, not measured.
- **Check on the first board:** with the array silent, read the detector with the LNA on and off. The two readings should differ by less than about 1 dB (25 mV).
- **Input limit at J3.** The LNA can put out +16.5 dBm (its 1 dB compression point) and the AD8318's absolute maximum is +12 dBm, so a strong signal cabled into J3 can damage the detector. Keep it at −10 dBm or less; the board's silkscreen says so. A VNA port at its default level is usually above that, so set the VNA's power down or add an attenuator.
- The microcontroller can power the LNA down to read the detector floor.
- The AD8318 needs 4.5–5.5 V at 68 mA, so it runs from filtered USB 5 V. The fuse and bead drop up to 0.15 V, so a sagging USB port (below about 4.65 V) takes it out of specification. Use a short cable on a powered port.

The detector is broadband, so it also sees Wi-Fi and Bluetooth. Firmware should take the median of many samples per point, and the 2.4 GHz Wi-Fi at the test site should be off during a run.

## Synthesizer loop filter

The ADF4351's loop filter is the data sheet's third-order passive filter: C35 1.8 nF at the charge pump, R15 330 Ω with C36 27 nF to ground, then R16 1.3 kΩ into C37 390 pF at VTUNE. The capacitors are C0G (±5 %) and the resistors ±1 %. It was designed for 50 kHz and 50° at a charge-pump current of 2.5 mA, KV = 40 MHz/V and a 25 MHz phase detector.

[`scripts/pll_loop.py`](scripts/pll_loop.py) checks it. An LTspice AC run of the filter ([`sim/ltspice/adf4351_loop_filter.cir`](sim/ltspice/adf4351_loop_filter.cir)) agrees with the script's filter impedance to within 0.003 dB and 0.01° from 1 kHz to 25 MHz.

![ADF4351 loop analysis](docs/pll/loop_filter.png)

| | 2410 MHz (fractional-N, N = 96.4) | 2450 MHz (integer-N, N = 98) |
|---|---|---|
| Crossover | 51.2 kHz | 50.5 kHz |
| Phase margin | 49.6° | 49.6° |
| Closed-loop −3 dB bandwidth | 90 kHz | 89 kHz |
| Closed-loop peaking | 2.6 dB | 2.6 dB |
| Settling after a frequency step, to 0.1 % / 0.01 % | 33 / 38 µs | 32 / 42 µs |

- **Verified from the data sheet (Rev. A):** KV 40 MHz/V typical; 2.50 mA for charge-pump code 0111 with RSET = 5.1 kΩ (Figure 26); for fractional-N, a 6 ns antibacklash pulse, charge cancellation off and 40-cycle lock detect. The firmware already programs those settings at 2410 MHz (INT 96, FRAC 10, MOD 25).
- **KV is the main unknown:** the data sheet gives only a typical value. From half to 1.5 times it, the crossover moves from 29 to 72 kHz and the phase margin stays between 46° and 50°. Component tolerances (C0G 5 %, resistors 1 %, charge pump 5 %) move it 48.6–53.9 kHz and 47.9–51.3° (5000 trials).
- **Stability:** the closed-loop poles are at −505 kHz, −74 kHz and −44 ± j15 kHz, all in the left half-plane.
- **Spurs:** at 2410 MHz the fractional part is 10/25 = 2/5, so fractional spurs fall at multiples of 5 MHz, the integer-boundary spur at 10 MHz (from 2400 MHz) and the reference spur at 25 MHz. The loop attenuates disturbances at those offsets by 89, 107 and 131 dB relative to in-band.
- **Phase noise:** about −104 dBc/Hz at 10 kHz offset in-band, from the data sheet's normalized floor (−220 dBc/Hz) and 1/f figure (−116 dBc/Hz). One synthesizer feeds all four channels and the detector measures power, so neither phase noise nor these spurs enter the measurement.
- **Lock:** after each frequency change the ADF4351 spends 80 µs selecting its VCO band (10 × the band select divider of 200, at 25 MHz), then the loop settles in about 40 µs. The PC sets the frequency once per run.
- **Result:** the filter values stand. Nothing on the board changes.

## Schematics and BOM

| Board | Schematic | PDF | BOM |
|---|---|---|---|
| Array | `hardware/array_board/array_board.kicad_sch` | `docs/schematics/array_board.pdf` | `hardware/bom/array_board_bom.csv` |
| Detector | `hardware/detector_board/detector_board.kicad_sch` | `docs/schematics/detector_board.pdf` | `hardware/bom/detector_board_bom.csv` |
| Coupons | `hardware/coupons/coupons.kicad_sch` | `docs/schematics/coupons.pdf` | `hardware/bom/coupons_bom.csv` |

The schematics are generated. Each board is a Python file in `hardware/gen/` listing its parts and the net on every pin, and `schgen.py` writes the KiCad file from it. Regenerating overwrites the `.kicad_sch`, so change the Python file, not the drawing.

Within each section, parts are joined by wires, and power and ground use power symbols. Net labels appear only on nets that run between sections, such as the SPI and USB lines from the microcontroller.

- `python3 hardware/gen/array_board.py` (or `detector_board.py`, `coupons.py`) regenerates a schematic
- `python3 hardware/gen/check.py array_board` exports the netlist with `kicad-cli` and checks that every net in the board file is exactly one KiCad net, with nothing else joined to it
- `python3 hardware/gen/bom.py` writes the BOMs and prints the cost summary
- `python3 hardware/gen/fab.py` writes the files JLCPCB needs and checks today's stock (see Ordering files)
- `python3 hardware/gen/gen_symbols.py` rebuilds `hardware/lib/phased_array.kicad_sym` (PE44820, AD8318, TRF37D73, the two filters, the printed line)

All three schematics pass the netlist comparison with no mismatches and KiCad's ERC with no violations.

Design points worth knowing:

- Two SPI buses. SPI1 drives the synthesizer and SPI2 the phase shifters, so the synthesizer's lines stay quiet while the beam is steered. The STM32F0's SPI can send the PE44820's 13-bit, LSB-first word directly.
- The synthesizer is held off and its output muted by pull-downs until firmware enables it.
- The synthesizer's MUXOUT pin goes to a test pad (TP1) for probing the PLL, not to the microcontroller. The ADF4351 has no register readback, and lock-detect reaches the microcontroller on its own LD pin.
- A 0 Ω link selects between the synthesizer and an SMA at the divider input, so the array can also be driven from the VNA.
- Both boards have a BOOT button for the STM32F072's built-in USB bootloader, as well as the SWD header.
- The phase shifter coupon is at address 4 and plugs into header J6 on the array board, which shares the phase shifter bus. J6 and the coupon's J5 have the same pin order (1 +3V3, 2 GND, 3 SI, 4 CLK, 5 LE), so the cable between them is straight, pin 1 to pin 1.
- The supply ends of the two 49.9 Ω pull-ups on the ADF4351's outputs (R18, R19) are the RF ground of its output stage. They share one node with its own 10 pF and 100 nF (C50, C51) beside the resistors.
- Each LP5907 regulator has under 10 µF in total on its output, the data sheet's maximum.
- The stepper's supply bead (FB2) is a 2 A part (BLM18PG121SN1D). The other beads are 200 mA parts and carry at most 145 mA.
- The Wilkinson coupon is the full 1:4 divider with five SMAs.

**Cost.** For two array boards, two detector boards and two coupon sets, at JLCPCB's prices on 2026-12-14 (`fab.py`, below):

| Item | Cost |
|---|---|
| Parts | $303 |
| Extended-part fees, $3 per part type per order | $84 as one order, $117 as three |
| PCBs, assembly setup, through-hole soldering, shipping | not quoted |

Ten PE44820s are $214 of the parts total (the part went from $19.40 to $21.37 in two days). JLCPCB also charges for a minimum quantity of some small parts, which this total leaves out. With fabrication and shipping the order is likely $500 to $650, well above the earlier $350 estimate. This is not a quote. `bom.py`'s own summary uses the older database snapshot for everything but the PE44820, and comes to $307.

## Layout

| Board | Size | File |
|---|---|---|
| Array | 250 × 110 mm | `hardware/array_board/array_board.kicad_pcb` |
| Detector | 90 × 80 mm | `hardware/detector_board/detector_board.kicad_pcb` |
| Coupons | 80 × 120 mm, three strips on V-cuts | `hardware/coupons/coupons.kicad_pcb` |

All three have 3 mm corner radii. The mounting holes sit 4 mm in from each edge.

Each board carries its name and revision (REV A) on the back silkscreen, the component side. The coupon panel labels each strip, so the coupons stay identifiable after they're snapped apart. The text and the revision letter are set in `finish.py` (`REV`, `LABELS`). Bump `REV` for each board change sent to fabrication, then rerun `finish.py`.

The coupon panel is a separate JLCPCB order. Its single phase shifter is measured on the VNA in all 512 states to build the PE44820 lookup table at 2.45 GHz, and gives the chip's return loss there. Copper on every layer stops 0.5 mm short of each V-cut line (JLCPCB asks for 0.4 mm), so each strip has its own ground and the blade cuts only laminate.

Layer use is the same on all three:

| Layer | Use |
|---|---|
| F.Cu (L1) | Patches only |
| In1.Cu (L2) | Ground and routed signals; cleared for 5 mm around each patch |
| In2.Cu (L3) | Solid ground: the patches' ground and the microstrips' reference |
| B.Cu (L4) | Every part, the RF microstrips, routing and a ground pour |

All parts are on the back, so JLCPCB assembles one side, and nothing but the patches is on the radiating face.

**RF path on the array board.** The RF path is drawn by the layout script, not the autorouter, so it comes out the same on every run:

- Patches sit on a 61.2 mm pitch. Each has two vias:
  - **Feed via:** carries the signal up from the phase shifter's microstrip on L4. The input resistance rises from zero at the patch centre to a few hundred ohms at the edge, so the feed sits off centre where it is about 50 Ω: 7.5 mm, from the HFSS tuning.
  - **Shorting via:** ties the patch centre to the L3 ground. The PE44820 needs no DC-blocking capacitors only if its RF ports sit at 0 V; without a DC path the patch and the shifter's RF1 port would float and could collect static when the board is handled. The centre line is the voltage null of the TM10 mode, so the short carries almost no RF current and leaves the antenna unchanged. The HFSS model includes it to confirm that.
- The divider is a two-stage corporate Wilkinson. Each of the four paths from the divider input to a patch is the mirror image of the others, so all four are the same length.
- The arms are 0.17 mm, 70.7 Ω lines with the 100 Ω resistor across their ends; everything else is 0.36 mm, 50 Ω.
- Lines narrow to 0.25 mm for the last millimetre into fine-pitch pins.
- The ground pour keeps 0.8 mm clear of every microstrip, through a custom rule in the `.kicad_dru` file.

**Everything else.**

- **Routing:** the layout scripts draw the copper where position matters, and Freerouting routes the rest on B.Cu and In1.Cu, with In2.Cu reserved as solid ground. Fixed copper, the same on every run: the RF path; the loop filter; a capacitor standing at every supply pin, with its track and ground via (`Layout.pin_cap`); the regulators' input and output capacitors; everything within about 10 mm of the ADF4351 (below); the +3V3 bus to the four phase shifters and the +5 V run to the RF regulator, both on In1.Cu; and the stepper's supply from its capacitors to J5. Signal tracks are 0.2 mm and power tracks 0.5 mm, narrowing only for the last millimetre into a pin.
- **Ground:** every ground pad has a via beside it, per your preference, with two exceptions. On packages with an exposed pad (the PE44820, ADF4351, AD8318 and LNA), ground pins are tied straight into the exposed pad and use its via array. On the STM32s, ground pins drop to a via under the body, which leaves the outside of the pin row free for the decoupling capacitors.
- **Finishing pass:** `finish.py` closes any connection the autorouter leaves: first a straight or L-shaped track or an inner-layer detour, then, if those don't fit, a grid router (0.1 mm, B.Cu and In1.Cu with vias) between the two copper islands, holding the board clearance and the patch keepouts and tidied to 0/45/90° runs. It joins existing tracks at shared ends, never puts a via in a pad, removes duplicate tracks and dangling vias, then refills the pours and runs DRC with the schematic check. It also removes stubs the router leaves hanging. On the current boards the router closed every connection itself, so this pass only tidied up.
- **Pours:** they connect solidly, with no thermal reliefs, and are stitched on a 4 mm grid.
- **Patches:** no via goes through a patch other than its own feed and short. The patch footprint keeps In1.Cu clear 5 mm around the patch, and B.Cu clear of tracks 1 mm around it, except for a 0.6 mm slot that admits only the feed line. B.Cu is behind the In2.Cu ground, so this keeps supply and logic away from the RF feed rather than out of the patch's fields.
- **Silkscreen:** `silk.py`, run by `finish.py`, places every reference designator beside its part where it clears pads, other silkscreen and the board edge. It places the most constrained references first, at 1 mm text, or 0.8 mm as a fallback (one reference on the array board; JLCPCB's stated minimum for legible text is 1 mm). Two references on the array board, C26 and C29 beside the ADF4351, have no room and are hidden. `finish.py` also puts the input limit beside the detector board's J3. The SMA footprint's outline stops short of its ground pins.

**Regenerating.** Each board has a script, run with KiCad's own Python:

```bash
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 hardware/gen/layout_array.py
```

- `layout_detector.py` and `layout_coupons.py` regenerate the other two boards. Adding `--no-route` stops after placement and the fixed RF copper. `layout_array.py` gives Freerouting three rounds, each starting from the last one's result (`--rounds N` changes that); the current array board is the result of three.
- Each script overwrites its board. To change the layout, edit the script, or finish the board by hand in KiCad and stop using the script.
- Shared code is in `layout_common.py`. `gen_footprints.py` makes the patch, net-tie, filter and SMA footprints, and `gen_models.py` the three STEP models KiCad's library lacks.
- After a layout run, `finish.py <board>` does the finishing pass and the pour refill. To refill and check by hand:

```bash
/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli pcb drc --refill-zones --save-board --schematic-parity hardware/array_board/array_board.kicad_pcb
```

**Hand-placed synthesizer parts.** The autorouter cannot get a capacitor to a 0.5 mm pitch pin without shutting in the pins beside it, so `layout_array.py` places and wires everything around the ADF4351 pin by pin:

- **Supply pins:** VP, AVDD, DVDD, SDVDD and the two VVCO pins each have a capacitor about 1 mm away: 100 nF first at the charge-pump and digital pins, 10 pF first at the analog and VCO pins, with the other capacitor of the pair beside or behind it.
- **Reference:** REFIN runs straight up from its pin to the DC block, then the series resistor and the oscillator, away from the other pins' tracks.
- **Control pins:** the four SPI pins run straight out to staggered 0.5 mm vias; LD, PDBRF and MUXOUT each step aside to a via. All continue on In1.Cu.
- **Bias pins:** VREF, VCOM, RSET and TEMP fan out to their parts on a 1 mm pitch.
- **Loop filter:** after the flip to the back, CPout and VTUNE are on opposite sides of the chip, so the charge-pump net crosses under it on In1.Cu, between the two rows of exposed-pad vias and shielded by In2.Cu.
- **Outputs:** A+ drops to the filter chain. A− is terminated beside the chip. The pull-ups' supply ends meet at one bypassed node, fed across the A− line by a short link on In1.Cu.

**3D models.** Every component has a STEP model, so KiCad's 3D viewer and a STEP export show the assembled board. KiCad's library has most of them. Where it lacks the exact one:

| Part | Model used |
|---|---|
| AD8318 (LFCSP-16), ADF4351 (LFCSP-32), PE44820 (QFN-32), TRF37D73 (WSON-8) | KiCad model of the same body and pin pitch; only the hidden exposed pad differs in size |
| Abracon ASE oscillator, 3.2 × 2.5 mm | KiCad's 3225 four-pad crystal model, same body |
| BWSMA-KE-Z001 SMA | KiCad's Amphenol 132134-11 model: the same four-leg vertical jack on the same 5.08 mm square |
| HRO TYPE-C-31-M-12 USB-C, Johanson 2450LP14B100, Sunlord SLFB18 | Simple box models from the datasheet outlines, made by `gen_models.py` into `hardware/lib/phased_array.3dshapes/` |

Patches, net ties, test pads and mounting holes are copper or holes, not parts, so they have no model. `render.sh` writes 3D top and bottom views (`*_3d_top.png`, `*_3d_bottom.png`) next to the copper plots.

![The three boards, component side](docs/layout/boards_3d.png)

**Patch dimensions** come from HFSS: 36.7 × 28.22 mm (matched at 2.410 GHz), with the feed 7.5 mm from centre (`gen_footprints.py`, and `PATCH_L` and `FEED` in `layout_array.py` and `layout_detector.py`).

**Wilkinson arms:** `ARM = 18.85` (arm tops 18.10 mm above each junction) and `ARM_GAP = 0.75` in `layout_array.py` and `layout_coupons.py` are the ADS Momentum design. Change both together and rerun.

**Part changes made for layout:**

- **SMAs:** the vertical through-hole BAT Wireless BWSMA-KE-Z001 (C496549, $0.40, 139k in stock). JLCPCB's edge-launch SMAs cost $7–9.
- **Detector band-pass filter:** the Sunlord SLFB18-2R450G-07TF, because Murata's datasheet for its part has no package drawing.

## Ordering files

`python3 hardware/gen/fab.py` prepares an order. For each board it runs KiCad's DRC with the schematic comparison and stops if the board isn't clean. It then writes three files into `hardware/fab/<board>/`:

| File | Contents |
|---|---|
| `<board>_gerbers.zip` | Gerbers for the four copper layers, both masks, pastes and silkscreens, and the outline, plus Excellon drill files for plated and unplated holes. The settings are the ones in JLCPCB's KiCad guide: Protel file extensions, solder mask subtracted from the silkscreen, zones checked, drills in millimetres with decimal format and an absolute origin. |
| `<board>_bom.csv` | Comment, Designator, Footprint, LCSC Part #. Parts marked do-not-fit (R25, R7) are left out. |
| `<board>_cpl.csv` | Designator, Mid X, Mid Y, Layer, Rotation for every fitted part. |

It checks its own output: the Gerber set is complete, the number of drill hits equals the board's vias plus pad holes, and the BOM and the placement file list exactly the same parts.

**Stock.** It then looks up every part number in JLCPCB's parts search and writes `hardware/fab/stock.csv`: stock, library type and price against the quantity needed (two of each board by default; `--qty N` changes it). On 2026-12-14 every part was in stock at three times the need or more. The tightest are the AD8318 (179 in stock for 2), the Johanson filter (183 for 4), the ADF4351 (199 for 2) and the PE44820 (298 for 10). Run it again on the day of the order: `python3 hardware/gen/fab.py --stock-only`.

**Two things to check on JLCPCB's site before confirming an order:**

- **Gerber viewer:** the outline is closed, the patches are on the top layer and everything else on the bottom, and, on the coupon panel, the two V-cut lines show in the outline layer.
- **Parts placement preview:** pin 1 of every chip, and the direction of the LEDs, the USB protection chip, the regulators, the oscillator and the connectors. JLCPCB's library holds some parts at a different zero rotation from KiCad's footprints, and the offset belongs to the library part rather than the package. The placement file corrects for that with `ROTATION` in `fab.py`. The table started from the Fabrication Toolkit plugin that JLCPCB's KiCad guide recommends and was then checked part by part against JLCPCB's placement preview for all three boards on 2026-12-15. Eight entries were wrong or missing and are fixed: the PE44820 (half a turn out), the ADF4351, the USB protection chip, the SWD header and the coupon header (a quarter turn each), the 5-pin stepper connector (half a turn, which would have reversed the motor plug), and on the detector board the AD8318 and the TRF37D73 LNA (a quarter turn each). All three boards have now been through the preview with the corrected file, and every polarized part shows with pin 1 where KiCad has it. If a part is ever wrong there, add it to `ROTATION` and regenerate rather than turning it by hand in the viewer.

**Order settings**, with the option names on JLCPCB's quote form as read on 2026-12-15. Anything not listed stays at its default.

| Setting | Value |
|---|---|
| Base Material, Layers | FR-4, 4 |
| Dimensions | filled in from the Gerbers: 250 × 110 mm (array), 90 × 80 mm (detector), 80 × 120 mm (coupons) |
| PCB Qty | 5 (the minimum) |
| Different Design, Delivery Format | 1 and Single PCB for the array and detector boards. **3** for the coupon panel, which sets **Panel by Customer** |
| PCB Thickness | 1.6 mm |
| Material Type | FR4 TG135 (the default) |
| Outer / Inner Copper Weight | 1 oz / 0.5 oz |
| Specify Stackup | **Yes**, then **JLC04161H-7628**. This fixes the 0.2104 mm prepreg the 50 Ω and 70.7 Ω line widths and the patch were designed on. No extra charge |
| Impedance Control | No requirement. The widths already come from JLCPCB's calculator for this stackup; the ±10 % option is for boards that supply an impedance table and want it tested |
| Via Covering | Plugged (the form's default for 4 layers; "Tented" is greyed out) |
| Min via hole size/diameter | 0.3mm/(0.4/0.45mm), the default. The smallest via on all three boards is a 0.3 mm hole in a 0.5 mm pad |
| Surface Finish | your choice: HASL is free, ENIG added $19.80 on the array board |
| PCB Remark (coupon panel) | "Panel by customer. V-cut along the two horizontal lines that cross the outline layer, 20 mm and 49 mm from the top edge." |

The quote for five bare array boards with these settings was $42.00 before shipping ($25 engineering fee, $17 boards).

**Via holes.** An earlier version of these boards had 0.25 mm via holes under the chips. On the form that selects the next "min via hole size" option, which added $18.82, forced a material upgrade ($3.99) and a 4-wire Kelvin test ($18.36): $41 more on the array board alone. All via holes are now 0.3 mm or larger. No copper moved.

**Assembly settings.** As set on the form for all three boards on 2026-12-15:

| Setting | Value |
|---|---|
| PCBA Type | Economic (the form offers it for the array board) |
| Assembly Side | **Bottom Side** (every part is on the back) |
| PCBA Qty | 2 |
| Tooling holes | Added by JLCPCB |
| Confirm Parts Placement | **Yes** |

**Quotes (2026-12-15).** JLCPCB's final quote page for each board, with the settings above, HASL, five bare boards and two assembled, before shipping and duties. Nothing was added to the cart.

| Board | PCB | Assembly | of which parts | Total |
|---|---|---|---|---|
| Array board | $42.00 | $301.59 | $228.60 | **$343.59** |
| Detector board | $8.00 | $97.41 | $41.39 | **$105.41** |
| Coupon panel | $64.08 | $86.64 | $50.56 | **$150.72** |
| All three | | | | **$599.72** |

The coupon panel costs more than its size suggests because it holds three different designs. Declaring that on the form ("Different Design" 3, which also forces "Panel by Customer") adds a $33.08 panel charge to the PCB and $16.48 to the assembly; with one design declared the bare panel was $31.00. Its PCB Remark carries the V-cut note from the table above.

![JLCPCB quote for the array board](docs/fab/array_board_quote.png)

![JLCPCB quote for the detector board](docs/fab/detector_board_quote.png)

![JLCPCB quote for the coupon panel](docs/fab/coupons_quote.png)

Not decided here: surface finish (ENIG is flatter for the 0.5 mm pitch chips, HASL is cheaper), board colour, and whether JLCPCB hand-solders the through-hole parts (SMAs, JST headers, pin headers) or you do. The script does not upload or order anything.

## Design review (2026-12-14)

A pin-by-pin check of the three schematics against the data sheets, and a check of the layouts against JLCPCB's published limits, found the following. All of it is fixed in the files here unless it says otherwise.

| Found | Effect | Fix |
|---|---|---|
| The Johanson low-pass filter's lands were 0.15 mm long. The data sheet's mounting drawing gives 0.55 mm; 0.15 mm is how far the part's own terminals reach in from its edge. | The terminals (0.25–0.40 mm from the centre line) overlapped the lands (0.125–0.275 mm) by 0.025 mm. Both filters are in the only RF path, so an open joint means no RF. | Lands are now 0.25 × 0.55 mm at ±0.40 mm (`gen_footprints.py`) |
| Decoupling capacitors sat in rows, not at the pins | 4–35 mm of routed track from a supply pin to its nearest capacitor | Every supply pin has its capacitor 1.1–1.7 mm away on fixed copper (table below) |
| The autorouter never received the net class widths | Power nets were routed at 0.2 mm instead of the Power class's 0.5 mm | The export to the router now runs in a fresh process, which reads the classes; power nets are 0.5 mm |
| Array J6 and coupon J5 had opposite pin orders, and the note said they matched | A straight cable would have put the bus clock on ground and +3V3 on LE | J6 now has the coupon's order |
| No bypass at the supply end of the ADF4351 output pull-ups | The output's RF return ran 35 mm to the nearest capacitor, along the VCO supply | C50 (10 pF) and C51 (100 nF) added at R18 and R19 |
| The LNA's wideband noise reached the detector | About 4 dB less measurement range than stated | Second band-pass filter FL2 (see Detector range) |
| The LNA can overdrive the AD8318 from J3 | Possible damage above about −7 dBm at J3 | Silkscreen limit of −10 dBm at J3 |
| FB2 (stepper supply) was a 200 mA bead carrying about 180 mA | A bead near its rated current loses most of its impedance | 2 A bead |
| Each LP5907 had 11–17 µF on its output; the data sheet's maximum is 10 µF | Outside what TI characterises | C5 and C8 (array) and C7 (detector) are 1 µF, C21 is 4.7 µF; C3 at the RF regulator's input is 4.7 µF |
| White status LED with 330 Ω from 3.3 V | 0.6–2 mA: dim on a high-Vf part | R5 is 100 Ω on both boards |
| The stepper's capacitors were 35 mm from its connector | | Bead and capacitors sit beside J5 on a fixed track |
| Ground pours crossed the coupon panel's V-cut lines | JLCPCB wants copper 0.4 mm back from a V-cut | Keepouts 0.5 mm either side of each line |
| Detector's exposed pads had one via (AD8318) or none (LNA) | Ground inductance at 2.4 GHz | 2 × 2 vias under the AD8318, two under the LNA |
| A ground link between two pads of the SWD header could cross a routed track | A short, caught by DRC | Ground links now check routed tracks |

**Routed copper from each supply pin to its nearest capacitor:**

| Pin | Before | After |
|---|---|---|
| ADF4351 VVCO (pins 16, 17) | 35 mm | 1.1 and 2.4 mm to the 10 pF, 2.1 and 3.4 mm to the 100 nF |
| ADF4351 AVDD, VP, SDVDD | 24–30 mm | 1.1–1.2 mm |
| ADF4351 DVDD | 7 mm | 1.2 mm |
| STM32 VDD and VBAT pins, both boards | 8–18 mm | 1.5 mm |
| Detector STM32 VDDA (the ADC reference) | 33.5 mm | 1.5 mm, on its own track from the bead |
| AD8318 VPSI, VPSO | 4–8 mm | 1.3–1.4 mm |
| TRF37D73 bias pin and choke | 5.9 mm | 1.7 mm and 1.0 mm |
| PE44820 VDD | 1.8–6.4 mm | 1.4 mm |
| LP5907 input and output | about 6 mm | 1.4 mm |

The ADF4351's reference input is now 1.7 mm long (it was 8.5 mm), straight from the pin to its DC block, with the series resistor and the oscillator in line behind it.

**Checked and found correct:** every pin of the ADF4351, PE44820, AD8318, TRF37D73 and both STM32s against its data sheet; the ADF4351 register values in the firmware; the PE44820 word format and addresses; the pi pad (7.06 dB); the SLFB18 and SMA land patterns; the oscillator's pad order; every JLCPCB part number against its value and package.

**Checked against JLCPCB's capabilities page (2026-12-14):** smallest via 0.5 mm with a 0.3 mm hole (limit 0.25/0.15 mm; 0.3 mm is the largest hole size the quote form treats as standard); narrowest track 0.15 mm and clearance 0.13 mm (limit 0.09 mm); silkscreen text 1.0 mm high with 0.15 mm lines (their minimum for legible text). Vias are tented.

## Open items

- Return loss of the PE44820 at 2.45 GHz, to be measured on the coupon
- The embedded element pattern of a patch inside the four-element array (the student licence's mesh limit allows only the single patch so far)
- From the design review, not changed:
  - **Stepper plug.** J5's pin order (1 blue, 2 pink, 3 yellow, 4 orange, 5 red) is the motor's wiring order, but whether the motor's keyed plug puts red on pin 5 of the JST XH footprint has not been checked against a real 28BYJ-48. If it is reversed the motor will not step, and no firmware change fixes that. Check one motor against the footprint before ordering.
  - **USB bootloader pins.** PA10 and PA15 float on both boards. They are the receive pins of two serial ports the STM32F072's bootloader also listens on, and ST's AN2606 recommends holding unused ones at a known level so noise is not taken for a serial connection. If entering the bootloader with the BOOT button proves unreliable, that is the first thing to suspect; SWD is unaffected. A 10 kΩ pull-up on each would settle it. (The AN2606 wording was read second-hand, so this is not verified.)
  - **PE44820 exposed pad.** The footprint uses KiCad's 3.6 mm pad for a 5 × 5 mm QFN-32. The data sheet's package drawing was not available as text, so the pad size is not checked against it.
  - **ADF4351 output level.** Whether the programmed +5 dBm is per pin or across the differential pair is ambiguous in the data sheet (see Loss budget). If it is differential, everything downstream is 3 dB lower. Measure at J4 on the first board.
  - **Board flatness.** The front copper is only the patches while the back is a full pour, so the 250 mm array board may bow slightly. Adding front copper around the patches would change the antenna, so it is left alone.
  - **USB inrush.** About 32 µF (array) and 21 µF (detector) sit on VBUS; the USB 2.0 limit is 10 µF. Hosts rarely enforce it.
- A 3D check of connector clearances against the motor mount and cables
- Placing the order. All three boards are quoted ($599.72 together before shipping, see Ordering files) and their placement rotations are checked in JLCPCB's preview

## Repo layout

- `docs/` — diagrams
- `scripts/block_diagram.py` — regenerates the block diagram
- `scripts/rf_budget.py` — line widths, patch starting dimensions and the loss budget
- `scripts/pll_loop.py` — ADF4351 loop filter check: crossover, phase margin, settling, spurs; writes `docs/pll/loop_filter.png`
- `sim/ltspice/adf4351_loop_filter.cir` — LTspice AC check of the loop filter impedance
- `hardware/` — KiCad projects, BOMs and the generator scripts in `hardware/gen/`
- `hardware/gen/fab.py` — writes the JLCPCB order files and checks live stock
- `hardware/fab/` — the order files for each board (Gerber zip, BOM, placement file) and the dated stock check
- `hardware/lib/` — the project's symbols, footprints (`phased_array.pretty`) and 3D models (`phased_array.3dshapes`)
- `firmware/` — STM32 firmware for both boards: build, programming and the USB command protocol are in `firmware/README.md`
- `pc/` — Python measurement software: board control, pattern cuts, beam tracking, REV calibration, phase table, plots against the model (`pc/README.md`)
- `docs/schematics/` — schematic PDFs
- `docs/layout/` — copper plots and 3D renders of each board
- `docs/fab/` — the JLCPCB quote page for each board
- `docs/setup/` — concept renders of the test setup; `scripts/test_setup_render.py` makes them
- `docs/hfss_patch_guide.md` — step-by-step HFSS guide for the patch: model, tuning, tolerance sweep, pattern export
- `docs/ads_wilkinson_guide.md` — step-by-step ADS guide for the Wilkinson stage: LineCalc, circuit model, Momentum, targets
- `docs/ads/` — ADS screenshots and native Data Display plots
- `sim/ads/build_wilk_circuit.py` — builds the Wilkinson circuit model in the ADS Python console
- `sim/ads/build_wilk_em.py` — builds the Momentum layout, substrate and pins of one stage, and the co-simulation schematic

Run either from the repo root, for example `python3 scripts/rf_budget.py`.
