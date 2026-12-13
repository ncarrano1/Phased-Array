import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle
plt.style.use('dark_background')
fig, ax = plt.subplots(figsize=(14, 8.6), dpi=130)
ax.set_xlim(0, 15.4); ax.set_ylim(0, 9.6); ax.axis('off')
RF, DIG, PWR = '#ffa64d', '#66b3ff', '#aaaaaa'

def box(x, y, w, h, text, ec='w', fs=9):
    ax.add_patch(FancyBboxPatch((x - w/2, y - h/2), w, h, boxstyle='round,pad=0.04',
                                fc='#1c1c26', ec=ec, lw=1.5))
    ax.text(x, y, text, ha='center', va='center', fontsize=fs)

def arrow(p0, p1, c, style='-|>', ls='-'):
    ax.annotate('', xy=p1, xytext=p0, arrowprops=dict(arrowstyle=style, color=c, lw=1.6, ls=ls))

def line(pts, c, ls='-'):
    xs, ys = zip(*pts); ax.plot(xs, ys, c=c, lw=1.6, ls=ls)

# board outlines
ax.add_patch(Rectangle((0.3, 0.35), 11.0, 8.75, fill=False, ec='#777', ls='--', lw=1))
ax.text(0.45, 8.8, 'ARRAY BOARD  (4-layer FR-4, mounted on stepper shaft)', color='#bbb', fontsize=9.5)
ax.add_patch(Rectangle((12.6, 0.35), 2.6, 8.75, fill=False, ec='#777', ls='--', lw=1))
ax.text(12.72, 8.8, 'DETECTOR BOARD', color='#bbb', fontsize=9.5)

ys = [7.7, 6.4, 5.1, 3.8]; ymid = 5.75
box(1.25, ymid, 1.6, 1.3, 'ADF4351\nsynthesizer\n2.45 GHz CW', RF)
box(2.85, ymid, 1.0, 1.0, 'Low-pass\nfilter', RF, 8.5)
box(4.25, ymid, 1.2, 1.0, '7 dB pad\n(sets EIRP)', RF, 8.5)
box(5.9, ymid, 1.5, 4.9, '1:4\nWilkinson\ndivider\n(printed)', RF)
arrow((2.09, ymid), (2.31, ymid), RF); arrow((3.39, ymid), (3.61, ymid), RF); arrow((4.89, ymid), (5.1, ymid), RF)
for i, y in enumerate(ys):
    box(8.3, y, 2.0, 0.95, f'PE44820 (addr {i})\n8-bit phase shifter {i+1}', RF, 8.5)
    box(10.5, y, 1.1, 0.95, f'Patch {i+1}', RF, 8.5)
    arrow((6.7, y), (7.25, y), RF); arrow((9.35, y), (9.9, y), RF)
ax.text(10.5, 2.9, 'via-fed\nλ/2 = 61 mm pitch', ha='center', fontsize=7.5, color='#ccc')

# control
box(3.75, 1.9, 2.1, 1.1, 'STM32F072', DIG)
box(1.4, 1.9, 1.7, 0.9, 'USB port\n(to PC, Python)', DIG)
box(6.3, 1.0, 1.5, 0.8, 'ULN2003\nstepper driver', DIG, 8.5)
box(8.55, 1.0, 1.9, 0.8, 'Stepper header\n(+ home sensor in)', DIG, 8.5)
arrow((7.05, 1.0), (7.6, 1.0), DIG, '<|-|>')
box(1.5, 0.85, 1.5, 0.6, 'USB 5 V → LDOs', PWR, 8)
arrow((2.3, 1.9), (2.65, 1.9), DIG, '<|-|>')
ax.text(2.47, 2.08, 'USB', fontsize=7.5, color=DIG, ha='center')
line([(3.2, 2.5), (3.2, 3.4), (1.5, 3.4)], DIG); arrow((1.5, 3.4), (1.5, 5.05), DIG)
ax.text(1.62, 4.2, 'SPI', fontsize=8, color=DIG)
line([(4.3, 2.5), (4.3, 2.85), (8.3, 2.85)], DIG); arrow((8.3, 2.85), (8.3, 3.28), DIG)
for a, b in zip(ys[::-1][:-1], ys[::-1][1:]):
    arrow((8.3, a + 0.52), (8.3, b - 0.52), DIG)
ax.text(5.2, 2.97, 'SPI: shared bus, 4-bit address per chip', fontsize=8, color=DIG)
line([(4.3, 1.3), (4.3, 1.0)], DIG); arrow((4.3, 1.0), (5.55, 1.0), DIG)

ax.set_ylim(-1.0, 9.6)
box(8.55, -0.45, 2.6, 0.7, '28BYJ-48 stepper in fixed base (turntable)', '#999', 8)
arrow((8.55, 0.58), (8.55, -0.08), DIG)
# free space + detector
arrow((11.15, ymid), (13.2, ymid), RF, '-|>', ls=':')
ax.text(11.95, ymid + 0.22, 'free space\n2–3 m', ha='center', fontsize=8, color=RF)
box(13.9, ymid, 1.3, 0.8, 'RX patch', RF, 8.5)
box(13.9, 4.65, 1.9, 0.8, 'Band-pass filter\n+ LNA', RF, 8.5)
box(13.9, 3.5, 1.9, 0.8, 'AD8318\nlog detector', RF, 8.5)
box(13.9, 2.3, 1.9, 0.9, 'STM32 (same part)\n12-bit ADC → USB', DIG, 8.5)
arrow((13.9, ymid - 0.44), (13.9, 5.09), RF); arrow((13.9, 4.21), (13.9, 3.94), RF); arrow((13.9, 3.06), (13.9, 2.79), DIG)
ax.text(14.02, 2.9, 'Vout ∝ dBm', fontsize=7, color=DIG)
ax.text(13.9, 1.2, 'logs power vs\nturntable angle\n& phase state', ha='center', fontsize=7.5, color='#ccc')

# legend
for i, (c, t) in enumerate([(RF, 'RF (2.45 GHz)'), (DIG, 'digital / control'), (PWR, 'power')]):
    ax.plot([7.9 + i*1.15 - 0.0, 8.2 + i*1.15], [0.62 - 0, 0.62], c=c, lw=2) if False else None
ax.plot([9.75, 10.05], [1.15, 1.15], c=RF, lw=2); ax.text(10.1, 1.15, 'RF', va='center', fontsize=8)
ax.plot([9.75, 10.05], [0.85, 0.85], c=DIG, lw=2); ax.text(10.1, 0.85, 'digital', va='center', fontsize=8)
ax.set_title('2.4 GHz 1×4 electronically steered array: block diagram', fontsize=12)
plt.tight_layout(); plt.savefig('docs/array_block_diagram.png')
