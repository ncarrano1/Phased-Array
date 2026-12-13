# HFSS guide: the 2.45 GHz via-fed patch

A step-by-step walk-through for someone who hasn't used HFSS before. It builds one patch exactly as the board makes it, tunes it to 2.45 GHz and 50 Ω, runs the FR-4 tolerance sweep, and exports the numbers and pattern the layout and PC software need. Menu names are from Ansys Electronics Desktop (AEDT) 2024–2026. If a menu has moved in your version, the right-click menus in the Project Manager tree usually offer the same command.

**Shortcut:** `sim/hfss/build_patch.py` builds the whole model, with the fixes found on the student licence, and starts the solve. Open a project, then **Automation > Run Script** (or **Tools > Run Script**), and pick the file. From the Windows VM, the repo is under the Mac's shared folder, for example `\\Mac\Home\projects\Phased-Array\sim\hfss\build_patch.py`. It adds a design called `patch_script`; then carry on from part 7 (looking at the results) and part 8 (tuning, where its `Tune_L` and `Tune_fo` parametric setups are ready to run). The manual steps below are the same model built by hand, with two differences: the script uses one substrate box with the series-combined εr of 4.57 (two boxes exceed the student mesh limit), and a 3 mm mesh limit on the patch.

Plan on an afternoon for parts 1–7, the first working model. Tuning and the tolerance sweep (parts 8–10) are mostly waiting for runs.

## What you're building

```
  z
  ^         patch (L1)                                      ← sheet, at z = h1 + h2
  |    ┌─────────────────────────┐
  |    │ prepreg 0.2104 mm  εr 4.4  │                       ← box "Prepreg"
  |    ├ ─ ─ (L2 cleared here) ─ ─┤                         (L2 is added in part 11)
  |    │ core 1.065 mm      εr 4.6  │                       ← box "Core"
  |    └────────┬──────┬─────────┘
  |   ground (L3)│ feed │ short via at the centre            ← sheet at z = 0, with a hole
  |              │ coax │                                    ← short air coax below the ground,
  |              └──────┘  ← wave port on its bottom face      ending on the air box
```

- **Coordinates:** the origin is the centre of the patch, on the ground plane (the top of L3). x is the patch width W, which is also the direction the four patches are spaced along on the board. y is the resonant length L. The feed via sits at (0, fo).
- **What's left out at first, and why:**
  - **The real feed:** on the board the feed via drops through a 1.05 mm-radius hole in L3 to a 50 Ω microstrip on L4. A short coax under the ground plane, with the same radius as that hole, stands in for the transition. It's the standard way to feed a probe patch in HFSS, and it gives the patch's own input impedance at the ground plane. The microstrip is a later refinement.
  - **L2 copper:** a sheet 0.21 mm under the patch, cleared for 5 mm around it. It's added in part 11, once the basic model works.
  - **Copper losses:** conductors start as perfect conductors, which solve faster. Part 11 switches them to real copper.
- **What's included from the start:** the shorting via at the patch centre. The board has it (it gives the phase shifter a DC path to ground), and it sits at the TM10 voltage null, so it should barely change anything. Keeping it in the model proves that.

## Part 1: new project

1. Open **Ansys Electronics Desktop Student**.
2. **File > Save As**: save it somewhere you'll keep, for example a `sim/hfss/` folder in this repo (shared into the Windows VM), as `patch_2g45.aedt`. Press **Ctrl+S** often: AEDT has no autosave you'd want to rely on.
3. **Project > Insert HFSS Design**. A design called `HFSSDesign1` appears in the Project Manager tree on the left, and an empty 3D window opens. Right-click the design name, choose **Rename**, and call it `single_patch`.
4. **HFSS > Solution Type**: choose **Modal** (labelled "Driven Modal" in older versions), with **Network Analysis**. Click OK.
5. **Modeler > Units**: choose **mm**. Click OK.

## Part 2: variables

Everything is drawn with named variables, so tuning later means changing a number, not redrawing.

### Project variables (the materials)

Material properties can only use project variables, whose names start with `$`.

1. **Project > Project Variables**, then click **Add**.
2. Add these three. Type the name, the value with units if any, and click OK after each:

| Name | Value | Meaning |
|---|---|---|
| `$er1` | `4.4` | Prepreg (7628) relative permittivity |
| `$er2` | `$er1+0.2` | Core relative permittivity, kept 0.2 above the prepreg as JLCPCB lists them |
| `$tand` | `0.02` | FR-4 loss tangent at 2.45 GHz (an assumption; datasheets give 0.015–0.025) |

### Design variables (the geometry)

1. **HFSS > Design Properties**, or right-click `single_patch` in the tree and choose **Design Properties**. Stay on the **Local Variables** tab.
2. Click **Add** for each row below. Type units with the value, as in `36.7mm`:

| Name | Value | Meaning |
|---|---|---|
| `W` | `36.7mm` | Patch width (x) |
| `L` | `28.4mm` | Patch resonant length (y), the main tuning knob |
| `fo` | `4.2mm` | Feed offset from the patch centre along y, the matching knob |
| `ts` | `1` | Thickness scale, for the tolerance sweep |
| `h1` | `0.2104mm*ts` | Prepreg thickness (L1 to L2) |
| `h2` | `1.065mm*ts` | Core thickness (L2 to L3) |
| `G` | `70mm` | Ground plane and board size, square: 15–20 mm of ground beyond the patch, close to the 61 mm each patch gets on the board. 100 mm runs past the student mesh limit |
| `pad` | `25mm` | Air around the model, about λ/5 at 2.45 GHz. λ/4 (31 mm) is the usual rule, but costs mesh the student licence doesn't have |
| `rv` | `0.2mm` | Via radius: the board's 0.4 mm drill |
| `rc` | `1.05mm` | Radius of the hole in the L3 ground around the feed via, measured on the routed board (the 0.8 mm pour clearance kept around RF nets). The coax under the ground uses the same radius so it joins the ground plane cleanly |
| `m2` | `5mm` | How far L2 is cleared beyond the patch (used in part 11) |

**Tip:** if you type a name HFSS doesn't know into any size or position box, it asks for its value and adds it as a variable.

## Part 3: materials

1. **Tools > Edit Configured Libraries > Materials**, or wait until the first box (part 4), where the material field has an **Edit** button. Either way you reach the material library window. Click **Add Material**.
2. **First material:**
   - Name: `FR4_prepreg`.
   - Relative Permittivity: `$er1`.
   - Dielectric Loss Tangent: `$tand`.
   - Click OK.
3. **Second material:** the same again, called `FR4_core`, with permittivity `$er2`.

## Part 4: geometry

### How to draw anything precisely

Use the same pattern every time:
1. **Draw a rough shape:** choose the shape from the **Draw** menu and click a few times in the 3D window.
2. **Open its properties:** a Properties window opens. If it doesn't, expand the new object in the **history tree** (the left panel under the 3D window: *Solids*, *Sheets*) and double-click its **Create...** entry.
3. **Type the exact values:** the **Command** tab holds the position and sizes, and the **Attribute** tab holds the name, material, colour and transparency. Expressions like `-W/2` are fine.

The drawing plane is chosen in the toolbar dropdown: keep it on **XY**.

Set the transparency of the boxes to about 0.7 (Attribute tab) so you can see inside.

### 4.1 Substrate

| Object | Draw | Position (x, y, z) | Sizes | Material |
|---|---|---|---|---|
| `Core` | Box | `-G/2`, `-G/2`, `0` | X `G`, Y `G`, Z `h2` | `FR4_core` |
| `Prepreg` | Box | `-G/2`, `-G/2`, `h2` | X `G`, Y `G`, Z `h1` | `FR4_prepreg` |

### 4.2 Ground plane with its hole

| Object | Draw | Position | Sizes |
|---|---|---|---|
| `GND` | Rectangle (axis Z) | `-G/2`, `-G/2`, `0` | X `G`, Y `G` |
| `Antipad` | Circle (axis Z) | Centre `0`, `fo`, `0` | Radius `rc` |

Then cut the hole:
1. Select `GND`, then Ctrl-click `Antipad` in the history tree.
2. **Modeler > Boolean > Subtract**.
3. Check that `GND` is in the left list (Blank Parts) and `Antipad` in the right list (Tool Parts).
4. Leave **Clone tool objects** unchecked, and click OK.

### 4.3 Patch

| Object | Draw | Position | Sizes |
|---|---|---|---|
| `Patch` | Rectangle (axis Z) | `-W/2`, `-L/2`, `h1+h2` | X `W`, Y `L` |

### 4.4 Feed probe, short via, coax

| Object | Draw | Centre | Radius | Height | Material |
|---|---|---|---|---|---|
| `Probe` | Cylinder (axis Z) | `0`, `fo`, `-pad` | `rv` | `pad+h1+h2` | `pec` |
| `Short` | Cylinder (axis Z) | `0`, `0`, `0` | `rv` | `h1+h2` | `pec` |
| `CoaxAir` | Cylinder (axis Z) | `0`, `fo`, `-pad` | `rc` | `pad` | `vacuum` |

The probe runs from the bottom of the coax, through the hole in the ground and both dielectrics, up to the patch. The coax is as long as the air gap (`pad`), so its bottom face can sit on the edge of the air box, where a port has to be. The length is removed again later with de-embedding.

### 4.5 Remove overlaps

HFSS won't accept two objects that partly overlap. Cut the vias out of the dielectrics and the coax, keeping the vias themselves:

1. **Substrate:** select `Core`, `Prepreg`, `Probe` and `Short`, then **Modeler > Boolean > Subtract**.
   - Blank Parts: `Core` and `Prepreg`.
   - Tool Parts: `Probe` and `Short`.
   - **Check "Clone tool objects before operation"**, so the vias aren't deleted.
   - Click OK.
2. **Coax:** do the same with Blank `CoaxAir` and Tool `Probe`, again with clone checked.

## Part 5: boundaries, port and air box

### 5.1 Conductors

1. Select `GND` and `Patch` (Ctrl-click in the tree).
2. Right-click in the 3D window and choose **Assign Boundary > Perfect E**. Call it `PerfE_metal`.

The vias are already perfect conductors through their `pec` material.

### 5.2 Coax outer wall

1. Press **F** to switch to face selection.
2. Click the curved side of `CoaxAir`. Zoom in, because it's thin. Shift+drag rotates the view and the wheel zooms.
3. Right-click and choose **Assign Boundary > Perfect E**. Call it `PerfE_coax`.
4. Press **O** to go back to object selection.

### 5.3 Air box

| Object | Draw | Position | Sizes | Material |
|---|---|---|---|---|
| `AirBox` | Box | `-G/2-pad`, `-G/2-pad`, `-pad` | X `G+2*pad`, Y `G+2*pad`, Z `2*pad+h1+h2` | `vacuum` |

1. Select `AirBox`, right-click and choose **Assign Boundary > Radiation**. Call it `Rad`.
2. Set its transparency to 0.9.

The coax's bottom face now lies on the bottom face of the air box. That's intended.

### 5.4 Wave port

1. Press **F**. Rotate the view to look from underneath, and click the bottom face of `CoaxAir`: the ring between the probe and the coax wall.
   - If clicking selects the air box face instead, press **B** to cycle through the faces stacked at that point, until the ring is highlighted.
2. Right-click and choose **Assign Excitation > Wave Port**.
3. Name it `P1` and set Modes to **1**.
   - On the integration-line page, choose **None**. A coax carries a single TEM mode, so it isn't needed.
4. On the **Post Processing** page:
   - Check **Renormalize All Modes** at **50 Ω**. An air coax of these radii is about 100 Ω (60·ln(1.05/0.2)). Renormalizing makes S11 refer to 50 Ω, so the coax's own impedance doesn't matter.
   - Check **Deembed**, and set the distance to `pad`. This moves the reference plane up the coax to the ground plane, so S11 is the patch's own input.
5. Click Finish. Press **O**.

## Part 6: solution setup

1. **HFSS > Analysis Setup > Add Solution Setup**. On the General tab:
   - Solution Frequency: **2.45 GHz**.
   - Maximum Number of Passes: **15**.
   - Maximum Delta S: **0.02**.
   - On the **Options** tab, set Maximum Refinement Per Pass to **20** %, so the mesh grows gently and stays under the student limit.
   - Click OK. It appears in the tree as `Setup1`.
2. Right-click `Setup1` and choose **Add Frequency Sweep**:
   - Sweep Type: **Interpolating**.
   - Distribution: **Linear Step**.
   - Start **2.2 GHz**, Stop **2.7 GHz**, Step **2 MHz**.
   - Click OK.

## Part 7: check, run, look

1. **HFSS > Validation Check**. Every line should get a green tick. If something fails, the Message Manager at the bottom says what; see Troubleshooting at the end.
2. **HFSS > Analyze All**. The Progress window shows the adaptive passes, and a run takes a few minutes. Afterwards, right-click `Setup1` and choose **Convergence** to check it converged before the 15-pass limit.
3. **Plot S11:**
   - **Results > Create Modal Solution Data Report > Rectangular Plot**.
   - Category **S Parameter**, Quantity **S(P1,P1)**, Function **dB**. Click **New Report**.
   - Right-click the plot and choose **Marker > Add Minimum**.
   - The minimum is the resonance. Note its frequency and depth.
4. **Plot the Smith chart:** the same menu, choosing **Smith Chart**, with Function **none**. Where the loop crosses the horizontal (real) axis is the input resistance at resonance.

Expect the first resonance within a few percent of 2.45 GHz, but probably not on it. The starting dimensions came from closed-form equations.

## Part 8: tune to 2.45 GHz and 50 Ω

Two knobs, used one at a time:

**Resonance → L.** Resonance scales inversely with length:

```
L_new = L × f_resonance / 2.45 GHz
```

For example, a resonance at 2.50 GHz with L = 28.4 mm gives L = 28.98 mm.

**Match → fo.** Read the resistance R where the Smith chart loop crosses the real axis:
- R below 50 Ω (a small loop, left of centre): move the feed outward, increasing fo.
- R above 50 Ω: move it inward, decreasing fo.

The input resistance goes roughly as sin²(π·fo/L), so:

```
fo_new = (L/π) · asin( sqrt(50/R) · sin(π·fo/L) )
```

Changing fo moves the resonance a little, so alternate L and fo two or three times.

**Scripted:** `sim/hfss/sweep_fo.py` runs the fo sweep (6–9 mm in 0.5 mm steps; edit the range at the top), plots one curve per fo, exports them to `fo_sweep_s11.csv` beside the project, and writes the deepest S11 for each fo in the Message Manager, with the fo and L to use next. It changes no variables itself.

**Doing it with a parametric sweep** (faster than editing by hand):
1. Right-click **Optimetrics** in the tree and choose **Add > Parametric**.
2. Click **Add**, choose variable `L`, then **Linear Step**: start 27.8 mm, stop 29.4 mm, step 0.4 mm. Click **Add >>**, then OK.
3. Right-click `ParametricSetup1` and choose **Analyze**.
4. In the S11 report, open the **Families** tab, set `L` to **All**, and you get one curve per length.

Do the same with `fo`, from 3 mm to 6 mm in 0.5 mm steps.

**Done when:** S11 has its minimum at 2.45 GHz (±5 MHz) and is −15 dB or deeper. Write down L, fo and the −10 dB bandwidth: the two frequencies where S11 crosses −10 dB. Expect roughly 40–60 MHz.

## Part 9: gain, efficiency and patterns

1. **Far field:** **HFSS > Radiation > Insert Far Field Setup > Infinite Sphere**.
   - Name: `Cuts`.
   - Phi: start **0**, stop **90**, step **90**.
   - Theta: start **−180**, stop **180**, step **1**.
   - This gives two cuts:
     - **Phi = 0° is the H-plane (x–z).** It's the plane the array scans in, so it's the important one.
     - **Phi = 90° is the E-plane (y–z).**
2. **Patterns:**
   - **Results > Create Far Fields Report > Rectangular Plot**.
   - Category **Gain**, Quantity **GainTotal**, Function **dB**.
   - On the Families tab, Phi: both 0deg and 90deg.
   - Click **New Report**.
3. **Antenna figures:**
   - **Results > Create Far Fields Report > Data Table**, Category **Antenna Params**.
   - Add **Peak Gain**, **Peak Directivity**, **Radiation Efficiency** and **Peak Realized Gain**.
   - In older versions, right-click `Cuts` under Radiation and choose **Compute Antenna Parameters**.
   - With FR-4 losses, expect directivity around 6–7 dBi, efficiency around 35–50%, and gain around 2–4 dBi.
4. **Export the H-plane cut for the PC software:**
   - Make a report with only the **Phi = 0deg** GainTotal trace.
   - Right-click it and choose **Export**, saving as `patch_hplane.csv`.
   - The PC software reads that file directly: set `element_pattern_path` in `pc/config.json` to it.
   - For the final model this cut should come from the four-patch array run (the embedded element pattern), but the single-patch cut is a good first stand-in.

## Part 10: FR-4 tolerance sweep

FR-4's permittivity varies from batch to batch, and the patch's bandwidth is narrow, so this is the check that matters most.

1. **Optimetrics > Add > Parametric**, with two variables:
   - `$er1`: values 4.0, 4.2, 4.4, 4.5. The core follows at +0.2, so this covers 4.2–4.7 for the core. If `$er1` doesn't appear in the list, tick **Show project variables**, or edit it by hand between runs.
   - `ts`: values 0.9, 1.0, 1.1 (±10% thickness).
   - That's 12 runs. Analyze, then plot S11 with both variables set to **All** on the Families tab.
2. Make a table of resonance frequency and −10 dB bandwidth for each combination.

**How to read it:** the synthesizer can be retuned in 1 MHz steps anywhere in the 2.400–2.4835 GHz band, so a patch that resonates at 2.43 GHz is fine: we measure at 2.43. What matters is whether every corner's resonance still falls inside the band. Tell me if some corners fall outside. The fixes are re-centring the design or moving to the 2.0 mm stackup. That second option is worth one run anyway: set `h2` to `1.465mm*ts` and see how much the bandwidth grows.

## Part 11: realism, then final numbers

Do this once the basic patch is tuned.

1. **L2 copper:** L2 is ground everywhere except a cleared area 5 mm beyond the patch edges.
   - Draw a rectangle `L2` at position `-G/2`, `-G/2`, `h2`, size `G` × `G`.
   - Draw a rectangle `L2cut` at position `-W/2-m2`, `-L/2-m2`, `h2`, size `W+2*m2` × `L+2*m2`.
   - Subtract `L2cut` from `L2`, and assign **Perfect E**.
2. **Real copper:** select the boundaries `PerfE_metal` (and the new L2 one) in the tree under **Boundaries**. Re-assign `GND`, `Patch` and `L2` as **Assign Boundary > Finite Conductivity**, with material **copper**.
3. **Re-run and retune:** analyze again and retune L if the resonance moved. Then repeat parts 9 and 10 with this model. These are the final numbers.

## What the scripted runs found

The model in this guide was tuned with the scripts in `sim/hfss/`. The results are in the README's "Patch simulation" section. Lessons that apply if you redo it by hand:

- **Final dimensions:** W 36.7 mm, L 28.22 mm, fo 7.5 mm. This gives S11 −40 dB at 2.410 GHz with copper conductors, and a 60 MHz band at −10 dB. L = 27.76 mm matches at 2.450 GHz, but the FR-4 tolerance sweep showed that centring lower keeps every permittivity corner within reach of the ISM band. The closed-form starting feed offset (4.2 mm) was far too close to the centre: the probe-fed patch needed nearly twice that.
- **The probe's inductance is real.** The 0.4 mm via through 1.28 mm of substrate adds about +j12–18 Ω. That puts the best match 10–15 MHz above the resonance peak, so tune on the S11 minimum, not on the peak of Re(Z).
- **Student mesh limit:**
  - Two dielectric boxes don't fit; one merged box (εr 4.57) does.
  - Copper conductors push the mesh up again. Use at least 3 passes, 1 converged pass and 15 % refinement per pass once the patch is roughly matched.
  - Keep the stricter minimums (5 passes, 2 converged) only for badly matched first runs, where S barely changes between passes and HFSS would otherwise stop too early.
- **Realized gain** in HFSS's far-field reports is referenced to the port's own impedance (about 100 Ω for this coax), not the 50 Ω the S-parameters are renormalized to. Use gain and S11 at 50 Ω instead.

## What to send me

- **Dimensions:** final `W`, `L`, `fo`.
- **Model choices:** the `$er1`/`$er2` you designed to, and whether part 11 was included.
- **S11:** the resonance frequency, the depth, and the −10 dB band edges. A screenshot of the plot is fine.
- **Antenna figures:** peak gain, directivity, radiation efficiency.
- **Tolerance table:** resonance and bandwidth for each corner.
- **Pattern:** `patch_hplane.csv`.

I'll put the dimensions into the footprint generator, regenerate the boards, and update the loss budget with the real gain, which may let the attenuator come down.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| Validation: "objects intersect" | A via still overlaps a dielectric or the coax. Redo the subtract in part 4.5, with clone checked |
| Validation: port error | The port face isn't on the outside of the air box, or a face of the wrong object was selected. Check the coax bottom is at z = −pad, the same as the air box bottom |
| S11 close to 0 dB everywhere | Nothing is radiating. Check that the probe touches the patch (its height is `pad+h1+h2`), that `Patch` has a boundary, and that the coax wall is assigned |
| S11 dip far from 2.45 GHz (or none in the sweep) | Usually units: check **Modeler > Units** is mm and the variables have `mm` on them. Widen the sweep to 1.5–3.5 GHz to find it |
| Not converging in 15 passes | Raise the passes to 20, or add a mesh operation on the patch: select it, then **HFSS > Mesh > Assign Mesh Operation > On Selection > Length Based**, maximum 2 mm |
| "Mesh size ... is greater than the limit for simulation in Ansys Electronics Desktop Student" | The student licence caps the mesh (a 100 mm board with 31 mm of air reached 66,713 elements). Use `G = 70mm` and `pad = 25mm`, and 20 % refinement per pass. If it's still over, merge `Core` and `Prepreg` into one 1.29 mm box with εr 4.57 (series-combined): the thin prepreg layer is the biggest element count |
| Pattern export has many columns | The report had several traces. Make a report with only the Phi = 0deg trace, then export |

## Later: the four-patch array

Once the single patch is final, a second design gives the embedded element pattern and the active match while scanning:

1. Copy the design: right-click it, then **Copy** and **Paste**.
2. Widen `G` in x to the board's 250 mm, using a separate `Gx` variable.
3. Duplicate the patch, probe, short and coax with **Edit > Duplicate > Along Line**: 4 copies, 61.2 mm apart in x, centred.
4. Give each coax its own wave port.
5. **HFSS > Fields > Edit Sources:**
   - **One element:** excite one inner port with the others at 0. The far field is then that element's embedded pattern.
   - **Steered:** give all four ports phases −k·x·sin θ. The **ActiveS** quantities then show the match at that scan angle.

I'll write that part out in the same detail when you get there.
