# ADS guide: the 2.41 GHz Wilkinson divider

A step-by-step walk-through for designing the array board's Wilkinson stage in Keysight ADS, from line widths to an EM simulation of the real copper. It ends with the numbers the layout needs.

Menu names are from ADS 2025–2027. If one has moved, right-click menus and the toolbar usually offer the same command, and **Help > Search** finds anything by name.

Plan on an afternoon: about an hour for the line widths and circuit model (parts 1–4), and the rest for Momentum (parts 5–8).

## What you're designing

The board splits one input four ways with two stages of the same Wilkinson. The first stage feeds the two second stages through 50 Ω lines, and each second stage feeds two phase shifters. Designing one stage covers all three.

One stage as it is on the board now, viewed from the copper side, with the junction at the origin. Measured from the routed board, `hardware/array_board`:

```
   output 1 (50 Ω, 0.36 mm) ←────────┐ ▭▭ ┌────────→ output 2 (50 Ω)     y = Lv = 16.45 mm
                                     │ R  │                               (100 Ω 0402 across the arm tops)
                                     │    │
                       70.7 Ω arm →  │    │  ← 70.7 Ω arm (0.17 mm)
                       (0.17 mm)     │    │     arms 1.5 mm apart, centre to centre
                                     │    │
                                      ╲  ╱    ← 45° mitres, 0.4 mm on each leg
                                       ──     ← y = 0: junction, 0.35 mm out to each side
                                       │
                                       │  input (50 Ω, 0.36 mm)
```

**Exact geometry** (mm, junction at (0, 0), y toward the resistor):

| Piece | Width | Path |
|---|---|---|
| Input line | 0.36 | (0, −5) → (0, 0) |
| Left arm | 0.17 | (0, 0) → (−0.35, 0) → (−0.75, 0.4) → (−0.75, Lv) |
| Right arm | 0.17 | (0, 0) → (0.35, 0) → (0.75, 0.4) → (0.75, Lv) |
| Left output | 0.36 | (−0.75, Lv) → (−6, Lv) |
| Right output | 0.36 | (0.75, Lv) → (6, Lv) |
| Resistor pads (0402) | 0.54 × 0.64 rectangles | centred at (±0.51, Lv) |

- **Lv** is the height of the arm tops above the junction, the one number you're designing. It was 16.45 mm on the board before this guide was worked through, from a closed-form quarter wave at 2.45 GHz. **Result:** the circuit model gave 17.5 mm and Momentum 18.10 mm, which is now on the board (README, "Wilkinson divider (ADS)").
- **Arm length:** each arm's centreline is Lv + 0.52 mm long, counting the short horizontal piece and the mitre.
- **Line widths:** 0.17 mm and 0.36 mm are closed-form estimates. Part 2 checks them.
- **Outputs:** on the board the outputs run sideways about 22 mm to the phase shifters. 6 mm is enough for the simulation.

**Stackup:** the lines are on L4 (bottom copper, 1 oz, 0.035 mm) over the L3 ground plane, separated by 0.2104 mm of 7628 prepreg at εr 4.4, with solder mask on top. L3 is solid under the whole divider.

**Targets at 2.41 GHz,** holding over 2.38–2.44 GHz (the patch's band):

| Quantity | Target |
|---|---|
| Input match S11 | below −20 dB |
| Output match S22, S33 | below −20 dB |
| Isolation S32 | below −20 dB |
| Transmission S21, S31 | −3 dB minus line loss (expect about −3.3 dB), within 0.1 dB of each other |
| Output phase difference | within 1° |

## Part 1: workspace

1. Start ADS. In the main window, **File > New > Workspace**. Name it `wilkinson_2g41` (ADS adds `_wrk`). Put it on the VM's own disk, for example `C:\Users\<you>\ADS\`, not in the repo through the Parallels shared folder: ADS's OpenAccess database locks files and can fail on a network share, which showed up as a "duplicate reference … ads_standard_layers" error when choosing the technology. Copy the results and plots into the repo afterwards. Click **Next**.
2. Keep the default library. On the technology page choose **Standard ADS Layers, 0.0001 millimeter layout resolution**. Click **Finish**. If ADS doesn't ask here, it asks the first time you place an MSUB or open a layout; choose the same thing there, once.
3. The main window now shows the workspace tree. Everything below goes into this workspace.

## Part 2: line widths in LineCalc

1. LineCalc lives in the **schematic** window's Tools menu, not the main window's. **File > New > Schematic** (name it `wilk_circuit`; Part 3 uses it), then **Tools > LineCalc > Start LineCalc**. If you place and set up the MSUB from Part 3 first, and select an MLIN before starting LineCalc, it opens with that substrate already filled in.
2. Set **Component Type** to **MLIN** (microstrip line).
3. **Substrate parameters** (left panel):

| Parameter | Value | Meaning |
|---|---|---|
| Er | 4.4 | 7628 prepreg permittivity (JLCPCB's figure) |
| Mur | 1 | |
| H | 0.2104 mm | Prepreg thickness, L4 to L3 |
| Hu | 1e+33 mm | No cover above |
| T | 0.035 mm | 1 oz copper |
| Cond | 5.8E7 | Copper |
| TanD | 0.02 | Assumed, as in the HFSS model |
| Rough | 0 mm | |

4. **Component parameters:** Freq **2.41 GHz**.
5. **50 Ω line:** under Electrical set Z0 = **50 Ohm** and E_Eff = **90 deg**, then click **Synthesize** (the up arrow). Write down W and L. Expect about 0.37 mm and 17.4 mm (εeff 3.19). Nick's run: [W 0.372 mm, L 17.41 mm](ads/linecalc_50ohm.png).
6. **70.7 Ω line:** set Z0 = **70.71 Ohm** and synthesize again. Expect about 0.18 mm wide and 18.0 mm long for 90° (εeff 2.97). Nick's run: [W 0.182 mm, L 18.05 mm](ads/linecalc_70ohm.png). The 35 µm copper is a sixth of the 0.21 mm dielectric, so it lowers εeff noticeably; that's why these come out longer than thin-copper formulas give.
7. **Check against JLCPCB:** open JLCPCB's online impedance calculator and set Rigid, 4 layers, 1.6 mm, inner copper 0.5 oz, outer copper 1 oz, unit mm. Add two rows: 50 Ω and 70.71 Ω, each **Single Ended (Non coplanar)**, Signal Layer **L4**, Top Ref **L3**, Bottom Ref **/**. (L1 over L2 gives the same answer; the stackup is symmetric. The board's lines are on L4.) Click **Calculate**, then use the arrows on the results tab bar to find **JLC04161H-7628**, the standard one with 0.2104 mm (8.28 mil) 7628 prepreg between L4 and L3. The tabs ending in A or B are special stackups with thicker prepreg (7628A stacks a 1080 ply on top, 0.29 mm in all) and give much wider lines. Its calculator models solder mask over the line, which LineCalc doesn't, so its widths should come out a little narrower.
   - **Result:** [0.3586 mm and 0.1638 mm](ads/jlcpcb_impedance_7628.webp). With LineCalc's 0.372 and 0.182 that brackets the board's 0.36 and 0.17, all within 0.02 mm, so the board keeps its widths and the rest of this guide uses 0.36 and 0.17: simulate what gets built.
   - **Which to use:** JLCPCB builds to their calculator. If the two disagree by more than about 0.02 mm, use JLCPCB's widths below and tell me.
   - **The limit:** if 70.7 Ω comes out narrower than 0.09 mm, stop and tell me. JLCPCB can't make it.

## Part 3: circuit model of one stage

This is a fast schematic model to find roughly the right arm length before the EM simulation.

**Shortcut:** [`sim/ads/build_wilk_circuit.py`](../sim/ads/build_wilk_circuit.py) builds this whole schematic as cell `wilk_circuit_py`, with every wire placed by ADS's own DesignBuilder, and prints OK or FAIL for each connection. In ADS open **Tools > Python Console** and run `%run "\\Mac\Home\projects\Phased-Array\sim\ads\build_wilk_circuit.py"`. Then enable tuning on Larm (step 6) and go to Part 4. The steps below build the same thing by hand.

1. **File > New > Schematic.** Name the cell `wilk_circuit`.
2. **Variables:** from the **Data Items** palette (the drop-down above the palette on the left), place a **VAR** block. Double-click it and add:

| Name | Value |
|---|---|
| W50 | 0.36 |
| W70 | 0.17 |
| Larm | 18.0 |

   Leave the values unitless; units go in the components.
3. **Substrate:** from the **TLines-Microstrip** palette place an **MSUB**. Set the same values as Part 2: H 0.2104 mm, Er 4.4, Mur 1, Cond 5.8E7, Hu 1e+33 mm, T 0.035 mm, TanD 0.02, Rough 0 mm. Every microstrip component uses it automatically (its name, `MSub1`, is their default).
4. **Components,** all from TLines-Microstrip unless noted. Place each, then double-click it to set its values:
   - **Input:** **Term** (from the **Simulation-S_Param** palette), Num 1, Z 50 Ohm → **MLIN** W = `W50 mm`, L = 5 mm.
   - **Junction:** **MTEE_ADS**, with W1 = `W70 mm`, W2 = `W70 mm`, W3 = `W50 mm`. Pin 3 is the stem: connect the input line there.
   - **Arms:** from pins 1 and 2 of the tee, one **MLIN** each, W = `W70 mm`, L = `Larm mm`.
   - **Resistor:** from the **Lumped-Components** palette, an **R** of 100 Ohm, between the far ends of the two arms.
   - **Outputs:** from each arm's far end, an **MLIN** W = `W50 mm`, L = 6 mm, then a **Term** (Num 2 and Num 3, Z 50 Ohm).
   - **Grounds:** each Term's bottom pin to a **GROUND** symbol (toolbar).
   - **Wires:** **Insert > Wire**, or press W, then click from pin to pin. A red pin dot means it isn't connected.
5. **Simulation:** from **Simulation-S_Param** place an **S_P** controller: Start **2.2 GHz**, Stop **2.6 GHz**, Step **1 MHz**.
6. **Make Larm tunable:** double-click the VAR block, select `Larm`, click **Tune/Opt/Stat/DOE Setup**, and on the Tuning tab choose **Enabled**.

This model ignores the mitred corners and the resistor pads. It gets Larm close; Momentum (Part 6) finds the real value.

## Part 4: simulate, plot, tune

1. **Simulate > Simulate** (F7). A Data Display window opens when it finishes.
2. **Plot the targets.** In the Data Display, choose **Rectangular Plot** from the palette, click in the page, and add traces. Type each equation with **Advanced...** if it isn't in the list:
   - `dB(S(1,1))`, `dB(S(2,2))`, `dB(S(3,2))` on one plot: match and isolation.
   - `dB(S(2,1))`, `dB(S(3,1))` on a second plot: split.
   - `phase(S(2,1)/S(3,1))` on a third: phase balance in degrees. Use the ratio rather than subtracting two phases, which can wrap by 360°. By symmetry this is 0 in the circuit model; it matters in Momentum.
   - **Sanity check before tuning:** S21 and S31 should both be near −3.1 dB. If one output is far below −3 dB, that arm isn't connected: an unconnected arm acts as an open quarter-wave stub, shorting its output, and the result is S11 ≈ −6 dB, S21 ≈ −3.5 dB and the other output near −45 dB.
3. **Markers:** **Marker > New**, then click a trace. Drag the marker to 2.41 GHz, or double-click it and type the frequency.
4. **Tune:** **Simulate > Tuning**. A slider appears for Larm. Move it until the S11 and isolation dips centre on 2.41 GHz. Click **Update Schematic** to keep the value.

Expect Larm near 18 mm. Write it down, then convert it to the layout's arm height: **Lv ≈ Larm − 0.5 mm**, so about 17.5 mm, against 16.45 mm on the board now.

## Part 5: Momentum layout of the real copper

Now draw the stage exactly as the board has it, so the EM simulation sees the mitres, the pads and the coupling between the arms.

**Scripted route:** [`sim/ads/build_wilk_em.py`](../sim/ads/build_wilk_em.py) does Part 5 and the substrate and pins of Part 6. From **Tools > Python Console**:

| Command (prefix `%run "\\Mac\Home\projects\Phased-Array\sim\ads\build_wilk_em.py"`) | Does |
|---|---|
| *(no argument)* | Layout `wilk_em` at Lv = 17.50 mm (the circuit model's 18.02 mm arm), substrate `jlc_L4`, pins P1–P5 |
| `17.3` | Redraws the copper at that Lv, keeping the EM setup and port settings |
| `mask` | Also builds `jlc_L4_mask` for the solder-mask run |
| `cosim` | Builds the Part 7 co-simulation schematic `wilk_cosim`, once the EM model and symbol exist |

The copper is drawn as KiCad has it: each track segment with round ends. By hand, then, only these are left: Part 6's **Port Editor** (make P5 the reference of P4, calibration None) and **EM setup** (choose substrate `jlc_L4`), and Part 7, step 1 (Create EM Model and Symbol). The ADS 2027 Python API can read an EM setup but not create one.

1. **File > New > Layout.** Name the cell `wilk_em`.
2. **Draw with paths.** **Insert > Path.** In the options bar set the **width**, then type each point's coordinates into the coordinate entry field (the x/y boxes in the toolbar, or **Insert > Coordinate Entry**). Press Enter after each point, and double-click or press Esc to end a path. Use the table in "What you're designing" with **Lv = 16.45** to start.
   - Draw all five paths on layer **cond** (the default conductor layer of the Standard ADS Layers technology).
   - Overlapping copper on the same layer is merged when Momentum meshes, so the junction's overlaps are fine.
3. **Resistor pads:** **Insert > Rectangle**, two of them, 0.54 mm wide (x) and 0.64 mm tall (y), centred at (−0.51, Lv) and (0.51, Lv). Enter corners at (−0.78, Lv−0.32) to (−0.24, Lv+0.32), and (0.24, Lv−0.32) to (0.78, Lv+0.32).
4. **Make Lv easy to change.** Moving the arm tops later means editing four path points and the pads. The simplest way is to select everything above y = 1 (drag a box) and **Edit > Move** by the change in Lv. Write down each Lv you try.

## Part 6: substrate, ports and EM setup

### Substrate

1. **EM > Substrate** (or the substrate icon). Choose **New Substrate**, starting from the default template.
2. Build this stack, from top to bottom. Click a layer in the drawing to edit it:

| Layer | Setting |
|---|---|
| Top | **Open boundary** (air) |
| Conductor layer **cond** | Material **Copper**, thickness **35 µm**. If offered, model it as a thick conductor: the 0.17 mm line's impedance depends on it |
| Dielectric | Name `FR4_7628`, thickness **0.2104 mm**, Er **4.4**, TanD **0.02** |
| Bottom | **Closed boundary**, perfect conductor: this is the L3 ground plane |

3. Save it as `jlc_L4.subst`.
4. **Solder mask (second run):** add a dielectric layer above the conductor, 0.02 mm thick, Er 3.8, TanD 0.025. Those values are typical for LPI mask, not JLCPCB's published figures. Run once without mask and once with, and compare.

### Ports

1. **Insert > Pin.** Put pin **P1** on the end of the input line at (0, −5), **P2** on the end of the left output at (−6, Lv), and **P3** on the right output at (6, Lv). Click exactly on the end edge of each line.
2. **The resistor port:** put pin **P4** on the inner edge of the left pad, at (−0.24, Lv), and **P5** on the inner edge of the right pad, at (0.24, Lv).
3. **EM > Port Editor.**
   - P1, P2, P3: type **Single**, calibration **TML** (the default for edge ports), reference impedance 50 Ω.
   - P4: add **P5 as its reference pin** (in the Port Editor, drag P5 onto P4's "Gnd" or reference row), so P4 becomes a single port between the two pads. Set its calibration to **None** (an internal port). The 100 Ω resistor gets connected across it in Part 7.

### EM setup

1. **EM > Simulation Setup.**
2. **Simulator:** **Momentum Microwave**, or Momentum RF if Microwave isn't licensed. Microwave is more accurate for coupled lines.
3. **Frequency plan:** **Adaptive**, 2.2 to 2.6 GHz. Add a **Single** point at 2.41 GHz.
4. **Mesh:** keep the defaults, but make sure **Edge mesh** is on and **Cells/Wavelength** is at least 30. The thin arms and the 1.33 mm gap between them need edge mesh.
5. **Simulate.** It takes a minute or two.

## Part 7: add the resistor (co-simulation)

1. In the EM Setup window choose **Model/Symbol** and check **Create EM Model and Symbol** (or **EM > Component > Create EM Model and Symbol**). This makes `wilk_em` a component you can place in a schematic.
2. **File > New > Schematic,** named `wilk_cosim`. Place the `wilk_em` component: it's in the **Component Library** under your workspace, or drag `wilk_em` from the workspace tree.
3. Connect:
   - **Pins 1, 2, 3:** a Term each (50 Ω, Num 1, 2, 3) with grounds.
   - **Port 4:** a **100 Ω R** across its two terminals (+ and −). Don't ground it.
4. Add an **S_P** controller (2.2–2.6 GHz, 1 MHz). **Simulate.**
5. Make the same plots as Part 4.

## Part 8: tune Lv, then check the result

1. **Where the dips land:** if S11 and isolation centre away from 2.41 GHz, move the arm tops (Part 5, step 4) by ΔLv ≈ Lv × (f_dip − 2.41) / 2.41, re-run Momentum, and re-run the co-simulation. Two or three rounds should do.
2. **Check every target** in the table at the top, at 2.41 GHz and at the band edges, 2.38 and 2.44 GHz.
3. **If isolation won't get below −20 dB** while S11 does, the arm coupling or the resistor pads are the cause. Tell me before changing the arm spacing: the 1.5 mm spacing is set by the 0402 resistor across the arm tops.
4. **Optional: the full 1:4.** Copy `wilk_em` three times in a new layout, joined by the board's 50 Ω lines. That shows stage-to-stage interaction and the amplitude and phase balance across all four outputs. One stage is the essential result; the full divider is extra.

## What to send me

- **Line widths** (Part 2): LineCalc and JLCPCB's, for 50 Ω and 70.7 Ω.
- **Final Lv**, from Momentum, and whether solder mask was included.
- **Results at 2.41 GHz and at 2.38 and 2.44 GHz:** S11, S22, S32, S21, S31, and the output phase difference.
- **Plots:** the Data Display pages with markers, exported as images (**File > Export** in the Data Display, or screenshots). These go in the README as native ADS plots.

I'll put the widths and Lv into `layout_common.py`, `layout_array.py` and `layout_coupons.py`, regenerate the boards, and add the results to the README.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| "MSub1 not found" or a component shows red text | No MSUB in that schematic, or it was renamed. Every schematic with microstrip parts needs its own MSUB |
| Dips nowhere near 2.4 GHz | Units: check the MLIN lengths say `mm`, and the VAR values have no units of their own |
| Momentum says a pin isn't on an edge | Zoom in and place the pin exactly on the end edge of the path. Snap to vertices (**Options > Preferences > Grid/Snap**) helps |
| Momentum result has 5 ports instead of 4 | P5 wasn't set as P4's reference in the Port Editor |
| Isolation good in the circuit model but poor in Momentum | Expected to some degree: coupling between the arms and the pad capacitance. Retune Lv in Momentum first |
| S21 much below −3.5 dB | Loss tangent or conductor settings: check TanD 0.02 and copper conductivity, not a lossy default |
