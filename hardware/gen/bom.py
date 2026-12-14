"""Bill of materials with JLCPCB part numbers, stock and price.

Run:  python3 hardware/gen/bom.py
Writes hardware/bom/<board>_bom.csv in JLCPCB's upload format and prints a cost summary.
Stock and price come from the local JLCPCB database snapshot, so recheck before ordering.
"""
import csv
import importlib
import json
import os
import sqlite3
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.expanduser("~/Library/Application Support/kicad-mcp/jlcpcb_parts.db")
BOARDS = {"array_board": 2, "detector_board": 2, "coupons": 2}     # assembled quantity of each
NOT_PARTS = ("TL", "AE", "TP")                                     # printed copper and test pads

# Generic parts: (symbol, value) -> JLCPCB part number
GENERIC = {
    ("Device:R_US", "0R"): "C17168", ("Device:R_US", "33"): "C25105", ("Device:R_US", "45.3"): "C2076872",
    ("Device:R_US", "49.9"): "C25120", ("Device:R_US", "52.3"): "C276179", ("Device:R_US", "100"): "C25076",
    ("Device:R_US", "130"): "C477610", ("Device:R_US", "330"): "C25104", ("Device:R_US", "499"): "C2960788",
    ("Device:R_US", "1k"): "C11702", ("Device:R_US", "1.3k"): "C2909308", ("Device:R_US", "5.1k"): "C25905",
    ("Device:R_US", "10k"): "C25744",
    ("Device:C", "10p"): "C32949", ("Device:C", "100p"): "C1546", ("Device:C", "390p"): "C2168577",
    ("Device:C", "1n"): "C1523", ("Device:C", "1.8n"): "C385028", ("Device:C", "10n"): "C15195",
    ("Device:C", "27n"): "C162433", ("Device:C", "100n"): "C307331", ("Device:C", "1u"): "C52923",
    ("Device:C", "4.7u"): "C19666", ("Device:C", "10u"): "C15850",
    ("Device:FerriteBead", "600R@100MHz"): "C1002",
    ("Device:FerriteBead", "120R@100MHz 2A"): "C14709", ("Device:Polyfuse", "500mA hold"): "C69688",
    ("Device:LED", "RED"): "C2286", ("Device:LED", "WHITE"): "C2290", ("Device:L", "18n"): "C82917",
    ("Switch:SW_Push", "RESET"): "C231329", ("Switch:SW_Push", "BOOT (USB DFU)"): "C231329",
    ("Connector:Conn_Coaxial", "SMA vertical"): "C496549",
    ("Connector_Generic:Conn_02x05_Odd_Even", "SWD 2x5 1.27mm"): "C2935458",
    ("Connector_Generic:Conn_01x03", "HOME sensor"): "C144394",
    ("Connector_Generic:Conn_01x05", "Coupon control"): "C492404",
    ("Connector_Generic:Conn_01x05", "Control"): "C492404",
    ("Power_Protection:USBLC6-2SC6", "USBLC6-2SC6"): "C7519",
}
# Parts confirmed on jlcpcb.com but missing from the local snapshot: (mfr part, price, stock, date checked)
LIVE = {"C6250847": ("PE44820B-X", 19.3993, 98, "2026-12-12")}


def lookup(db, lcsc):
    if lcsc in LIVE:
        mpn, price, stock, when = LIVE[lcsc]
        return {"mpn": mpn, "type": "Extended", "stock": stock, "price": price, "src": f"jlcpcb.com {when}"}
    row = db.execute("select mfr_part, library_type, stock, price_json from components where lcsc=?", (lcsc,)).fetchone()
    if not row:
        return None
    return {"mpn": row[0], "type": row[1], "stock": row[2], "price": json.loads(row[3])[0]["price"], "src": "local snapshot"}


def main():
    sys.path.insert(0, HERE)
    db = sqlite3.connect(DB)
    os.makedirs(os.path.join(HERE, "..", "bom"), exist_ok=True)
    need = defaultdict(int)
    info = {}
    extended_per_board = {}
    problems = []
    for board, qty in BOARDS.items():
        rows = importlib.import_module(board).s.bom
        groups = defaultdict(list)
        for r in rows:
            if r["ref"].startswith(NOT_PARTS) or r["dnp"]:
                continue
            lcsc = r["lcsc"] or GENERIC.get((r["lib_id"], r["value"]), "")
            if not lcsc:
                problems.append(f"{board} {r['ref']} ({r['value']}): no part number")
            groups[(r["value"], r["footprint"], lcsc)].append(r["ref"])
        path = os.path.join(HERE, "..", "bom", f"{board}_bom.csv")
        cost, ext = 0.0, set()
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #", "Mfr Part", "Library", "Unit price USD", "Stock"])
            for (value, fp, lcsc), refs in sorted(groups.items(), key=lambda kv: kv[1][0]):
                part = lookup(db, lcsc) if lcsc else None
                if lcsc and not part:
                    problems.append(f"{board} {refs[0]}: {lcsc} not in the database")
                if part:
                    info[lcsc] = part
                    need[lcsc] += len(refs) * qty
                    cost += part["price"] * len(refs)
                    if part["type"] != "Basic":
                        ext.add(lcsc)
                w.writerow([value, ",".join(refs), fp.split(":")[-1], lcsc] +
                           ([part["mpn"], part["type"], f"{part['price']:.4f}", part["stock"]] if part else ["", "", "", ""]))
        extended_per_board[board] = ext
        print(f"{board}: {len(rows)} symbols, {len(groups)} line items, parts ${cost:.2f} per board, "
              f"{len(ext)} extended part types -> {os.path.relpath(path)}")
    parts_total = sum(info[k]["price"] * n for k, n in need.items())
    ext_fees = 3.0 * sum(len(v) for v in extended_per_board.values())
    print(f"\nParts for {BOARDS}: ${parts_total:.2f}")
    print(f"Extended-part fees at $3 per type per order: ${ext_fees:.2f}")
    print("\nStock below three times the need:")
    for k, n in sorted(need.items()):
        if info[k]["stock"] < 3 * n:
            print(f"  {k} {info[k]['mpn']}: need {n}, stock {info[k]['stock']} ({info[k]['src']})")
    print("\nMost expensive lines:")
    for k, n in sorted(need.items(), key=lambda kv: -info[kv[0]]["price"] * kv[1])[:6]:
        print(f"  {info[k]['mpn']}: {n} x ${info[k]['price']:.2f} = ${info[k]['price'] * n:.2f}")
    print("\nProblems:", problems or "none")


if __name__ == "__main__":
    main()
