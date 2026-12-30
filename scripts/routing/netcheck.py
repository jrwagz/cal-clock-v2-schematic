# SPDX-License-Identifier: CERN-OHL-P-2.0
"""Compare the schematic netlist and the board pin by pin with netlist-check.txt.

Exits 1 on any mismatch.
Usage (normally via run.py): netcheck.py netlist-check.txt schematic.net board.kicad_pcb
"""

import collections
import re
import sys

import pcbnew

exp = {}
nc = set()
bad = False
for l in open(sys.argv[1]):
    m = re.match(r"(\S+): (.*)", l.strip())
    if m:
        s = {x for x in m[2].split(", ") if not x.startswith("#")}
        if m[1] == "NC":
            nc = s
        else:
            exp[m[1]] = s
sch = collections.defaultdict(set)
t = open(sys.argv[2]).read()
for blk in re.split(r"\(net\s", t[t.index("(nets") :])[1:]:
    n = re.search(r'\(name "([^"]*)"', blk)[1].lstrip("/")
    for r, p in re.findall(r'\(node\s+\(ref "([^"]+)"\)\s+\(pin "([^"]+)"', blk):
        sch[n].add(r + "." + p)
b = pcbnew.LoadBoard(sys.argv[3]) or sys.exit(f"KiCad cannot load {sys.argv[3]}")
brd = collections.defaultdict(set)
for f in b.GetFootprints():
    for q in f.Pads():
        if q.GetNetname():
            brd[q.GetNetname().lstrip("/")].add(f.GetReference() + "." + q.GetNumber())
for nm, g in (("schematic", sch), ("board", brd)):
    u = set().union(*[v for k, v in g.items() if k.startswith("unconnected-")])
    g = {k: v for k, v in g.items() if not k.startswith("unconnected-")}
    diff = {k: g.get(k, set()) ^ exp.get(k, set()) for k in set(g) | set(exp) if g.get(k, set()) != exp.get(k, set())}
    bad |= bool(diff or u ^ nc)
    print(nm, "nets", len(g), "pins", sum(map(len, g.values())), "NC", len(u), "mismatch", diff or u ^ nc or "none")
sys.exit(bad)
