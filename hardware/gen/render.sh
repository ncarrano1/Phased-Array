#!/bin/sh
# Front and back PNG renders of a board into docs/layout: copper plots, plus 3D views (_3d_top, _3d_bottom).  Usage: hardware/gen/render.sh array_board
set -e
KC=/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli
B=$1
OUT=docs/layout
TMP=$(mktemp -d)
mkdir -p $OUT
$KC pcb export pdf --layers "F.Cu,F.SilkS,Edge.Cuts" --mode-single -o $OUT/${B}_front.pdf hardware/$B/$B.kicad_pcb >/dev/null
$KC pcb export pdf --layers "B.Cu,B.SilkS,Edge.Cuts,User.1" --mode-single --mirror -o $OUT/${B}_back.pdf hardware/$B/$B.kicad_pcb >/dev/null
for side in front back; do
  pdftoppm -png -r 200 $OUT/${B}_${side}.pdf $TMP/p
  python3 - "$TMP/p-1.png" "$OUT/${B}_${side}.png" <<'PY'
import sys
from PIL import Image
im = Image.open(sys.argv[1])
bb = Image.eval(im.convert("L"), lambda v: 255 if v < 250 else 0).getbbox()
im.crop((max(bb[0] - 10, 0), max(bb[1] - 10, 0), bb[2] + 10, bb[3] + 10)).save(sys.argv[2])
PY
done
for side in top bottom; do
  $KC pcb render --side $side --quality high --background opaque -w 2400 -h 1600 -o $OUT/${B}_3d_${side}.png hardware/$B/$B.kicad_pcb >/dev/null 2>&1
done
rm -rf $TMP
echo "$OUT/${B}_front.png $OUT/${B}_back.png $OUT/${B}_3d_top.png $OUT/${B}_3d_bottom.png"
