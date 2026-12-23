# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Stage 3b: add the tracks and vias from route.js to the board.

Usage (normally via run.py): grid_import.py in.kicad_pcb tracks.json out.kicad_pcb
"""

import json
import sys

from common import B_Cu, F_Cu, Board

B = Board(sys.argv[1])
for s in json.load(open(sys.argv[2])):
    if "via" in s:
        B.via(s["net"], *s["via"])
    else:
        B.track(s["net"], s["w"], [s["a"], s["b"]], [F_Cu, B_Cu][s["l"]])
B.save(sys.argv[3])
