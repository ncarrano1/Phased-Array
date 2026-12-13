# -*- coding: utf-8 -*-
"""
Build the 2.45 GHz via-fed patch model in HFSS, ready to solve.

Run inside Ansys Electronics Desktop with a project open:
    Automation tab > Run Script (or Tools > Run Script), and pick this file.

It adds a new design to the open project (your other designs are not touched) containing:
  - one FR-4 substrate, 1.2754 mm, with the series-combined permittivity of the board's two
    layers ($er = 4.57); one box instead of two keeps the mesh under the student licence limit
  - L3 ground plane with the board's 1.05 mm-radius clearance hole around the feed
  - the patch, the feed probe 4.2 mm off centre and the shorting via at the centre
  - a short air coax under the ground with a wave port on its end, de-embedded to the ground plane
  - air box with a radiation boundary, a 3 mm mesh limit on the patch
  - Setup1 at 2.45 GHz (5-15 passes, delta S 0.02, 2 converged passes, 20 % per pass) and a
    1.5-3.5 GHz interpolating sweep
  - far-field cuts (phi = 0 is the H-plane, the array's scan plane; phi = 90 the E-plane)
  - reports: S11 in dB, S11 Smith chart, H- and E-plane gain
  - parametric setups for tuning (L, fo) and for the FR-4 tolerance sweep ($er, ts), not yet run

Then it starts the solve. Set RUN = False below to only build.

All sizes are design variables (HFSS > Design Properties), so tuning means editing a number.
Works with the IronPython and CPython script engines.
"""
import ScriptEnv

RUN = True
DESIGN = "patch_script"

# Geometry (mm) and materials. Numbers here are only used where HFSS needs plain values;
# everything drawn uses the variable names, so it follows later edits.
VARS = [
    ("W", "36.7mm", "Patch width (x), the array axis"),
    ("L", "28.4mm", "Patch resonant length (y), the resonance knob"),
    ("fo", "4.2mm", "Feed offset from the patch centre along y, the matching knob"),
    ("ts", "1", "Thickness scale, for the tolerance sweep"),
    ("h", "1.2754mm*ts", "Substrate height, L1 to L3 (0.2104 prepreg + 1.065 core)"),
    ("G", "70mm", "Ground plane size, square"),
    ("pad", "25mm", "Air around the model; also the coax length"),
    ("rv", "0.2mm", "Via radius (0.4 mm drill)"),
    ("rc", "1.05mm", "Ground clearance hole radius around the feed, as on the board"),
]
PROJECT_VARS = [
    ("$er", "4.57", "Series-combined FR-4 permittivity of the 7628 prepreg (4.4) and core (4.6)"),
    ("$tand", "0.02", "FR-4 loss tangent at 2.45 GHz (assumed)"),
]
FO, RV, RC, PAD = 4.2, 0.2, 1.05, 25.0   # for picking faces by position only

ScriptEnv.Initialize("Ansoft.ElectronicsDesktop")
oDesktop.RestoreWindow()
oProject = oDesktop.GetActiveProject()
if oProject is None:
    oProject = oDesktop.NewProject()


def msg(text, level=0):
    oDesktop.AddMessage(oProject.GetName(), DESIGN, level, "build_patch: " + text)


names = list(oProject.GetTopDesignList())
name = DESIGN
k = 2
while name in names:
    name = "%s_%d" % (DESIGN, k)
    k += 1
DESIGN = name
oProject.InsertDesign("HFSS", DESIGN, "HFSS Modal Network", "")
oDesign = oProject.SetActiveDesign(DESIGN)
try:
    oDesign.SetSolutionType("HFSS Modal Network", ["NAME:Options", "EnableAutoOpen:=", False])
except Exception:
    try:
        oDesign.SetSolutionType("DrivenModal")
    except Exception:
        pass
oEditor = oDesign.SetActiveEditor("3D Modeler")
oEditor.SetModelUnits(["NAME:Units Parameter", "Units:=", "mm", "Rescale:=", False])

# ------------------------------------------------------------------ variables
for n, v, d in PROJECT_VARS:
    prop = ["NAME:" + n, "PropType:=", "VariableProp", "UserDef:=", True, "Value:=", v, "Description:=", d]
    try:
        oProject.ChangeProperty(["NAME:AllTabs", ["NAME:ProjectVariableTab",
                                ["NAME:PropServers", "ProjectVariables"], ["NAME:NewProps", prop]]])
    except Exception:  # already there: leave its value alone
        pass

for n, v, d in VARS:
    oDesign.ChangeProperty(["NAME:AllTabs", ["NAME:LocalVariableTab",
                           ["NAME:PropServers", "LocalVariables"],
                           ["NAME:NewProps", ["NAME:" + n, "PropType:=", "VariableProp", "UserDef:=", True,
                                              "Value:=", v, "Description:=", d]]]])

# ------------------------------------------------------------------ material
oDefs = oProject.GetDefinitionManager()
mat = ["NAME:FR4_eff", "CoordinateSystemType:=", "Cartesian", "BulkOrSurfaceType:=", 1,
       ["NAME:PhysicsTypes", "set:=", ["Electromagnetic"]],
       "permittivity:=", "$er", "dielectric_loss_tangent:=", "$tand"]
if oDefs.DoesMaterialExist("FR4_eff"):
    oDefs.EditMaterial("FR4_eff", mat)
else:
    oDefs.AddMaterial(mat)


# ------------------------------------------------------------------ geometry
def attrs(name, material="vacuum", transparency=0.0, color="(143 175 143)", solve_inside=True):
    return ["NAME:Attributes", "Name:=", name, "Flags:=", "", "Color:=", color,
            "Transparency:=", transparency, "PartCoordinateSystem:=", "Global", "UDMId:=", "",
            "MaterialValue:=", '"%s"' % material, "SurfaceMaterialValue:=", '""',
            "SolveInside:=", solve_inside, "ShellElement:=", False, "ShellElementThickness:=", "0mm",
            "IsMaterialEditable:=", True, "UseMaterialAppearance:=", False, "IsLightweight:=", False]


def box(name, x, y, z, dx, dy, dz, material, transparency):
    oEditor.CreateBox(["NAME:BoxParameters", "XPosition:=", x, "YPosition:=", y, "ZPosition:=", z,
                       "XSize:=", dx, "YSize:=", dy, "ZSize:=", dz],
                      attrs(name, material, transparency))


def rect(name, x, y, z, dx, dy, color):
    oEditor.CreateRectangle(["NAME:RectangleParameters", "IsCovered:=", True, "XStart:=", x, "YStart:=", y,
                             "ZStart:=", z, "Width:=", dx, "Height:=", dy, "WhichAxis:=", "Z"],
                            attrs(name, color=color))


def circle(name, x, y, z, r):
    oEditor.CreateCircle(["NAME:CircleParameters", "IsCovered:=", True, "XCenter:=", x, "YCenter:=", y,
                          "ZCenter:=", z, "Radius:=", r, "WhichAxis:=", "Z", "NumSegments:=", "0"],
                         attrs(name))


def cylinder(name, x, y, z, r, height, material, transparency=0.0):
    oEditor.CreateCylinder(["NAME:CylinderParameters", "XCenter:=", x, "YCenter:=", y, "ZCenter:=", z,
                            "Radius:=", r, "Height:=", height, "WhichAxis:=", "Z", "NumSides:=", "0"],
                           attrs(name, material, transparency, solve_inside=(material != "pec")))


def subtract(blank, tools, keep_tools):
    oEditor.Subtract(["NAME:Selections", "Blank Parts:=", blank, "Tool Parts:=", tools],
                     ["NAME:SubtractParameters", "KeepOriginals:=", keep_tools])


box("Substrate", "-G/2", "-G/2", "0mm", "G", "G", "h", "FR4_eff", 0.7)
rect("GND", "-G/2", "-G/2", "0mm", "G", "G", "(255 128 0)")
circle("Antipad", "0mm", "fo", "0mm", "rc")
subtract("GND", "Antipad", False)
rect("Patch", "-W/2", "-L/2", "h", "W", "L", "(255 128 0)")
cylinder("Probe", "0mm", "fo", "-pad", "rv", "pad+h", "pec")
cylinder("Short", "0mm", "0mm", "0mm", "rv", "h", "pec")
cylinder("CoaxAir", "0mm", "fo", "-pad", "rc", "pad", "vacuum", 0.5)
subtract("Substrate", "Probe,Short", True)
subtract("CoaxAir", "Probe", True)
box("AirBox", "-G/2-pad", "-G/2-pad", "-pad", "G+2*pad", "G+2*pad", "2*pad+h", "vacuum", 0.9)


# ------------------------------------------------------------------ faces of the coax
def coax_faces():
    """Return (outer wall, bottom ring) face ids of CoaxAir: the bottom is the planar face at
    z = -pad, the outer wall the larger of the two curved faces."""
    bottom, curved = None, []
    for f in oEditor.GetFaceIDs("CoaxAir"):
        f = int(f)
        try:
            c = [float(v) for v in oEditor.GetFaceCenter(f)]
            if abs(c[2] + PAD) < 1e-3:
                bottom = f
        except Exception:      # curved faces have no planar centre
            curved.append((float(oEditor.GetFaceArea(f)), f))
    curved.sort()
    return curved[-1][1], bottom


wall, bottom = coax_faces()

# ------------------------------------------------------------------ boundaries and port
oBnd = oDesign.GetModule("BoundarySetup")
oBnd.AssignPerfectE(["NAME:PerfE_metal", "Objects:=", ["GND", "Patch"], "InfGroundPlane:=", False])
oBnd.AssignPerfectE(["NAME:PerfE_coax", "Faces:=", [wall], "InfGroundPlane:=", False])
oBnd.AssignRadiation(["NAME:Rad", "Objects:=", ["AirBox"], "IsFssReference:=", False, "IsForPML:=", False])
oBnd.AssignWavePort(["NAME:P1", "Faces:=", [bottom], "NumModes:=", 1, "UseLineModeAlignment:=", False,
                     "DoDeembed:=", True, "DeembedDist:=", "pad", "RenormalizeAllTerminals:=", True,
                     ["NAME:Modes", ["NAME:Mode1", "ModeNum:=", 1, "UseIntLine:=", False,
                                     "CharImp:=", "Zpi", "RenormImp:=", "50ohm"]],
                     "ShowReporterFilter:=", False, "ReporterFilter:=", [True], "UseAnalyticAlignment:=", False])

# ------------------------------------------------------------------ mesh
oDesign.GetModule("MeshSetup").AssignLengthOp(
    ["NAME:PatchLength", "RefineInside:=", False, "Enabled:=", True, "Objects:=", ["Patch"],
     "RestrictElem:=", False, "NumMaxElem:=", "1000", "RestrictLength:=", True, "MaxLength:=", "3mm"])

# ------------------------------------------------------------------ solution setup and sweep
oAna = oDesign.GetModule("AnalysisSetup")
oAna.InsertSetup("HfssDriven", ["NAME:Setup1", "SolveType:=", "Single", "Frequency:=", "2.45GHz",
                                "MaxDeltaS:=", 0.02, "MaximumPasses:=", 15, "MinimumPasses:=", 5,
                                "MinimumConvergedPasses:=", 2, "PercentRefinement:=", 20,
                                "IsEnabled:=", True, "BasisOrder:=", 1, "DoLambdaRefine:=", True,
                                "DoMaterialLambda:=", True, "SetLambdaTarget:=", False, "Target:=", 0.3333,
                                "UseMaxTetIncrease:=", False, "PortAccuracy:=", 2, "UseABCOnPort:=", False,
                                "SetPortMinMaxTri:=", False, "SaveAnyFields:=", True])
oAna.InsertFrequencySweep("Setup1", ["NAME:Sweep", "IsEnabled:=", True, "RangeType:=", "LinearStep",
                                     "RangeStart:=", "1.5GHz", "RangeEnd:=", "3.5GHz", "RangeStep:=", "5MHz",
                                     "Type:=", "Interpolating", "SaveFields:=", False, "SaveRadFields:=", False,
                                     "InterpTolerance:=", 0.5, "InterpMaxSolns:=", 250, "InterpMinSolns:=", 0,
                                     "InterpMinSubranges:=", 1, "ExtrapToDC:=", False, "InterpUseS:=", True,
                                     "InterpUsePortImped:=", True, "InterpUsePropConst:=", True,
                                     "UseDerivativeConvergence:=", False, "UseFullBasis:=", True,
                                     "EnforcePassivity:=", True, "PassivityErrorTolerance:=", 0.0001])

# ------------------------------------------------------------------ far field and reports (optional extras)
try:
    oDesign.GetModule("RadField").InsertInfiniteSphereSetup(
        ["NAME:Cuts", "UseCustomRadiationSurface:=", False, "ThetaStart:=", "-180deg", "ThetaStop:=", "180deg",
         "ThetaStep:=", "1deg", "PhiStart:=", "0deg", "PhiStop:=", "90deg", "PhiStep:=", "90deg",
         "UseLocalCS:=", False])
except Exception as e:
    msg("far-field setup not created (%s); add it by hand, see the guide part 9" % e, 1)

oRep = oDesign.GetModule("ReportSetup")
reports = [
    ("S11", "Modal Solution Data", "Rectangular Plot", "Setup1 : Sweep", ["Domain:=", "Sweep"],
     ["Freq:=", ["All"]], ["X Component:=", "Freq", "Y Component:=", ["dB(S(P1,P1))"]]),
    ("S11 Smith", "Modal Solution Data", "Smith Chart", "Setup1 : Sweep", ["Domain:=", "Sweep"],
     ["Freq:=", ["All"]], ["Polar Component:=", ["S(P1,P1)"]]),
    ("Gain H-plane (phi 0)", "Far Fields", "Rectangular Plot", "Setup1 : LastAdaptive", ["Context:=", "Cuts"],
     ["Theta:=", ["All"], "Phi:=", ["0deg"], "Freq:=", ["2.45GHz"]],
     ["X Component:=", "Theta", "Y Component:=", ["dB(GainTotal)"]]),
    ("Gain E-plane (phi 90)", "Far Fields", "Rectangular Plot", "Setup1 : LastAdaptive", ["Context:=", "Cuts"],
     ["Theta:=", ["All"], "Phi:=", ["90deg"], "Freq:=", ["2.45GHz"]],
     ["X Component:=", "Theta", "Y Component:=", ["dB(GainTotal)"]]),
]
for r in reports:
    try:
        oRep.CreateReport(r[0], r[1], r[2], r[3], r[4], r[5], r[6])
    except Exception as e:
        msg("report '%s' not created (%s)" % (r[0], e), 1)

# ------------------------------------------------------------------ parametric setups (run them when needed)
oOpt = oDesign.GetModule("Optimetrics")
param_setups = [
    ("Tune_L", "L", "LIN 27.6mm 29.2mm 0.4mm"),
    ("Tune_fo", "fo", "LIN 3mm 6mm 0.5mm"),
    ("Tolerance_er", "$er", "LIN 4.2 4.7 0.1"),
    ("Tolerance_thickness", "ts", "LIN 0.9 1.1 0.1"),
]
for sname, var, data in param_setups:
    try:
        oOpt.InsertSetup("OptiParametric", [
            "NAME:" + sname, "IsEnabled:=", True,
            ["NAME:ProdOptiSetupDataV2", "SaveFields:=", False, "CopyMesh:=", False,
             "SolveWithCopiedMeshOnly:=", True],
            ["NAME:StartingPoint"], "Sim. Setups:=", ["Setup1"],
            ["NAME:Sweeps", ["NAME:SweepDefinition", "Variable:=", var, "Data:=", data,
                             "OffsetF1:=", False, "Synchronize:=", 0]],
            ["NAME:Sweep Operations"], ["NAME:Goals"]])
    except Exception as e:
        msg("parametric setup %s not created (%s)" % (sname, e), 1)

oEditor.FitAll()
oProject.Save()
msg("model built in design '%s'" % DESIGN)

# ------------------------------------------------------------------ solve
if RUN:
    msg("validating and solving Setup1")
    if oDesign.ValidateDesign():
        oDesign.Analyze("Setup1")
        msg("solve finished: look at the S11 and S11 Smith reports under Results")
    else:
        msg("validation failed: see the messages above", 2)
