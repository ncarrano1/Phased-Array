"""Concept render of the test range: array board on a 28BYJ-48 turntable, detector board on a stand.
Board faces are KiCad's own 3D renders used as textures; the housing, mast and stand are a concept, not a
designed part. The range is shortened so both ends fit in one picture.

Needs PyVista (pip install pyvista pillow). First render the board faces into a folder DIR:
  kicad-cli pcb render --side top    --quality high --background transparent -w 3000 -h 3000 -o DIR/<board>_top.png    hardware/<board>/<board>.kicad_pcb
  kicad-cli pcb render --side bottom --quality high --background transparent -w 3000 -h 3000 -o DIR/<board>_bottom.png hardware/<board>/<board>.kicad_pcb
for array_board and detector_board, then:
  python scripts/test_setup_render.py DIR docs/setup/test_setup.png
  python scripts/test_setup_render.py DIR docs/setup/test_setup_from_detector.png 1420 380 380 300 -40 80 36   (camera x y z, target x y z, view angle)"""
import sys, numpy as np, pyvista as pv
from PIL import Image
S, OUT = sys.argv[1], sys.argv[2]
RANGE = 900.0          # drawn distance, mm (real range 2-3 m)
ANG = 25.0             # turntable angle shown, degrees
pv.OFF_SCREEN = True
p = pv.Plotter(off_screen=True, window_size=(2400, 1350))
p.set_background("#e9edf2", top="#f8f9fb")

def tex(name):
    im = Image.open(f"{S}/{name}.png").convert("RGBA"); im = im.crop(im.getbbox())
    bg = Image.new("RGBA", im.size, (52, 78, 50, 255)); bg.alpha_composite(im)
    return pv.Texture(np.asarray(bg.convert("RGB")))

def quad(c0, c1, c2, c3):          # corners: bottom-left, bottom-right, top-right, top-left as the viewer sees them
    m = pv.PolyData(np.array([c0, c1, c2, c3], float), faces=[4, 0, 1, 2, 3])
    m.active_texture_coordinates = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], float)
    return m

def rotz(mesh, deg, about=(0, 0, 0)):
    return mesh.rotate_z(deg, point=about, inplace=False)

def add(mesh, color, rot=0, about=(0, 0, 0), **kw):
    if rot: mesh = rotz(mesh, rot, about)
    kw.setdefault("smooth_shading", False)
    p.add_mesh(mesh, color=color, specular=0.25, specular_power=12, ambient=0.25, diffuse=0.8, **kw)

def board(name, W, H, z0, face, rot=0, about=(0, 0, 0), x=0.0, yc=0.0):
    """Vertical board in the y-z plane at x, patch side facing `face` (+1 or -1) along x."""
    t = 0.8
    slab = pv.Box(bounds=(x - t, x + t, yc - W / 2, yc + W / 2, z0, z0 + H))
    add(slab, "#2f5d34", rot, about)
    e = 0.15
    for side, tx in ((face, tex(name + "_top")), (-face, tex(name + "_bottom"))):
        xs = x + side * (t + e)
        # seen from the side it faces: viewer's right is +y when looking along -x, and -y when looking along +x
        yl, yr = (yc - W / 2, yc + W / 2) if side > 0 else (yc + W / 2, yc - W / 2)
        q = quad((xs, yl, z0), (xs, yr, z0), (xs, yr, z0 + H), (xs, yl, z0 + H))
        if rot: q = rotz(q, rot, about)
        p.add_mesh(q, texture=tx, ambient=0.35, diffuse=0.75, specular=0.15, lighting=True)

def cyl(c, d, r, h, res=60):
    return pv.Cylinder(center=c, direction=d, radius=r, height=h, resolution=res)

def tube(pts, r, color):
    add(pv.Spline(np.array(pts, float), 200).tube(radius=r), color, smooth_shading=True)

# ---- bench
add(pv.Box(bounds=(-420, RANGE + 330, -420, 420, -30, 0)), "#c9a878")
grid = pv.Plane(center=((RANGE - 90) / 2, 0, 0.3), direction=(0, 0, 1), i_size=RANGE + 750, j_size=840)

# ---- turntable housing (concept): printed box with the 28BYJ-48 inside, output shaft on the rotation axis
HB = 46.0
add(pv.Box(bounds=(-65, 65, -65, 65, 0, HB)), "#3a3f47")
add(pv.Box(bounds=(-68, 68, -68, 68, HB, HB + 4)), "#2b2f36")                   # lid
add(cyl((0, 0, HB + 4 + 3), (0, 0, 1), 34, 6), "#d8dadd", smooth_shading=True)   # rotating hub
for a in range(0, 360, 15):                                                      # degree ticks on the lid
    r0, r1 = 40, (50 if a % 45 == 0 else 45)
    ca, sa = np.cos(np.radians(a)), np.sin(np.radians(a))
    add(pv.Line((r0 * ca, r0 * sa, HB + 4.3), (r1 * ca, r1 * sa, HB + 4.3)).tube(radius=0.5), "#f2f2f2")
# motor body visible through a side window
add(pv.Box(bounds=(-66, -65.5, -22, 22, 8, 38)), "#1c1f24")
add(cyl((-40, 0, 24), (0, 0, 1), 14, 19), "#b9bcc2", smooth_shading=True)
# home sensor post on the lid and its flag on the hub
add(pv.Box(bounds=(-6, 6, 52, 62, HB + 4, HB + 22)), "#15171a")
add(pv.Box(bounds=(-1.5, 1.5, 30, 50, HB + 10, HB + 16)), "#e0b030", ANG)

# ---- rotating frame: column, cross arm and two back posts holding the board by its mounting holes
Z0 = HB + 60.0                    # bottom edge of the array board
AW, AH = 250.0, 110.0
add(cyl((-14, 0, HB + 10 + 45), (0, 0, 1), 7, 90), "#d8dadd", ANG, smooth_shading=True)
add(pv.Box(bounds=(-22, -8, -121, 121, Z0 + 1, Z0 + 9)), "#d8dadd", ANG)
add(pv.Box(bounds=(-22, -8, -121, 121, Z0 + AH - 9, Z0 + AH - 1)), "#d8dadd", ANG)
for y in (-121, 121):
    add(pv.Box(bounds=(-22, -8, y - 4, y + 4, Z0 + 1, Z0 + AH - 1)), "#d8dadd", ANG)
for y in (-121, 121):
    for z in (Z0 + 4, Z0 + AH - 4):
        add(cyl((-4.5, y, z), (1, 0, 0), 2.6, 9), "#c8ccd2", ANG, smooth_shading=True)     # standoffs
        add(cyl((1.6, y, z), (1, 0, 0), 2.8, 1.6), "#8d9299", ANG, smooth_shading=True)   # screw heads
board("array_board", AW, AH, Z0, +1, ANG)

# ---- detector on a stand, patch facing the array, same height as the array centre
DW, DH = 90.0, 80.0
zc = Z0 + AH / 2
add(pv.Box(bounds=(RANGE - 5, RANGE + 95, -50, 50, 0, 10)), "#3a3f47")
add(cyl((RANGE + 45, 0, 10 + (zc - 10) / 2), (0, 0, 1), 7, zc - 10), "#d8dadd", smooth_shading=True)
add(pv.Box(bounds=(RANGE + 8, RANGE + 45, -6, 6, zc - 6, zc + 6)), "#d8dadd")
add(pv.Box(bounds=(RANGE + 6, RANGE + 12, -45, 45, zc - 40, zc + 40)), "#d8dadd")
for y in (-41, 41):
    for z in (zc - 36, zc + 36):
        add(cyl((RANGE + 3.5, y, z), (1, 0, 0), 2.6, 6), "#c8ccd2", smooth_shading=True)
board("detector_board", DW, DH, zc - DH / 2, -1, x=RANGE)

# ---- laptop and USB cables
LX, LY = RANGE / 2 + 150, 300
add(pv.Box(bounds=(LX - 150, LX + 150, LY - 105, LY + 105, 0, 14)), "#b4b8be")
add(pv.Box(bounds=(LX - 130, LX + 130, LY - 80, LY + 70, 14, 14.6)), "#30343a")
hinge = (LX, LY + 105, 14)
add(pv.Box(bounds=(LX - 150, LX + 150, LY + 105, LY + 111, 14, 214)).rotate_x(-18, point=hinge, inplace=False), "#b4b8be")
add(pv.Box(bounds=(LX - 140, LX + 140, LY + 104.2, LY + 105, 24, 204)).rotate_x(-18, point=hinge, inplace=False), "#1d2733")
a = np.radians(ANG)
usb = np.array([-6.0, 105.0]); usb = (usb[0] * np.cos(a) - usb[1] * np.sin(a), usb[0] * np.sin(a) + usb[1] * np.cos(a))
tube([(usb[0], usb[1], Z0 + 5), (usb[0] - 25, usb[1] + 10, Z0 - 30), (-70, 150, 4), (40, 250, 3), (LX - 190, LY + 20, 3), (LX - 150, LY, 7)], 2.0, "#1b1b1d")
tube([(RANGE + 4, 30, zc - 36), (RANGE + 25, 60, 40), (RANGE + 10, 150, 3), (RANGE - 120, 270, 3), (LX + 190, LY + 20, 3), (LX + 150, LY, 7)], 2.0, "#1b1b1d")
# stepper lead from the housing up to the board
st = np.array([-6.0, 48.0]); st = (st[0] * np.cos(a) - st[1] * np.sin(a), st[0] * np.sin(a) + st[1] * np.cos(a))
tube([(st[0], st[1], Z0 + 5), (st[0] - 30, st[1], Z0 - 25), (-50, 40, HB + 12), (-58, 30, HB + 4)], 1.6, "#3d6fd0")

# ---- range line on the bench and boresight ray
add(pv.Line((75, 0, 0.6), (RANGE - 12, 0, 0.6)).tube(radius=1.0), "#5a6470")
for x in (75, RANGE - 12):
    add(pv.Line((x, -14, 0.6), (x, 14, 0.6)).tube(radius=1.0), "#5a6470")
ray0 = np.array([8 * np.cos(a), 8 * np.sin(a), zc]); 
for i in range(22):
    f0, f1 = i / 22, (i + 0.55) / 22
    q0 = ray0 + f0 * (np.array([RANGE - 4, 0, zc]) - ray0); q1 = ray0 + f1 * (np.array([RANGE - 4, 0, zc]) - ray0)
    add(pv.Line(q0, q1).tube(radius=1.1), "#e0662c")

pts = [(0, 0, Z0 + AH + 28), (0, -70, 24), (RANGE, 0, zc + DH / 2 + 26), (RANGE / 2, -26, 2), (LX, LY, 235)]
txt = ["Array board on the rotating frame", "Turntable housing: 28BYJ-48, home sensor", "Detector board", "Range 2-3 m in use (shortened here)", "PC: USB to both boards"]
p.add_point_labels(pv.PolyData(np.array(pts, float)), txt, font_size=26, text_color="#20242a", shape="rounded_rect", shape_color="#ffffff",
                   shape_opacity=0.85, show_points=False, always_visible=True, margin=8, font_family="arial")
p.enable_anti_aliasing("ssaa")
try: p.enable_ssao(radius=40, bias=1.0, kernel_size=96, blur=True)
except Exception as e: print("ssao off", e)
cam = [float(v) for v in sys.argv[3:9]] if len(sys.argv) > 8 else [-430, -600, 330, 390, 60, 60]
p.camera_position = [tuple(cam[:3]), tuple(cam[3:]), (0, 0, 1)]
p.camera.view_angle = float(sys.argv[9]) if len(sys.argv) > 9 else 38
p.screenshot(OUT)
print("ok")
