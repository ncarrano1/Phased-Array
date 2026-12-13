# PC software

Python control and measurement software for the array and detector boards. It finds both boards on USB, runs the measurements, saves each run as a CSV with its settings, and plots measured patterns over the model.

Run everything from this folder. Real boards need pyserial; everything else needs only numpy, scipy and matplotlib:

```bash
pip3 install pyserial
```

Add `--sim` to any command to run it against simulated boards. They speak the same command protocol as the firmware and have hidden element errors, so every procedure can be rehearsed before the hardware arrives. Simulated runs write to `sim_out/`, never to `data/` or `cal/`.

```bash
python3 -m phased_array --sim rev
```

## Commands

| Command | What it does |
|---|---|
| `ports` | Lists serial ports that look like the boards (`/dev/cu.usbmodem*`) |
| `status` | Identifies both boards, shows their state and which calibrations are loaded |
| `home` / `zero` | Homes the turntable on its sensor, or calls the present position boresight |
| `steer <deg>` | Turns RF on and points the beam |
| `cut --steer 30` | Pattern cut: fixed beam, array rotated −90° to +90° in 2° steps (`--start`, `--stop`, `--step`) |
| `track` | Beam tracking: at each angle from −60° to +60°, power with the beam steered at the detector and with a fixed broadside beam |
| `rev` | REV calibration at boresight. Writes `cal/element_cal.json`, which every later `steer`, `cut` and `track` uses |
| `coupon <folder>` | Steps the coupon's phase shifter through all 512 states. At each one, save the VNA's 2-port data as `<folder>/state_NNN.s2p` |
| `lut-build <folder>` | Turns those files into the phase table, `cal/phase_table.csv` |
| `detcal` | Fits the detector's mV-to-dBm line from readings at known input levels (`--csv` takes `dbm,mv` pairs instead) |
| `plot <csv>...` | Replots saved measurements |
| `model <deg>` | Prints the ideal steering phases for an angle |

Each measurement writes `data/<time>_<kind>.csv` and a PNG next to it. The CSV's first line is a JSON comment holding everything needed to reproduce the plot: configuration, board IDs, phase-shifter states, phase table and calibrations used, and the model's expected element weights.

## Order of work on the bench

1. **`status`.** Both boards answer, and the synthesizer locks.
   - **Frequency:** measure one patch's S11 with the VNA and set `freq_mhz` in `config.json` to its match. The HFSS design matches at 2410 MHz, the default; FR-4 variation can move a real board by tens of MHz.
2. **`coupon data/coupon_sweep`, then `lut-build data/coupon_sweep`.** This builds the phase table at the measurement frequency, `freq_mhz` in `config.json`, from the coupon (AN45 method). Without it, an ideal 1.40625° table is used.
3. **`detcal`.** This gives absolute dBm. Patterns are normalized, so they don't need it.
4. **`home`, or `zero` with the array facing the detector.** Set the turntable reference.
5. **`cut --steer 30`.** Check the sign: the peak should be near +30°. If it's near −30°, set `"angle_sign": -1` in `config.json`.
6. **`rev`.** This measures each element's phase and amplitude error. Run it with the detector at boresight, 2–3 m away.
7. **`cut` at several steering angles, then `track`.** These are the results.

## The model

`model.py` computes the far field of the four elements at 61.2 mm pitch. The plotted "model" curve uses what the array actually applied, rather than ideal steering:
- the phase-shifter states chosen,
- their measured phase and loss from the phase table,
- the element errors REV found.

The ideal curve is drawn dashed for comparison. The element pattern is a cos θ stand-in until the HFSS embedded element pattern exists. Then set `element_pattern_path` in `config.json` to a CSV of angle (deg) and gain (dB).

## Calibration methods

- **REV (rotating element electric vector, Mano and Katagi).**
  - **Procedure:** each element's phase is stepped through 360° in 16 steps while the others stay fixed, and the detector power is recorded.
  - **Classic fit:** the power follows P(d) = |E₀|² |1 − r + r e^{jd}|², where r is that element's share of the total field. A cosine fit gives r. Of the two roots, the one where the element is the smaller part of the total is taken.
  - **Loss correction:** the PE44820's loss changes by about 1.3 dB across states, so the stepped element's amplitude isn't constant. The fit therefore uses each step's gain from the phase table, refined by least squares. In simulation this cut the phase error from about 1° to below 0.1°.
- **Phase table (AN45).**
  - **Data:** S21 at the measurement frequency for all 512 states, relative to state 0.
  - **Lookup:** for each wanted phase, the state with the closest measured phase is used.

## Tests

```bash
python3 -m pytest -q
```

The 9 tests run against the simulated boards and check these:
- **Steering:** the steering math is right.
- **Quantization:** phase-table quantization matches theory.
- **REV:** it recovers hidden element errors to within 0.5° and 0.1 dB.
- **Cuts:** they peak where the model says.
- **Angle sign:** a wrong `angle_sign` shows up as a mirrored peak.
- **Tracking:** it beats a fixed beam off boresight.
- **Touchstone import:** the phase table builds correctly from Touchstone files.
- **Errors:** error replies raise exceptions.
- **Detector fit:** the detector calibration fit is exact.

## Not yet done

- **Real hardware:** not tested yet; pyserial isn't installed on this machine.
- **VNA:** not automated. The coupon sweep asks you to save a trace at each of the 512 states, or waits `--dwell` seconds per state. The LiteVNA's USB protocol could take the readings directly, but that needs the instrument to check against.
- **Simulation detector:** the simulated detector has a 30 dB range above its noise floor, as an assumption. The real range comes out of the first cut.
