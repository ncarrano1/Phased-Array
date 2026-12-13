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

## Status

Phase shifter questions resolved, stackup chosen, loss budget written, schematics drawn for both boards and the coupons, BOM costed. Layout is next, and it needs the patch dimensions from HFSS and the divider dimensions from ADS.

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

Line widths on L4 over L3, from `scripts/rf_budget.py` (closed-form, no solder mask):

| Line | Width | εeff | Quarter wave | Loss |
|---|---|---|---|---|
| 50 Ω | 0.36 mm | 3.33 | 16.8 mm | 1.5 dB per 100 mm |
| 70.7 Ω | 0.17 mm | 3.17 | 17.2 mm | 1.9 dB per 100 mm |

Solder mask lowers the impedance by 1 to 2 Ω. Confirm the final widths in ADS LineCalc and JLCPCB's impedance calculator.

Patch starting point for HFSS, with the patch on L1 and ground on L3:

- Substrate height 1.29 mm, series-combined εr 4.57
- W 36.7 mm, L 28.4 mm
- Estimated bandwidth for VSWR 2: about 2.4% (58 MHz)
- Estimated radiation efficiency: about 37%, assuming tan δ = 0.02
- εr anywhere from 4.2 to 4.7 moves resonance by about 140 MHz, more than twice the bandwidth, so the tolerance sweep matters
- The 2.0 mm version of the same stackup (JLC04201H-7628, core 1.465 mm) is worth one HFSS run for comparison

## Loss budget

From the synthesizer pin to one antenna port, without the attenuator:

| Item | Loss | Basis |
|---|---|---|
| Two harmonic low-pass filters | 1.0 dB | Datasheet maximum, 0.5 dB each |
| 1:4 split | 6.0 dB | Exact |
| Wilkinson arms, 2 × 17.2 mm of 70.7 Ω | 0.65 dB | Calculated |
| Wilkinson junctions and resistors | 0.3 dB | Assumed |
| PE44820, mean over states | 7.0 dB | AN45 Fig. 6 |
| 50 Ω microstrip, 150 mm | 2.3 dB | Calculated, length assumed |
| Feed via and patch mismatch | 0.3 dB | Assumed |
| **Total** | **17.6 dB** | |

The target is −13 dBm into the four antennas together, which is −19 dBm per port. With the ADF4351 at its +5 dBm setting that leaves 6.4 dB for the attenuator. A **7 dB** pi pad (130 Ω shunt, 45.3 Ω series, 130 Ω shunt, in 0402) gives −13.6 dBm.

- +5 dBm is the synthesizer's highest setting, so no firmware setting can raise radiated power above the design value.
- The −13 dBm target assumes 12 dBi of gain. With FR-4 patch efficiency near 37% the realized gain is likely closer to 8 dBi, so the pad can come down once HFSS gives a gain figure.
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

The AD8318 holds ±1 dB down to −60 dBm. With about −47 dBm at the beam peak at 2.5 m, the detector alone would measure only about 13 dB of the pattern, which barely reaches the first sidelobe. A Murata LFB182G45SG9B740 band-pass filter (C86154) and a TI TRF37D73 gain block (C2151367, 19.5 dB, 3.3 V) ahead of the AD8318 raise that to about 30 dB. The microcontroller can power the LNA down to read the detector floor. The AD8318 needs 4.5–5.5 V at 68 mA, so it runs from filtered USB 5 V.

The detector is broadband, so it also sees Wi-Fi and Bluetooth. Firmware should take the median of many samples per point, and the 2.4 GHz Wi-Fi at the test site should be off during a run.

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
- `python3 hardware/gen/gen_symbols.py` rebuilds `hardware/lib/phased_array.kicad_sym` (PE44820, AD8318, TRF37D73, the two filters, the printed line)

All three schematics pass the netlist comparison with no mismatches and KiCad's ERC with no violations.

Design points worth knowing:

- Two SPI buses. SPI1 drives the synthesizer and SPI2 the phase shifters, so the synthesizer's lines stay quiet while the beam is steered. The STM32F0's SPI can send the PE44820's 13-bit, LSB-first word directly.
- The synthesizer is held off and its output muted by pull-downs until firmware enables it.
- A 0 Ω link selects between the synthesizer and an SMA at the divider input, so the array can also be driven from the VNA.
- Both boards have a BOOT button for the STM32F072's built-in USB bootloader, as well as the SWD header.
- The phase shifter coupon is at address 4 and plugs into header J6 on the array board, which shares the phase shifter bus.
- The Wilkinson coupon is the full 1:4 divider with five SMAs.

**Cost.** For two array boards, two detector boards and two coupon sets, from the JLCPCB database snapshot of 2026-11-24 (PE44820 from jlcpcb.com on 2026-12-12):

| Item | Cost |
|---|---|
| Parts | $286 |
| Extended-part fees, $3 per part type per order | $84 as one order, $117 as three |
| PCBs, assembly setup, through-hole soldering, shipping | not quoted |

Ten PE44820s are $194 of the parts total. With fabrication and shipping the order is likely $500 to $600, well above the earlier $350 estimate. This is not a quote.

## Open items

- Return loss of the PE44820 at 2.45 GHz, to be measured on the coupon
- Patch design and tolerance sweep in HFSS; divider in ADS
- Footprints still to draw: both filters, the patch and the printed divider. The SMA footprint has to be checked against the JLCPCB connector, and the band-pass filter's pin order against Murata's drawing.
- Loop filter values are calculated (50 kHz, 50°), not yet checked in ADIsimPLL
- PCB layout and a JLCPCB quote

## Repo layout

- `docs/` — diagrams
- `scripts/block_diagram.py` — regenerates the block diagram
- `scripts/rf_budget.py` — line widths, patch starting dimensions and the loss budget
- `hardware/` — KiCad projects, the symbol library, BOMs and the generator scripts in `hardware/gen/`
- `docs/schematics/` — schematic PDFs

Run either from the repo root, for example `python3 scripts/rf_budget.py`.
