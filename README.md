# Phased-Array

A 2.4 GHz, 1×4 electronically steered patch array, taken from simulation to a fabricated board to measured patterns using low-cost test gear.

![Block diagram](docs/array_block_diagram.png)

## Architecture (preliminary)

**Array board** (4-layer FR-4, mounted on a stepper shaft)

- ADF4351 synthesizer, 2.45 GHz CW
- Fixed attenuator to set radiated power
- Printed 1:4 Wilkinson divider
- 4 × MACOM MAPS-011019 6-bit digital phase shifters (5.625° steps), SPI daisy-chained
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

Architecture definition. Open items: confirm MAPS-011019 supply and logic levels, price and stock, USB power budget, stackup and patch design in HFSS.

## Repo layout

- `docs/` — diagrams
- `scripts/` — Python scripts that generate them (`python3 scripts/block_diagram.py` from the repo root)
