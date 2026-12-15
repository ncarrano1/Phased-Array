"""Fabrication and assembly files for JLCPCB, with a live stock check.

Run:  python3 hardware/gen/fab.py                  all three boards, then the stock check
      python3 hardware/gen/fab.py detector_board   one board
      python3 hardware/gen/fab.py --no-stock       skip the stock check (no network)
      python3 hardware/gen/fab.py --stock-only     only the stock check

For each board it first runs KiCad's DRC with the schematic comparison and stops if the board is not
clean, then writes into hardware/fab/<board>/:

  <board>_gerbers.zip   Gerbers for the four copper layers, mask, paste, silkscreen and outline, and
                        the Excellon drill files, with the settings JLCPCB's KiCad guide asks for
  <board>_bom.csv       Comment, Designator, Footprint, LCSC Part #
  <board>_cpl.csv       Designator, Mid X, Mid Y, Layer, Rotation

and hardware/fab/stock.csv: today's JLCPCB stock, library type and price of every part, against the
quantity the order needs.

Nothing here uploads or orders anything. Check JLCPCB's Gerber viewer and its parts placement preview
before confirming an order. The rotations in the placement files were checked there for all three
boards on 2026-12-15 (see ROTATION).
"""
import csv
import datetime
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(ROOT, "hardware", "fab")
KICAD_CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
KICAD_PY = "/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3"
BOARDS = ["array_board", "detector_board", "coupons"]

LAYERS = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts"
VCUT_LAYER = "User.1"          # V-cut lines are drawn here; JLCPCB wants them in the outline Gerber
# DRC flags that are known and accepted: the USB-C connector's library outline overhangs the board edge
ACCEPTED = {"silk_edge_clearance"}

# JLCPCB's part library does not always hold a part at the same zero rotation as KiCad's footprint, and
# the offset belongs to the library part, not to the package: two JST XH headers here differ by half a
# turn. The table started from the Fabrication Toolkit plugin that JLCPCB's KiCad guide recommends
# (bennymeg/Fabrication-Toolkit, transformations.csv) and was then corrected against JLCPCB's own
# placement preview for all three boards on 2026-12-15, part by part. An entry marked "preview" was seen
# correct there with the part number given; the others are still the toolkit's value. First match wins.
ROTATION = [
    (r"^LQFP-48", 270),                              # preview, C80488 STM32F072C8T6
    (r"^LQFP-", 270),
    (r"^TSSOP-16", 270),                             # preview, C141782 ULN2003AIPWR
    (r"^TSSOP-", 270),
    (r"^SOT-23-6", 270),                             # preview, C7519 USBLC6-2SC6 (the toolkit's 180 is a quarter turn out)
    (r"^SOT-23-5", 180),                             # preview, C80670 LP5907MFX-3.3
    (r"^SOT-23", 180),
    (r"^QFN-32", 270),                               # preview, PE44820 (the toolkit's 90 is half a turn out)
    (r"^LFCSP-32", 270),                             # preview, C654681 ADF4351BCPZ
    (r"^LFCSP-16", 270),                             # preview, C578694 AD8318ACPZ
    (r"^Texas_DSG0008A_WSON-8", 270),                # preview, C2151367 TRF37D73
    (r"^QFN-", 90),
    (r"^SW_SPST_B3", 90),                            # preview, C231329 B3U-1000P
    (r"^PinHeader_2x05_P1\.27mm_Vertical_SMD", 90),  # preview, C2935458
    (r"^PinHeader_1x05_P2\.54mm_Vertical", 90),      # preview, C492404
    (r"^JST_XH_B5B-XH-A", 180),                      # preview, C157991 (C144394, the 3-pin one, needs none)
]


# ---------------------------------------------------------------- inside KiCad's Python
def pcb_data(pcb, out_json, vcut_copy):
    """Footprint positions for the placement file, hole counts, and a copy of the board with the V-cut
    lines moved onto the outline layer (only if the board has any)."""
    import wx
    _app = wx.App(False)
    import pcbnew
    b = pcbnew.LoadBoard(pcb)
    mm = pcbnew.ToMM
    parts = []
    for f in b.GetFootprints():
        pads = [p for p in f.Pads() if p.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH and p.IsOnCopperLayer()]
        if pads:                                   # centre of the soldered pads, as JLCPCB's plugins use
            bb = pads[0].GetBoundingBox()
            for p in pads[1:]:
                bb.Merge(p.GetBoundingBox())
            c = bb.GetCenter()
        else:
            c = f.GetPosition()
        a = f.GetAttributes()
        parts.append({
            "ref": f.GetReference(), "value": f.GetValue(), "footprint": str(f.GetFPID().GetLibItemName()),
            "bottom": f.GetLayer() == pcbnew.B_Cu, "x": mm(c.x), "y": mm(c.y),
            "rot": f.GetOrientation().AsDegrees(), "dnp": f.IsDNP(),
            "no_pos": bool(a & pcbnew.FP_EXCLUDE_FROM_POS_FILES), "no_bom": bool(a & pcbnew.FP_EXCLUDE_FROM_BOM),
            "tht": any(p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH for p in f.Pads())})
    vias = sum(1 for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T)
    holes = sum(1 for f in b.GetFootprints() for p in f.Pads() if p.GetDrillSize().x > 0)
    box = b.GetBoardEdgesBoundingBox()
    cuts = [d for d in b.GetDrawings()
            if d.GetClass() == "PCB_SHAPE" and b.GetLayerName(d.GetLayer()) == VCUT_LAYER]
    for d in cuts:
        d.SetLayer(pcbnew.Edge_Cuts)
    if cuts:
        pcbnew.SaveBoard(vcut_copy, b)
    json.dump({"parts": parts, "vias": vias, "holes": holes, "vcuts": len(cuts),
               "size": [mm(box.GetWidth()), mm(box.GetHeight())]}, open(out_json, "w"))


# ---------------------------------------------------------------- checks
def drc(board):
    pcb = os.path.join(ROOT, "hardware", board, board + ".kicad_pcb")
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "d.json")
        subprocess.run([KICAD_CLI, "pcb", "drc", "--format", "json", "--severity-all", "--schematic-parity",
                        "-o", out, pcb], capture_output=True)
        d = json.load(open(out))
    bad = [v for v in d["violations"] if v["type"] not in ACCEPTED]
    # a panel of separate boards has one ground per board: those are not connected to each other
    open_ = [u for u in d["unconnected_items"]
             if not all("Zone [GND]" in i["description"] for i in u["items"])]
    split = len(d["unconnected_items"]) - len(open_)
    parity = d.get("schematic_parity", [])
    return bad, open_, parity, split, len(d["violations"]) - len(bad)


# ---------------------------------------------------------------- bill of materials
def bom_rows(board):
    """(value, footprint, lcsc, [refs]) per line, from the same board definition the schematic comes from."""
    import bom
    rows = importlib.import_module(board).s.bom
    groups = {}
    for r in rows:
        if r["ref"].startswith(bom.NOT_PARTS) or r["dnp"]:
            continue
        lcsc = r["lcsc"] or bom.GENERIC.get((r["lib_id"], r["value"]), "")
        if not lcsc:
            raise SystemExit(f"{board} {r['ref']} ({r['value']}): no JLCPCB part number")
        # One line per part number: JLCPCB will not take the same part on two lines (the RESET and
        # BOOT buttons are one part with two schematic values)
        g = groups.setdefault((lcsc, r["footprint"].split(":")[-1]), {"values": [], "refs": []})
        g["refs"].append(r["ref"])
        if r["value"] not in g["values"]:
            g["values"].append(r["value"])
    key = lambda ref: (re.sub(r"\d+", "", ref), int(re.sub(r"\D", "", ref) or 0))
    return sorted(((" / ".join(g["values"]), fp, lcsc, sorted(g["refs"], key=key)) for (lcsc, fp), g in groups.items()),
                  key=lambda row: key(row[3][0]))


def rotation(part):
    rot = part["rot"]
    if part["bottom"]:
        rot = 180.0 - rot                  # JLCPCB wants the angle as seen from above the part
    for pattern, fix in ROTATION:
        if re.search(pattern, part["footprint"]):
            rot += fix
            break
    return rot % 360.0


# ---------------------------------------------------------------- one board
def build(board):
    pcb = os.path.join(ROOT, "hardware", board, board + ".kicad_pcb")
    bad, open_, parity, split, accepted = drc(board)
    if bad or open_ or parity:
        for v in bad:
            print("   DRC:", v["type"], "|", " / ".join(i["description"][:60] for i in v["items"]))
        for u in open_:
            print("   unconnected:", " / ".join(i["description"][:60] for i in u["items"]))
        for p in parity:
            print("   schematic:", p.get("description", p)[:100])
        raise SystemExit(f"{board}: not clean, no files written")
    note = f", {split} separate ground areas (one per V-cut strip)" if split else ""
    print(f"{board}: DRC clean ({accepted} accepted silkscreen flags{note}), matches its schematic")

    out = os.path.join(OUT, board)
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    with tempfile.TemporaryDirectory() as tmp:
        data_json, vcopy = os.path.join(tmp, "d.json"), os.path.join(tmp, board + ".kicad_pcb")
        subprocess.run([KICAD_PY, os.path.abspath(__file__), "--pcb-data", pcb, data_json, vcopy],
                       check=True, capture_output=True)
        data = json.load(open(data_json))
        src = vcopy if data["vcuts"] else pcb
        g = os.path.join(tmp, "gerbers")
        os.makedirs(g)
        # JLCPCB's KiCad guide: Protel extensions, mask subtracted from silkscreen, zones checked;
        # its recommended plugin also turns the X2 extensions off.
        subprocess.run([KICAD_CLI, "pcb", "export", "gerbers", "-o", g + "/", "--layers", LAYERS,
                        "--subtract-soldermask", "--no-x2", "--no-netlist", "--check-zones", src],
                       check=True, capture_output=True)
        # ... drill: Excellon, millimetres, decimal, absolute origin, alternate mode for oval holes
        subprocess.run([KICAD_CLI, "pcb", "export", "drill", "-o", g + "/", "--format", "excellon",
                        "--drill-origin", "absolute", "--excellon-zeros-format", "decimal",
                        "--excellon-oval-format", "alternate", "--excellon-units", "mm",
                        "--excellon-separate-th", "--generate-map", "--map-format", "gerberx2", src],
                       check=True, capture_output=True)
        files = sorted(f for f in os.listdir(g) if not f.endswith(".gbrjob"))
        hits = 0
        for f in files:
            if f.endswith(".drl"):
                hits += sum(1 for line in open(os.path.join(g, f)) if re.match(r"^X-?[\d.]+Y-?[\d.]+", line))
        want = {".gtl", ".g1", ".g2", ".gbl", ".gtp", ".gbp", ".gto", ".gbo", ".gts", ".gbs", ".gm1"}
        have = {os.path.splitext(f)[1].lower() for f in files}
        if not want <= have:
            raise SystemExit(f"{board}: Gerber set incomplete, missing {sorted(want - have)} (have {sorted(have)})")
        if hits != data["vias"] + data["holes"]:
            raise SystemExit(f"{board}: {hits} drill hits but {data['vias']} vias + {data['holes']} pad holes")
        zpath = os.path.join(out, board + "_gerbers.zip")
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for f in files:
                if not f.endswith(".gbrjob"):
                    z.write(os.path.join(g, f), f)
    print(f"   {os.path.relpath(zpath, ROOT)}: {len(files)} files, board {data['size'][0]:.0f} x {data['size'][1]:.0f} mm, "
          f"{hits} holes" + (f", {data['vcuts']} V-cut lines on the outline layer" if data["vcuts"] else ""))

    rows = bom_rows(board)
    with open(os.path.join(out, board + "_bom.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for value, fp, lcsc, refs in rows:
            w.writerow([value, ",".join(refs), fp, lcsc])
    fitted = {r for _, _, _, refs in rows for r in refs}
    on_board = {p["ref"]: p for p in data["parts"]}
    missing = sorted(fitted - set(on_board))
    import bom
    extra = sorted(r for r, p in on_board.items() if r not in fitted and not r.startswith(bom.NOT_PARTS)
                   and not (p["dnp"] or p["no_pos"] or p["no_bom"]))
    if missing or extra:
        raise SystemExit(f"{board}: BOM and board disagree; in the BOM only {missing}, on the board only {extra}")
    sides = set()
    with open(os.path.join(out, board + "_cpl.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        for ref in sorted(fitted, key=lambda r: (re.sub(r"\d+", "", r), int(re.sub(r"\D", "", r) or 0))):
            p = on_board[ref]
            sides.add("Bottom" if p["bottom"] else "Top")
            # KiCad's y axis points down the board; Gerber and placement files have it pointing up
            w.writerow([ref, f"{p['x']:.4f}", f"{-p['y']:.4f}", "Bottom" if p["bottom"] else "Top", f"{rotation(p):g}"])
    tht = sorted((r for r in fitted if on_board[r]["tht"]), key=lambda r: (re.sub(r"\d+", "", r), int(re.sub(r"\D", "", r) or 0)))
    print(f"   BOM {len(rows)} lines, placement {len(fitted)} parts on the {' and '.join(sorted(sides)).lower()} side; "
          f"{len(tht)} with through-hole pins ({', '.join(tht)})")
    return rows


# ---------------------------------------------------------------- stock
def jlc(lcsc):
    """Today's entry for one part from JLCPCB's parts search (the one its website uses)."""
    req = urllib.request.Request(
        "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList/v2",
        data=json.dumps({"keyword": lcsc, "currentPage": 1, "pageSize": 10}).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                found = (json.load(r).get("data") or {}).get("componentPageInfo", {}).get("list") or []
            return next((e for e in found if e.get("componentCode") == lcsc), None)
        except Exception as e:                      # network trouble: try again, then report it
            err = e
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"{lcsc}: {err}")


def stock(all_rows, qty):
    """Check every part against the quantity needed to assemble qty of each board."""
    need, used = {}, {}
    for board, rows in all_rows.items():
        for value, fp, lcsc, refs in rows:
            need[lcsc] = need.get(lcsc, 0) + len(refs) * qty
            used.setdefault(lcsc, (value, fp, set()))[2].add(board)
    today = datetime.date.today().isoformat()
    print(f"\nJLCPCB stock on {today}, to assemble {qty} of each board ({len(need)} part numbers):")
    lines, problems, total, extended = [], [], 0.0, {b: set() for b in all_rows}
    for lcsc in sorted(need, key=lambda c: int(c[1:])):
        value, fp, boards = used[lcsc]
        try:
            e = jlc(lcsc)
        except RuntimeError as err:
            problems.append(f"{lcsc} {value}: lookup failed ({err})")
            lines.append([lcsc, value, fp, "", need[lcsc], "", "", "", "lookup failed"])
            continue
        if e is None:
            problems.append(f"{lcsc} {value}: not in JLCPCB's parts library")
            lines.append([lcsc, value, fp, "", need[lcsc], "", "", "", "not found"])
            continue
        have = int(e.get("stockCount") or 0)
        basic = e.get("componentLibraryType") == "base"
        tiers = e.get("componentPrices") or []
        price = next((t["productPrice"] for t in tiers
                      if t["startNumber"] <= need[lcsc] and (t["endNumber"] == -1 or need[lcsc] <= t["endNumber"])),
                     tiers[0]["productPrice"] if tiers else 0.0)
        total += price * need[lcsc]
        if not basic:
            for b in boards:
                extended[b].add(lcsc)
        state = "ok"
        if have < need[lcsc]:
            state = "NOT ENOUGH"
            problems.append(f"{lcsc} {e.get('componentModelEn')} ({value}): need {need[lcsc]}, stock {have}")
        elif have < 3 * need[lcsc]:
            state = "low"
            problems.append(f"{lcsc} {e.get('componentModelEn')} ({value}): need {need[lcsc]}, stock only {have}")
        lines.append([lcsc, value, fp, e.get("componentModelEn", ""), need[lcsc], have,
                      "Basic" if basic else "Extended", f"{price:.4f}", state])
        time.sleep(0.25)
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "stock.csv")
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow([f"JLCPCB stock checked {today}, for {qty} of each board"])
        w.writerow(["LCSC Part #", "Value", "Footprint", "Mfr Part", "Needed", "Stock", "Library", "Unit price USD", "State"])
        w.writerows(lines)
    fees = 3.0 * sum(len(v) for v in extended.values())
    print(f"   parts ${total:.2f}; extended-part fees ${fees:.0f} if the boards are three orders "
          f"({', '.join(f'{b} {len(v)}' for b, v in extended.items())} types at $3)")
    worst = sorted((l for l in lines if isinstance(l[5], int)), key=lambda l: l[5] / max(l[4], 1))[:5]
    print("   tightest: " + "; ".join(f"{l[3] or l[1]} {l[5]} in stock for {l[4]}" for l in worst))
    print("   " + ("PROBLEMS:\n      " + "\n      ".join(problems) if problems else "every part is in stock at three times the need or more"))
    print(f"   {os.path.relpath(path, ROOT)}")
    return problems


def main(argv):
    sys.path.insert(0, HERE)
    qty = int(argv[argv.index("--qty") + 1]) if "--qty" in argv else 2
    boards = [a for a in argv if a in BOARDS] or BOARDS
    if "--stock-only" in argv:
        rows = {b: bom_rows(b) for b in boards}
    else:
        rows = {b: build(b) for b in boards}
    if "--no-stock" not in argv:
        stock(rows, qty)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--pcb-data":
        pcb_data(*sys.argv[2:5])
    else:
        main(sys.argv[1:])
