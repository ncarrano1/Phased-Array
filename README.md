# Phased-Array

A 2.4 GHz, 1×4 electronically steered patch array, taken from simulation to a fabricated board to measured patterns using low-cost test gear.

![Block diagram](docs/array_block_diagram.png)

## Architecture (preliminary)

**Array board** (4-layer FR-4, mounted on a stepper shaft)

- ADF4351 synthesizer, 2.45 GHz CW
- Fixed attenuator to set radiated power
- Printed 1:4 Wilkinson divider
- 4 × pSemi PE44820 8-bit digital phase shifters (1.4° steps) on a shared SPI bus, each with its own 4-bit address
- 4 × aperture-coupled patches at λ/2 pitch (about 61 mm)
- STM32 (F072 / G0B1 class): SPI to synthesizer and phase shifters, USB to PC, stepper control
- ULN2003 driver and header for a 28BYJ-48 stepper turntable, with a home-sensor input

**Detector board**

- Receive patch → AD8318 log detector → STM32 12-bit ADC → USB to PC

## Planned measurements

- Radiation patterns: fixed phase state, rotate the array, log received power against angle
- Beam tracking: rotate the array while steering the beam to stay on the detector
- REV (rotating element electric field vector) calibration using power-only measurements
- Coupons on the same panel: single phase shifter, Wilkinson divider, through line

## Status

Architecture definition.

**Phase shifter choice.** The PE44820 replaced the MACOM MAPS-011019 on cost (about $13 against about $140 each). Its nominal band is 1.7–2.2 GHz; 2.45 GHz operation relies on the narrowband optimization in pSemi Application Note 45, which uses the OPT pin as a ninth bit and a per-frequency lookup table. The plan is to build that table from measured states on the single-shifter coupon.

- Supply 2.3–5.5 V, no negative rail needed (VSS_EXT tied to ground)
- 3.3 V logic compatible; 13-bit serial word (9-bit phase word + 4-bit address)
- Insertion loss about 6–7 dB
- Not in the JLCPCB catalog, so it needs their global sourcing service

**Open items:** insertion loss and phase error at 2.45 GHz from pSemi's S-parameter files, USB power budget, stackup and patch design in HFSS, JLCPCB quote.

## Repo layout

- `docs/` — diagrams
- `scripts/` — Python scripts that generate them (`python3 scripts/block_diagram.py` from the repo root)
