# -*- coding: utf-8 -*-
"""
Sweep the patch feed offset fo, plot every value, and recommend fo and L.

Run inside Ansys Electronics Desktop with the patch design active (the one build_patch.py made):
    Automation tab > Run Script (or Tools > Run Script), and pick this file.

What it does:
  1. Sets the parametric setup Tune_fo to fo = FO_START..FO_STOP in FO_STEP (creates it if missing)
     and solves it. L and everything else stay at their present values.
  2. Makes two reports with one curve per fo: "S11 vs fo" (dB) and "Smith vs fo".
  3. Exports the S11 curves to fo_sweep_s11.csv next to the project file, and writes a summary
     to the Message Manager: for each fo, the deepest S11 and its frequency, and S11 at 2.45 GHz.
  4. Recommends the fo with the deepest minimum (the best-coupled feed) and the L that would
     move that minimum to 2.45 GHz: L_new = L x f_min / 2.45 GHz.

It changes no design variable: set fo and L yourself (HFSS > Design Properties) and run Setup1.
Works with the IronPython and CPython script engines.
"""
import os
import re

try:
    import csv
except ImportError:   # a trimmed IronPython library: split on commas outside quotes instead
    csv = None

import ScriptEnv

FO_START, FO_STOP, FO_STEP = 6.0, 9.0, 0.5   # mm
TARGET_GHZ = 2.45
SETUP = "Tune_fo"

ScriptEnv.Initialize("Ansoft.ElectronicsDesktop")
oDesktop.RestoreWindow()
oProject = oDesktop.GetActiveProject()
oDesign = oProject.GetActiveDesign()
DESIGN = oDesign.GetName()


def msg(text, level=0):
    oDesktop.AddMessage(oProject.GetName(), DESIGN, level, "sweep_fo: " + text)


def mm(value):
    """'28.4mm' -> 28.4"""
    return float(re.match(r"\s*([-+0-9.eE]+)", value).group(1))


if "fo" not in [v for v in oDesign.GetVariables()]:
    raise Exception("design '%s' has no variable fo: activate the patch design first" % DESIGN)

# ------------------------------------------------------------------ parametric setup
data = "LIN %gmm %gmm %gmm" % (FO_START, FO_STOP, FO_STEP)
setup = [
    "NAME:" + SETUP, "IsEnabled:=", True,
    ["NAME:ProdOptiSetupDataV2", "SaveFields:=", False, "CopyMesh:=", False, "SolveWithCopiedMeshOnly:=", True],
    ["NAME:StartingPoint"], "Sim. Setups:=", ["Setup1"],
    ["NAME:Sweeps", ["NAME:SweepDefinition", "Variable:=", "fo", "Data:=", data,
                     "OffsetF1:=", False, "Synchronize:=", 0]],
    ["NAME:Sweep Operations"], ["NAME:Goals"]]
oOpt = oDesign.GetModule("Optimetrics")
fo_values = []
v = FO_START
while v <= FO_STOP + 1e-9:
    fo_values.append(round(v, 4))
    v += FO_STEP
msg("solving fo = %s (%d variations; each takes about as long as one Setup1 run)" % (data, len(fo_values)))


def set_fo(value):
    oDesign.ChangeProperty(["NAME:AllTabs", ["NAME:LocalVariableTab", ["NAME:PropServers", "LocalVariables"],
                                             ["NAME:ChangedProps", ["NAME:fo", "Value:=", value]]]])


# Parametric setups are solved through the Optimetrics module (oDesign.Analyze only takes solution
# setups). If that fails on this licence or version, step fo by hand: HFSS keeps a solution per value
# of fo either way, so the reports below show every curve.
solved = False
try:
    if SETUP in list(oOpt.GetSetupNames()):
        oOpt.EditSetup(SETUP, setup)
    else:
        oOpt.InsertSetup("OptiParametric", setup)
    oProject.Save()
    oOpt.SolveSetup(SETUP)
    solved = True
except Exception as e:
    msg("parametric solve not available (%s); stepping fo through Setup1 instead" % e, 1)

if not solved:
    fo_saved = oDesign.GetVariableValue("fo")
    try:
        for value in fo_values:
            msg("fo = %gmm" % value)
            set_fo("%gmm" % value)
            oDesign.Analyze("Setup1")
    finally:
        set_fo(fo_saved)     # put fo back as it was
    oProject.Save()

# ------------------------------------------------------------------ reports
oRep = oDesign.GetModule("ReportSetup")
existing = list(oRep.GetAllReportNames())
for name in ("S11 vs fo", "Smith vs fo"):
    if name in existing:
        oRep.DeleteReports([name])
oRep.CreateReport("S11 vs fo", "Modal Solution Data", "Rectangular Plot", "Setup1 : Sweep",
                  ["Domain:=", "Sweep"], ["Freq:=", ["All"], "fo:=", ["All"]],
                  ["X Component:=", "Freq", "Y Component:=", ["dB(S(P1,P1))"]])
oRep.CreateReport("Smith vs fo", "Modal Solution Data", "Smith Chart", "Setup1 : Sweep",
                  ["Domain:=", "Sweep"], ["Freq:=", ["All"], "fo:=", ["All"]],
                  ["Polar Component:=", ["S(P1,P1)"]])

# ------------------------------------------------------------------ export and summary
csv_path = os.path.join(oProject.GetPath(), "fo_sweep_s11.csv")
oRep.ExportToFile("S11 vs fo", csv_path)


def read_curves(path):
    """HFSS CSV: first column frequency, then one column per fo with "fo='6.5mm'" in its header."""
    with open(path) as f:
        if csv:
            rows = [r for r in csv.reader(f) if r]     # headers hold commas inside quotes: S(P1,P1)
        else:
            rows = [[c.strip('"') for c in re.findall(r'"[^"]*"|[^,]+', ln.strip())] for ln in f if ln.strip()]
    header = [h.strip() for h in rows[0]]
    scale = 1e-3 if "[MHz]" in header[0] else 1.0
    fos = []
    for h in header[1:]:
        m = re.search(r"fo='([-+0-9.eE]+)\s*mm'", h)
        fos.append(float(m.group(1)) if m else None)
    freqs, cols = [], [[] for _ in fos]
    for r in rows[1:]:
        vals = [float(v) for v in r]
        freqs.append(vals[0] * scale)
        for i in range(len(fos)):
            cols[i].append(vals[i + 1])
    return freqs, [(fo, col) for fo, col in zip(fos, cols) if fo is not None]


freqs, curves = read_curves(csv_path)
if len(curves) < len(fo_values):
    msg("only %d of %d fo values have results; the summary below covers those" % (len(curves), len(fo_values)), 1)
if not curves:
    raise Exception("no fo curves in %s: check the Message Manager for solve errors" % csv_path)
L = mm(oDesign.GetVariableValue("L"))
rows = []
for fo, s11 in sorted(curves):
    i = min(range(len(s11)), key=lambda k: s11[k])
    j = min(range(len(freqs)), key=lambda k: abs(freqs[k] - TARGET_GHZ))
    rows.append((fo, s11[i], freqs[i], s11[j]))
    msg("fo = %4.1f mm: deepest S11 %6.2f dB at %.3f GHz; S11 at %.2f GHz %6.2f dB"
        % (fo, s11[i], freqs[i], TARGET_GHZ, s11[j]))

best = min(rows, key=lambda r: r[1])
fo_best, s_best, f_best = best[0], best[1], best[2]
L_new = L * f_best / TARGET_GHZ
edge = fo_best in (min(r[0] for r in rows), max(r[0] for r in rows))
msg("best coupling: fo = %.1f mm (%.1f dB at %.3f GHz). Next: set fo = %.1f mm and L = %.2f mm "
    "(now %.2f mm), then run Setup1." % (fo_best, s_best, f_best, fo_best, L_new, L))
if edge:
    msg("the best fo is at the end of the sweep range: widen FO_START/FO_STOP and run again", 1)
msg("curves exported to %s; reports 'S11 vs fo' and 'Smith vs fo' are under Results" % csv_path)
