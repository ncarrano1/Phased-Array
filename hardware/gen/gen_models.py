"""Write simple STEP models for the parts KiCad's 3D library has no model for.

Each model is a set of coloured prisms with flat faces (bodies and terminations), sized from the
datasheet outline. They are for 3D views and clearance checks, not for mechanical detail.

Output: hardware/lib/phased_array.3dshapes/*.step. KiCad model axes: x right, y up (footprint y is
down, so a footprint coordinate (x, y) maps to (x, -y)), z up from the board surface, in mm.
"""
import math
import os

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib", "phased_array.3dshapes")

CERAMIC = (0.93, 0.92, 0.88)
METAL = (0.82, 0.82, 0.84)
DARK = (0.12, 0.12, 0.13)


class Step:
    def __init__(self, name):
        self.name, self.ents, self.solids = name, [], []

    def add(self, s):
        self.ents.append(s)
        return f"#{len(self.ents)}"

    def pt(self, p):
        return self.add("CARTESIAN_POINT('',(%s))" % ",".join(f"{v:.6f}" for v in p))

    def dir(self, d):
        return self.add("DIRECTION('',(%s))" % ",".join(f"{v:.6f}" for v in d))

    def prism(self, poly, z0, z1, colour):
        """A prism over a convex polygon given counter-clockwise in model x-y, from z0 to z1."""
        n = len(poly)
        B = [self.add(f"VERTEX_POINT('',{self.pt((x, y, z0))})") for x, y in poly]
        T = [self.add(f"VERTEX_POINT('',{self.pt((x, y, z1))})") for x, y in poly]
        P = [(x, y, z0) for x, y in poly] + [(x, y, z1) for x, y in poly]

        def edge(i, j, vi, vj):
            a, b = P[i], P[j]
            d = [b[k] - a[k] for k in range(3)]
            ln = math.sqrt(sum(c * c for c in d))
            vec = self.add(f"VECTOR('',{self.dir([c / ln for c in d])},{ln:.6f})")
            line = self.add(f"LINE('',{self.pt(a)},{vec})")
            return self.add(f"EDGE_CURVE('',{vi},{vj},{line},.T.)")

        bot = [edge(i, (i + 1) % n, B[i], B[(i + 1) % n]) for i in range(n)]
        top = [edge(n + i, n + (i + 1) % n, T[i], T[(i + 1) % n]) for i in range(n)]
        ver = [edge(i, n + i, B[i], T[i]) for i in range(n)]

        def face(edges, origin, normal):
            oes = [self.add(f"ORIENTED_EDGE('',*,*,{e},{'.T.' if f else '.F.'})") for e, f in edges]
            loop = self.add("EDGE_LOOP('',(%s))" % ",".join(oes))
            bound = self.add(f"FACE_OUTER_BOUND('',{loop},.T.)")
            ref = (1, 0, 0) if abs(normal[0]) < 0.9 else (0, 1, 0)
            r = [ref[k] - sum(ref[m] * normal[m] for m in range(3)) * normal[k] for k in range(3)]
            rl = math.sqrt(sum(c * c for c in r))
            ax = self.add(f"AXIS2_PLACEMENT_3D('',{self.pt(origin)},{self.dir(normal)},{self.dir([c / rl for c in r])})")
            plane = self.add(f"PLANE('',{ax})")
            return self.add(f"ADVANCED_FACE('',({bound}),{plane},.T.)")

        faces = [face([(e, True) for e in top], P[n], (0, 0, 1)),
                 face([(e, False) for e in reversed(bot)], P[0], (0, 0, -1))]
        for i in range(n):
            j = (i + 1) % n
            (x0, y0), (x1, y1) = poly[i], poly[j]
            ln = math.hypot(x1 - x0, y1 - y0)
            nrm = ((y1 - y0) / ln, -(x1 - x0) / ln, 0)
            faces.append(face([(bot[i], True), (ver[j], True), (top[i], False), (ver[i], False)], P[i], nrm))
        shell = self.add("CLOSED_SHELL('',(%s))" % ",".join(faces))
        self.solids.append((self.add(f"MANIFOLD_SOLID_BREP('',{shell})"), colour))

    def box(self, x0, y0, x1, y1, z0, z1, colour):
        self.prism([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1, colour)

    def write(self, path):
        ctx = self.add("( GEOMETRIC_REPRESENTATION_CONTEXT(3) GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT((#U)) "
                       "GLOBAL_UNIT_ASSIGNED_CONTEXT((#L,#A,#S)) REPRESENTATION_CONTEXT('',''))")
        L = self.add("( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.) )")
        A = self.add("( NAMED_UNIT(*) PLANE_ANGLE_UNIT() SI_UNIT($,.RADIAN.) )")
        S = self.add("( NAMED_UNIT(*) SI_UNIT($,.STERADIAN.) SOLID_ANGLE_UNIT() )")
        U = self.add(f"UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-07),{L},'distance_accuracy_value','')")
        i = int(ctx[1:]) - 1
        self.ents[i] = self.ents[i].replace("#U", U).replace("#L", L).replace("#A", A).replace("#S", S)
        origin = self.add(f"AXIS2_PLACEMENT_3D('',{self.pt((0, 0, 0))},{self.dir((0, 0, 1))},{self.dir((1, 0, 0))})")
        rep = self.add("ADVANCED_BREP_SHAPE_REPRESENTATION('%s',(%s,%s),%s)"
                       % (self.name, ",".join(s for s, _ in self.solids), origin, ctx))
        actx = self.add("APPLICATION_CONTEXT('core data for automotive mechanical design processes')")
        self.add(f"APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,{actx})")
        pctx = self.add(f"PRODUCT_CONTEXT('',{actx},'mechanical')")
        prod = self.add(f"PRODUCT('{self.name}','{self.name}','',({pctx}))")
        pdf = self.add(f"PRODUCT_DEFINITION_FORMATION('','',{prod})")
        dctx = self.add(f"PRODUCT_DEFINITION_CONTEXT('part definition',{actx},'design')")
        pd = self.add(f"PRODUCT_DEFINITION('design','',{pdf},{dctx})")
        pds = self.add(f"PRODUCT_DEFINITION_SHAPE('','',{pd})")
        self.add(f"SHAPE_DEFINITION_REPRESENTATION({pds},{rep})")
        styled = []
        for solid, (r, g, b) in self.solids:
            col = self.add(f"COLOUR_RGB('',{r:.3f},{g:.3f},{b:.3f})")
            fac = self.add(f"FILL_AREA_STYLE_COLOUR('',{col})")
            fas = self.add(f"FILL_AREA_STYLE('',({fac}))")
            ssfa = self.add(f"SURFACE_STYLE_FILL_AREA({fas})")
            sss = self.add(f"SURFACE_SIDE_STYLE('',({ssfa}))")
            ssu = self.add(f"SURFACE_STYLE_USAGE(.BOTH.,{sss})")
            psa = self.add(f"PRESENTATION_STYLE_ASSIGNMENT(({ssu}))")
            styled.append(self.add(f"STYLED_ITEM('color',({psa}),{solid})"))
        self.add("MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION('',(%s),%s)" % (",".join(styled), ctx))
        with open(path, "w") as f:
            f.write("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('simple part model'),'2;1');\n"
                    f"FILE_NAME('{self.name}.step','2026-01-01T00:00:00',(''),(''),'gen_models.py','','');\n"
                    "FILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));\nENDSEC;\nDATA;\n")
            for k, e in enumerate(self.ents, 1):
                f.write(f"#{k}={e};\n")
            f.write("ENDSEC;\nEND-ISO-10303-21;\n")


def ltcc_0603(name, terms):
    """0603 LTCC part, 1.6 x 0.8 x 0.6 mm, with wrap-around terminations given as model-space boxes."""
    s = Step(name)
    s.box(-0.8, -0.4, 0.8, 0.4, 0.0, 0.6, CERAMIC)
    for x0, y0, x1, y1 in terms:
        s.box(x0, y0, x1, y1, 0.0, 0.61, METAL)
    s.write(os.path.join(OUT, name + ".step"))


os.makedirs(OUT, exist_ok=True)

# Johanson 2450LP14B100: six terminations on the long sides at x = -0.5, 0, +0.5
t = []
for x in (-0.5, 0.0, 0.5):
    t += [(x - 0.125, 0.33, x + 0.125, 0.42), (x - 0.125, -0.42, x + 0.125, -0.33)]
ltcc_0603("Johanson_2450LP14B100", t)

# Sunlord SLFB18: IN and OUT on the ends, GND across the middle of each long side
ltcc_0603("Sunlord_SLFB18", [(-0.82, -0.15, -0.72, 0.15), (0.72, -0.15, 0.82, 0.15),
                             (-0.3, 0.33, 0.3, 0.42), (-0.3, -0.42, 0.3, -0.33)])

# HRO TYPE-C-31-M-12 USB-C receptacle: 8.94 x 7.3 mm shell, 3.2 mm tall, mating face toward the
# footprint's +y edge (model -y), with the opening shown as a dark inset.
s = Step("USB_C_Receptacle_HRO_TYPE-C-31-M-12")
s.box(-4.47, -3.65, 4.47, 3.65, 0.0, 3.2, METAL)
s.box(-4.0, -3.67, 4.0, -3.0, 0.4, 2.8, DARK)
s.write(os.path.join(OUT, "USB_C_Receptacle_HRO_TYPE-C-31-M-12.step"))

print("models:", sorted(os.listdir(OUT)))
