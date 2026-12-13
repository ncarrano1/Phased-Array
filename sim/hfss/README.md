# HFSS scripts

Two kinds of script drive the patch model in Ansys Electronics Desktop 2025 R2 Student, which runs in the Parallels Windows VM.

## Native AEDT scripts (run from inside AEDT)

You run these yourself: **Automation > Run Script**, then pick the file. They need nothing installed.

| Script | What it does |
|---|---|
| `build_patch.py` | Builds the whole patch model in a new design (`patch_script`) and solves it |
| `sweep_fo.py` | Sweeps the feed offset fo from 6 to 9 mm, plots each value, and recommends the next fo and L |

## PyAEDT scripts (run from the Mac)

These run inside the VM but are started from the Mac, so Claude Code can run them and read the results. They attach to the AEDT session that's already open and never start or close AEDT.

```bash
sim/hfss/vm.sh sim/hfss/aedt_status.py
```

| Script | What it does |
|---|---|
| `vm.sh` | Runs a repo script in the VM with the PyAEDT environment, as the logged-in Windows user, through `prlctl exec` |
| `aedt_tools.py` | Shared helpers: attach and detach, read S11 for any variation, tuning metrics, next fo and L |
| `aedt_status.py` | Read-only: shows the project, design, variables and setups, and the S11 summary for the nominal design and each solved fo. Changes nothing |
| `smith_report.py` | Rebuilds the "Smith vs fo" report (or any swept variable) and exports it to `docs/hfss/` as a PNG |
| `aedt_messages.py` | Read-only: prints the latest AEDT messages for the design |
| `convergence.py` | Read-only: exports Setup1's adaptive convergence to `results/convergence.txt` |
| `copper.py` | Replaces the perfect conductors on the ground and patch with copper |
| `setup_lean.py` | Relaxes Setup1's convergence guards so lossy solves fit under the student mesh limit |
| `far_field.py` | Gain, directivity, efficiency, H- and E-plane cuts to CSV, and the final S11, Smith and gain plots to `docs/hfss/` |
| `tolerance.py` | Solves the 12 FR-4 corners (εr × thickness) to `results/tolerance.csv` and `docs/hfss/tolerance_s11.png`, then restores the design |
| `set_design.py` | Sets L, fo and Setup1's solution frequency, then solves |
| `check_corners.py` | Solves a trial L at a few corners, then restores the design: for testing a design centre |
| `tune_patch.py` | Tuning loop: solve, read S11, move fo so the resonance loop passes through 50 Ω, scale L so the minimum lands on 2.45 GHz, then repeat. It stops when the minimum is within 3 MHz and below −20 dB. `--dry-run` only reads and suggests; `--fo` and `--L` set the start |

**How the loop works:**
- **Feed offset:** the patch's resistance at resonance goes as sin²(π·fo/L). The loop is a circle lifted by the probe's reactance X, so it passes through 50 Ω when the peak resistance is 50 + X²/50.
- **Length:** resonance scales as 1/L.
- **Test:** on a synthetic patch shaped like the first HFSS pass, it converges in 3–4 passes.

**Safety:** every PyAEDT script first asks AEDT whether a simulation is running. If one is, `tune_patch.py` refuses to start, and `aedt_status.py` doesn't read results.

**Output:** `tune_patch.py` appends every pass to `results/tune_log.csv` and plots the S11 curves to `results/tune_s11.png`.

### One-time setup (already done on this machine)

PyAEDT is installed in its own environment, `%USERPROFILE%\pyaedt_env`, built from AEDT's bundled Python 3.10:

```bat
"C:\Program Files\ANSYS Inc\ANSYS Student\v252\AnsysEM\commonfiles\CPython\3_10\winx64\Release\python\python.exe" -m venv "%USERPROFILE%\pyaedt_env"
"%USERPROFILE%\pyaedt_env\Scripts\python.exe" -m pip install pyaedt matplotlib
```

The PyPI package is `pyaedt`, imported as `ansys.aedt.core`. Version 1.10.0 is installed; it warns that Python 3.10 is near the end of its support. `vm.sh` assumes the Parallels VM is named "Windows 11" (set `VM=...` to change it) and that the repo is under the Mac home folder, which Windows sees as `\\Mac\Home`.
