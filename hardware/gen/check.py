"""Compare a board definition with the netlist KiCad exports from its schematic.

Every net in the board file must be exactly one KiCad net, with no other
specified pins on it. A net that KiCad names must carry the board file's name;
wired nets with no label get KiCad's automatic name and pass.

Run:  python3 hardware/gen/check.py array_board
"""
import importlib
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

KICAD_CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"


def main(board):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    mod = importlib.import_module(board)
    sch = mod.s.write(mod.OUT)
    with tempfile.TemporaryDirectory() as tmp:
        xml = os.path.join(tmp, "net.xml")
        subprocess.run([KICAD_CLI, "sch", "export", "netlist", "--format", "kicadxml", "-o", xml, sch],
                       check=True, capture_output=True)
        root = ET.parse(xml).getroot()
    comps = {c.get("ref") for c in root.iter("comp")}
    actual = {}
    for net in root.iter("net"):
        for node in net.iter("node"):
            actual[(node.get("ref"), node.get("pin"))] = net.get("name").lstrip("/")
    want = {}
    for (ref, pin), net in mod.s.netmap.items():
        if not ref.startswith("#"):
            want.setdefault(net, set()).add((ref, pin))
    members = {}
    for key, name in actual.items():
        members.setdefault(name, set()).add(key)
    errors = 0
    for net, pins in sorted(want.items(), key=lambda kv: str(kv[0])):
        if net is None:                                  # no-connect: each pin on its own
            for key in pins:
                got = actual.get(key)
                if got and not got.startswith("unconnected-") and len(members[got] & set(mod.s.netmap)) > 1:
                    errors += 1
                    print(f"MISMATCH {key}: marked no-connect but on {got}")
            continue
        got = {actual.get(k) for k in pins}
        if len(got) != 1 or None in got:
            errors += 1
            print(f"MISMATCH {net}: pins split across {sorted(map(str, got))}")
            continue
        name = got.pop()
        extra = {k for k in members[name] if k in mod.s.netmap and k not in pins}
        if extra:
            errors += 1
            print(f"MISMATCH {net}: also joined to {sorted(extra)} (net {name})")
        if not name.startswith("Net-(") and name != net:
            errors += 1
            print(f"MISMATCH {net}: KiCad names it {name}")
    named = sum(1 for n in want if n and not any(actual.get(k, "").startswith("Net-(") for k in want[n]))
    print(f"{len(comps)} components, {len(want) - (None in want)} nets ({named} named), "
          f"{len(mod.s.netmap)} pins specified, {errors} mismatches")
    return errors


if __name__ == "__main__":
    sys.exit(1 if main(sys.argv[1]) else 0)
