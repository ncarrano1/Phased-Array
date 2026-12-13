"""Print the latest AEDT messages for the patch design (read-only).

    sim/hfss/vm.sh sim/hfss/aedt_messages.py [count]
"""
import sys

import aedt_tools as t

n = int(sys.argv[1]) if len(sys.argv) > 1 else 15
app = t.connect("patch_script")
try:
    msgs = list(app.odesktop.GetMessages(app.project_name, "patch_script", 0))
    for m in msgs[-n:]:
        print(m.strip())
finally:
    t.release(app)
