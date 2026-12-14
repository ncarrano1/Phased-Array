# Firmware

Firmware for the array board and the detector board. Both use the same STM32F072C8T6 and show up on the Mac as a USB serial port (`/dev/cu.usbmodem*`). No crystal is needed: the 48 MHz internal oscillator is trimmed to the host's USB frames.

The code is self-contained: register definitions, startup, a small USB CDC driver and a command parser are all in `common/`. It needs only `arm-none-eabi-gcc`, with no ST HAL, CMSIS or C library.

| Folder | Contents |
|---|---|
| `common/` | Startup, clock and GPIO helpers, USB CDC (virtual COM port), command parser |
| `array/` | ADF4351 synthesizer, PE44820 phase shifters, 28BYJ-48 stepper, array command set |
| `detector/` | AD8318 readings through the ADC, LNA power-down, detector command set |

## Build and program

```bash
make -C firmware
```

This writes `firmware/build/array.bin` and `firmware/build/detector.bin`.

Program over USB with no extra hardware. Hold the BOOT button while plugging the board in, or send `DFU` to a board that is already running, then:

```bash
make -C firmware dfu-array
```

Or program over the SWD header with an ST-Link:

```bash
make -C firmware flash-array
```

Use `dfu-detector` and `flash-detector` for the detector board.

## Command protocol

- **Lines:** one command per line, ended by LF or CR. Words are separated by spaces, and case doesn't matter.
- **Replies:** every command gets exactly one reply line, which starts with `OK` (followed by any values) or `ERR` (followed by a reason).
- **Speed:** the port speed setting is ignored.
- **Blocking moves:** a move or homing command replies only when the motion is finished, so the PC can take a reading as soon as the reply arrives.

The motor is unpowered between moves. Add a short settling delay on the PC for the board to stop swaying.

### Both boards

| Command | Reply | Notes |
|---|---|---|
| `*IDN?` | `OK PHASED-ARRAY ARRAY REV-A FW-0.1.0 SN-<id>` | `ARRAY` or `DETECTOR`. The serial number is the chip's unique ID, so the PC can tell the two ports apart |
| `HELP` | `OK <command list>` | |
| `RESET` | `OK` | Then restarts |
| `DFU` | `OK` | Then restarts into ST's USB DFU bootloader for programming |
| `LED ON\|OFF\|AUTO` | `OK` | Status LED. `AUTO` is described under each board |
| `STATUS?` | `OK KEY=value ...` | Everything at once |

### Array board

| Command | Reply | Notes |
|---|---|---|
| `FREQ <MHz>` | `OK <MHz>` | 35–4400 MHz in 1 MHz steps. Whole multiples of 25 MHz (such as 2450) use integer-N mode, which has the lowest spurs |
| `FREQ?` | `OK <MHz>` | |
| `PWR <0-3>` | `OK` | ADF4351 output −4, −1, +2, +5 dBm. The loss budget assumes 3 (+5 dBm) |
| `RF ON\|OFF` | `OK` | Synthesizer output. Off at power-up; output stays muted until the PLL locks |
| `RF?`, `LOCK?` | `OK 0\|1` | |
| `PS <ch> <state>` | `OK` | One phase shifter. Channel 0–3 is element ANT1–ANT4 (U6–U9), channel 4 is the coupon on J6. State 0–511 is the 9-bit word D0–D7 plus OPT |
| `PS ALL <s0> <s1> <s2> <s3>` | `OK` | All four elements |
| `PS?` | `OK s0 s1 s2 s3 s4` | Last state written to each channel |
| `HOME` | `OK <deg>` | Seeks the home sensor, then sets the angle (see below) |
| `ZERO` | `OK 0.000` | Declares the present position 0° (boresight), for use without a home sensor |
| `MOVE <deg>` | `OK <deg>` | Absolute move, with millidegree input. Replies with the actual angle, which is a whole number of half-steps (0.088°). Refused before `HOME` or `ZERO`, or outside ±95° |
| `STEP <n>` | `OK <deg>` | Relative move in half-steps. Before homing, limited to ±512 per command, for nudging the array by hand |
| `POS?` | `OK <deg> <half-steps> <homed 0\|1>` | |
| `HOMESW?` | `OK 0\|1` | Home sensor state, for checking the wiring |
| `SPEED <n>`, `SPEED?` | `OK` | Top speed, 50–1000 half-steps/s (default 600, about 53°/s). Moves ramp up from 150 |
| `HOLD ON\|OFF` | `OK` | Keeps the coils powered between moves. Off by default (saves about 200 mA and motor noise) |
| `LIMITS?` | `OK -95.000 95.000` | |

LED in `AUTO`:
- Steady when RF is on and locked.
- Fast blink when RF is on but unlocked.
- A short blink every 2 s when RF is off.

### Detector board

| Command | Reply | Notes |
|---|---|---|
| `READ [n]` | `OK <mean mV> <std dev mV> <n>` | Averages n ADC readings of the AD8318 output (default 256, up to 65535, about 21 µs each). The voltage is referenced to the chip's factory-calibrated internal reference, so it doesn't depend on the 3.3 V rail |
| `TEMP? [n]` | `OK <mV>` | AD8318 temperature output |
| `VDDA?` | `OK <mV>` | Analog supply, measured |
| `LNA ON\|OFF`, `LNA?` | `OK` | `OFF` powers the TRF37D73 down, for reading the noise floor |

LED in `AUTO`:
- A blink on each reading.
- Otherwise a short blink every 2 s.

The AD8318 output falls about 25 mV per dB of input. The PC converts millivolts to dBm with a calibration curve. Firmware only reports volts, so a recalibration never needs a reflash.

## Settings in the source

| Setting | File | Default |
|---|---|---|
| Travel limit | `array/main.c`, `LIMIT_MDEG` | ±95° |
| Angle at which the home sensor trips | `array/main.c`, `HOME_MDEG` | −100° (just past the negative end of travel) |
| Home sensor active level | `array/stepper.c`, `HOME_ACTIVE_LEVEL` | Low (open-collector sensor pulling HOME down) |
| Half-steps per output turn | `array/stepper.h` | 4075.77 (64 × 63.684 gear ratio) |
| Reference and PFD frequency | `array/adf4351.c` | 25 MHz |

`HOME` approaches the sensor from the positive side, so the trip point repeats. It moves toward negative angles until the sensor trips, searching up to 220°. If the sensor is already active, it first backs off toward positive angles.

The motor's positive direction is whichever way the step sequence turns it. After the first `HOME`, check it with `MOVE 30`. If the array turns the wrong way, swap the coil order or negate the direction in `stepper.c`, so that positive angles match the pattern convention.

## Not tested on hardware

The boards don't exist yet. The images build with no warnings. A host-side test compiled the drivers against stubbed pins and checked these:

- **ADF4351:** the 32-bit words at 2450 MHz are R5–R0 = `0x00580005`, `0x008C843C`, `0x006004B3`, `0x18004FC2`, `0x080080C9`, `0x00310000`. With RF off, R4 is `0x008C841C`. Fractional frequencies and the output divider were also checked.
- **PE44820:** the 13-bit words, including the address bits, are correct.
- **Angles and parsing:** angle conversion, number parsing and number formatting are correct.

Still to confirm on the bench:

- **USB:** enumeration on macOS. The boards appear as `/dev/cu.usbmodem*`, with no driver needed.
- **Synthesizer:** lock at 2410 MHz, the measurement frequency, which is fractional-N (N = 96.4), and at 2450 MHz, which is integer-N. The loop filter is checked for both in `scripts/pll_loop.py`. Read `LOCK?`, and look at the spectrum through the coupon or test SMA with the VNA.
- **Stepper:** motor direction and the home sensor polarity.
- **Detector:** ADC readings against a known input level, which is the detector calibration.
