#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# ///
"""From a placement to a routed two-layer board, without coordinates drawn by hand. See scripts/routing/auto/README.md.

  KRT=... KRT_PYTHON=... uv run scripts/routing/auto/route.py PLACED.kicad_pcb OUT_DIR [--config FILE] [--work DIR]

PLACED is not changed. All copper of its nets is left out: tracks, vias and pours. The best board becomes
OUT_DIR/calclock.kicad_pcb, with OUT_DIR/N/ for each set of prices. Exits 1 if a check fails on the best board.
"""

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROUTING = HERE.parent
ROOT = ROUTING.parent.parent
sys.path.insert(0, str(ROUTING.parent))
import check as gate  # noqa: E402
import fab_outputs  # noqa: E402
from check import KPY, run  # noqa: E402
from sexpr import kids, props, sexpr  # noqa: E402

sys.path.insert(0, str(ROUTING.parent / "score"))
from parts import BUTTONS, CAP_PINS  # noqa: E402
from report import CHECKS  # noqa: E402

AT_ONCE = 3  # boards: each is one busy core while it is routed, and three while it is judged
VIA_LABEL = next(c["label"] for c in CHECKS if c["key"] == "cap_gnd_vias")
NOT_A_PAIR = ("failed_diff_pairs", "partial_diff_pairs", "single_ended_diff_pairs", "uncoupled_diff_pairs", "member_incomplete_pairs")


def project(folder, *stems):
    """KiCad finds the net classes and rules by the name of the board. Opening a board rewrites its project file."""
    for ext in ("kicad_pro", "kicad_dru"):
        for stem in stems:
            shutil.copy(ROOT / f"calclock.{ext}", folder / f"{stem}.{ext}")


def left_open(text):
    """The nets that KiCadRoutingTools could not finish, from its own summary. Its last word counts."""
    nets = None
    for line in text.splitlines():
        if line.startswith(("JSON_SUMMARY:", "JSON_SUMMARY_MIN:")):
            s = json.loads(line.split(":", 1)[1])
            pads = s.get("pad_pairs_open") or []  # a list in the long summary, names in the short one, or null
            nets = {*(pads["nets"] if isinstance(pads, dict) else (p["net"] for p in pads)), *(s.get("failed_single") or [])}
            nets |= {n for k in NOT_A_PAIR for n in s.get(k) or []} | {m["net_name"] for m in s.get("failed_multipoint") or []}
    return ["no summary"] if nets is None else sorted(nets)


def supplies(config, with_signals):
    """The supplies that route.js routes together with the signals, or those that are routed before them."""
    return {n: s for n, s in config["supplies"].items() if s.get("with_signals", False) == with_signals}


def options(config, change):
    """The options of route.js for one try: its noise rules are added, its other keys replace those of `signals`."""
    s = config["signals"] | change
    wide = [{"nets": f"^{re.escape(n)}$", "w": v["width"], "c": s["track"]["c"], "twin": v.get("twin", False)} for n, v in supplies(config, True).items()]
    if "near" in s:  # each supply capacitor and the pin it serves, as the score lists them
        s["near"] = {"pairs": [[cap, pin] for cap, pin, *_ in CAP_PINS]} | s["near"]
    if s.get("through"):  # each button, the pad of its clamp and the pin of the processor, as the check of the clamps lists them
        s["through"] = [[button, f"{clamp}.1", chip] for button, clamp, chip in BUTTONS]
    return s | {"noise": config["signals"]["noise"] + change.get("noise", []), "classes": wide + s["classes"]}


def outside_steps(c):
    """(name, program of KiCadRoutingTools, its arguments, nets that get no fence)"""
    pair, first, front = c["pair"], supplies(c, False), c["front"]
    size = "--clearance 0.2 --via-size 0.6 --via-drill 0.3 --grid-step 0.1 --escalation board --layers F.Cu B.Cu".split()
    track = [*"--no-bga-zones --track-width 0.2 --class-track-widths --same-net-pad-clearance 0.1 --keep-input-copper".split(), *size]
    track += ["--via-cost", c["via_cost"], "--power-nets", *first, "--power-nets-widths", *(s["width"] for s in first.values())]
    ours = [*pair["nets"], *first, "GND"]
    done = lambda *nets: ["!" + n for n in ("GND", *nets)]  # without this the tool rips finished nets
    front_only = ["--layer-costs", 1, -1]
    return {
        "pair": ("route_diff.py", ["--nets", *pair["nets"], "--track-width", pair["width"], "--diff-pair-gap", pair["gap"], *size,
                                   *front_only, "--diff-pair-intra-match"], ours),
        "front": ("route.py", ["--nets", *front, *done(*pair["nets"]), *track, *front_only], [*ours, *front]),
        "supplies": ("route.py", ["--nets", *first, *done(*pair["nets"], *front), *track, "--layer-costs", 1, c["back_cost"]], ours),
    }  # fmt: skip


class Chain:
    def __init__(self, config, config_file, work):
        self.c, self.file, self.work = config, config_file, work
        self.steps = outside_steps(config)
        work.mkdir(parents=True, exist_ok=True)

    def copper(self, *args):
        project(self.work, *(Path(a).stem for a in args if str(a).endswith(".kicad_pcb")))
        text = run(KPY, HERE / "copper.py", *args)[1]
        if text:
            print(text, flush=True)

    def outside(self, name, src):
        """Route with KiCadRoutingTools behind the longest fences that leave every net a way. 0 is no fence."""
        program, args, free = self.steps[name]
        fenced, routed, dst = (self.work / f"{name}{s}.kicad_pcb" for s in ("-fenced", "-routed", ""))
        best, t = None, time.time()
        for longest in self.c["fence"]:
            guard = ["--pair", *self.c["pair"]["nets"]] if name == "supplies" else []
            self.copper("fence", src, fenced, longest, *guard, *free)
            project(self.work, fenced.stem, routed.stem)
            routed.unlink(missing_ok=True)
            tool = [*shlex.split(os.environ.get("KRT_WRAP", "")), os.environ["KRT_PYTHON"], "-X", "utf8"]
            cmd = [*tool, Path(os.environ["KRT"]).resolve() / "py_router" / program, fenced, routed, *args]
            p = subprocess.run([str(x) for x in cmd], capture_output=True, text=True, cwd="/")
            (self.work / f"{name}-{longest}.log").write_text(p.stdout + p.stderr)
            if not routed.exists():
                continue
            nets = left_open(p.stdout)
            if best is None or len(nets) < len(best[1]):
                best = longest, nets
                self.copper("take", src, routed, dst)
            if not nets:
                break
        if best is None:
            sys.exit(f"{name}: KiCadRoutingTools wrote no board, see {self.work}/{name}-*.log")
        print(f"{name}: {time.time() - t:.0f} s, fences up to {best[0]} mm" + (f", LEFT OPEN: {', '.join(best[1])}" if best[1] else ""), flush=True)
        return dst

    def start(self, placed, *early):
        """What all tries of a round share: the pair first, because it has the least freedom, then ground vias and supplies.
        "early": the second vias of VIA_PADS too, before the signals can take their room."""
        empty, ground = self.work / "empty.kicad_pcb", self.work / "ground.kicad_pcb"
        shutil.copy(placed, self.work / "placed.kicad_pcb")
        self.copper("clear", self.work / "placed.kicad_pcb", empty)
        self.copper("ground", self.file, self.outside("pair", empty), ground, *early)
        twins = self.work / "twins.kicad_pcb"
        self.copper("twins", self.file, self.outside("supplies", self.outside("front", ground)), twins)
        return twins

    def finish(self, supplied, i, folder):
        """Signals, pours and stitching with one set of prices, in a folder of its own."""
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        items, tracks, opts = (folder / f"{n}.json" for n in ("items", "tracks", "options"))
        signals, poured, board = (folder / f"{n}.kicad_pcb" for n in ("signals", "poured", "calclock"))
        shutil.copy(supplied, folder / "supplied.kicad_pcb")
        project(folder, "supplied", signals.stem, poured.stem, board.stem)
        opts.write_text(json.dumps(options(self.c, self.c["tries"][i]), indent=1))
        run(KPY, ROUTING / "grid_export.py", folder / "supplied.kicad_pcb", items)
        text = run("node", ROUTING / "route.js", items, tracks, opts, check=False)[1]  # an incomplete board is judged too
        run(KPY, ROUTING / "grid_import.py", folder / "supplied.kicad_pcb", tracks, signals)
        run(KPY, HERE / "copper.py", "pours", self.file, signals, poured, self.work / "placed.kicad_pcb")
        text += "\n" + run(KPY, ROUTING / "stitch.py", poured, board, "--avoid-names", "--cut-necks", "--islands", "--beside", self.c["ground"]["beside"])[1]
        (folder / "route.txt").write_text(text)
        return board


PLOT = "import sys; sys.path.insert(0, sys.argv[1]); from pathlib import Path; from fab_outputs import plot; plot(Path(sys.argv[2]))"


def fab(board):
    """The findings of fab_check.py on the order files of a board. They go to `production` beside it."""
    files = board.parent / "production"
    shutil.rmtree(files, ignore_errors=True)
    code, text = run(sys.executable, "-c", PLOT, ROUTING.parent, board, check=False)  # its own process: plot() changes the folder
    if not code:
        code, text = run("uv", "run", "-q", ROUTING.parent / "fab_check.py", files / "calclock.zip", check=False)
    rows = re.findall(r"^FAIL +(.+?)  +at least.*\n((?: {7}.*\n?)*)", text, re.M)
    return [f"{rule}: {line.strip()}" for rule, lines in rows for line in lines.splitlines()] or ([text] if code else [])


# For choosing a route only. The report still shows every missed goal.
GOAL_FLOORS = {"bare_pct": 0.2, "cut_mm": 1, "tight_mm": 0.5, "edge_mm": 1, "noise_fast_pct": 6}


def ranking_goals(values):
    """Count a near miss as a tie. All five goals are upper bounds."""
    points = 0
    for spec in CHECKS:
        if spec["goal"] is None:
            continue
        key = spec["key"]
        value = values.get(key)
        if value is not None and value < spec["goal"][1] + GOAL_FLOORS[key]:
            points += 1
    return points


def judge(board):
    """({check: number of findings}, ranking points, goals met, share of the limits in %), by the checks of this repository."""
    folder = board.parent
    project(folder, board.stem)
    shutil.copy(ROOT / "fp-lib-table", folder)
    shutil.copytree(ROOT / "CalClock.pretty", folder / "CalClock.pretty", dirs_exist_ok=True)
    jobs = {
        "DRC": lambda: gate.drc(board, parity=False),
        "PANEL": lambda: gate.panel(board),
        "PADS": lambda: gate.pads(board),
        "COPPER": lambda: gate.copper(board),
        "PATHS": lambda: gate.paths(board),
        "LAYOUT": lambda: gate.layout(board),
        "FAB": lambda: fab(board),
    }
    with ThreadPoolExecutor(3) as pool:
        score = pool.submit(run, "uv", "run", "-q", ROUTING.parent / "score/report.py", "--board", board, "--out", folder, check=False)
        found = dict(zip(jobs, pool.map(lambda f: f(), jobs.values())))
        code, text = run("uv", "run", "-q", ROUTING.parent / "constraints.py", board, check=False)
        score.result()
    # Only the router compares production boards without the sensor.
    missing = ("copper: U7.3 is not on the board:", "copper: U7.4 is not on the board:")
    if any(line.startswith(missing) for line in found["COPPER"]):
        refs = {props(f)["Reference"] for f in kids(sexpr(board.read_text()), "footprint")}
        if refs.isdisjoint({"U7", "C14"}):
            found["COPPER"] = [line for line in found["COPPER"] if not line.startswith(missing)]
    found["CONSTRAINTS"] = [l for l in text.splitlines() if l.startswith("BROKEN")] or ([text] if code else [])
    s = json.loads((folder / "score.json").read_text())
    found["SCORE"] = [f"{c['label']}: {c['value']}" for c in s["checks"] if c["limit_met"] is False]
    lines = [f"{k}: {len(v)} findings" + "".join(f"\n  {l}" for l in v) for k, v in found.items()]
    lines += [f"goal {'met   ' if c['goal_met'] else 'missed'} {c['label']}: {c['value']}" for c in s["checks"] if c["goal"] is not None]
    (folder / "judge.txt").write_text("\n".join(lines) + "\n")
    now = s["rank"]["now"]
    return {k: len(v) for k, v in found.items()}, ranking_goals(s["now"]), now["goals_met"], now["limits_used_pct"]


def rank(result):
    """Smaller is better: failed checks, findings, negative points and goals, share of the limits (None while nets are open)."""
    found, points, goals, used = result
    return sum(map(bool, found.values())), sum(found.values()), -points, -goals, 999 if used is None else used


def few_vias(folder):
    """True if a pad of VIA_PADS has fewer joined ground vias than the limit of the score."""
    checks = json.loads((folder / "score.json").read_text())["checks"]
    return any(c["label"] == VIA_LABEL and not c["limit_met"] for c in checks)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("placed", type=Path)
    a.add_argument("out", type=Path)
    a.add_argument("--config", type=Path, default=HERE / "calclock.json", help="the board file")
    a.add_argument("--work", type=Path, help="folder for the outside tool, if its sandbox needs a fixed one (default: OUT_DIR/work)")
    a = a.parse_args()
    if missing := [v for v in ("KRT", "KRT_PYTHON") if v not in os.environ]:
        sys.exit(f"Set {' and '.join(missing)}: see scripts/routing/auto/README.md")
    t, out = time.time(), a.out.resolve()
    config = json.loads(a.config.read_text())
    chain = Chain(config, a.config.resolve(), (a.work or out / "work").resolve())
    fab_outputs.TOOLS.mkdir(parents=True, exist_ok=True)
    fab_outputs.tool("Fabrication-Toolkit")  # here, so that the boards do not download it at the same time
    results, tries = [], len(config["tries"])
    best = lambda: min(range(len(results)), key=lambda i: rank(results[i]))
    for early in [], ["early"]:
        supplied, first = chain.start(a.placed, *early), len(results)
        with ThreadPoolExecutor(AT_ONCE) as pool:
            results += pool.map(lambda i: judge(chain.finish(supplied, i, out / str(first + i))), range(tries))
        if not few_vias(out / str(best())):
            break
    for i, (found, points, goals, used) in enumerate(results):
        bad = ", ".join(f"{k} {n}" for k, n in found.items() if n)
        print(f"try {i}: {'FAIL ' + bad if bad else f'all {len(found)} checks pass'}, {points} ranking points, {goals} goals met, {used} % of the limits")
    best = best()
    shutil.copy(out / str(best) / "calclock.kicad_pcb", out)
    project(out, "calclock")
    print(f"Best: try {best}, {time.time() - t:.0f} s. Result: {out / 'calclock.kicad_pcb'}\n" + (out / str(best) / "judge.txt").read_text())
    sys.exit(rank(results[best])[0] > 0)


if __name__ == "__main__":
    main()
