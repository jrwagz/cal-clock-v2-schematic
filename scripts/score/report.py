#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10,<3.15"
# dependencies = [
#   "shapely==2.1.2",
#   "numpy==2.2.6; python_version < '3.11'", "numpy==2.3.5; python_version >= '3.11'",
#   "scipy==1.15.3; python_version < '3.11'", "scipy==1.17.1; python_version >= '3.11'",
# ]
# ///
"""Measure the board, compare it with fixed limits and with another commit.

Usage:
  uv run scripts/score/report.py [--base REF] [--board FILE] [--out DIR]

The default board is calclock.kicad_pcb in the repository and the default
output folder is build/score. With --base, the calclock.kicad_pcb, .kicad_pro
and .kicad_dru files of that commit are taken with git show and measured with
the scripts in the working tree. Writes score.json and comment.md, prints
comment.md, and exits 0 even when a limit is missed. Needs KiCad 10.0.9 or
later. Exits 1 only when a board cannot be measured or REF does not exist.
"""

import argparse
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCRIPTS = HERE.parent
sys.path.insert(0, str(SCRIPTS))

from check import KPY, run  # noqa: E402

# The checks, in report order. A rule is (kind, number), or None for no rule.
CHECKS = (
    {"label": "Signals without facing ground", "key": "bare_pct", "limit": ("at most", 5), "goal": ("at most", 1.5), "unit": "%"},
    {"label": "Longest cut in the ground", "key": "cut_mm", "limit": ("at most", 15), "goal": ("at most", 7), "unit": "mm"},
    {"label": "Longest run with a gap below 0.25 mm", "key": "tight_mm", "limit": None, "goal": ("at most", 3), "unit": "mm"},
    {"label": "Largest piece of the ground plane", "key": "plane_pct", "limit": ("at least", 90), "goal": None, "unit": "%"},
    {"label": "Separate pieces of ground", "key": "ground_pieces", "limit": ("exactly", 1), "goal": None, "unit": ""},
    {"label": "Ground under the radio module", "key": "module_pct", "limit": ("at least", 90), "goal": None, "unit": "%"},
    # 20 mm is a proposal: 1/20 of a wavelength in FR-4 near 360 MHz, about the highest frequency in a 1 ns edge.
    {"label": "Longest board edge without a ground via", "key": "edge_mm", "limit": None, "goal": ("at most", 20), "unit": "mm"},
    # 1.0 mm is a proposal: Espressif's layout guide says "close" and gives no number.
    {"label": "Farthest ground via from a supply capacitor or its chip", "key": "cap_gnd_mm", "limit": ("at most", 1), "goal": None, "unit": "mm"},
    {"label": "Fewest joined ground vias at C2, C9, D1, U4 and U5", "key": "cap_gnd_vias", "limit": ("at least", 2), "goal": None, "unit": ""},
    # 2.5 is a choice: the board's worst is 2.1 (C12). A length in mm does not work: C2 stands 14 mm from its pin.
    {"label": "Longest way from a supply capacitor to its pin", "key": "cap_way", "limit": ("at most", 2.5), "goal": None, "unit": "times straight"},
    {"label": "USB without facing ground", "key": "usb_bare_mm", "limit": ("at most", 2), "goal": None, "unit": "mm"},
    {"label": "USB vias", "key": "usb_vias", "limit": ("at most", 0), "goal": None, "unit": ""},
    {"label": "Panel clock without facing ground", "key": "clk_bare_mm", "limit": ("at most", 2), "goal": None, "unit": "mm"},
    {"label": "Panel clock vias", "key": "clk_vias", "limit": ("at most", 1), "goal": None, "unit": ""},
    {"label": "Ground drop, J2 to J1", "key": "GND J2 to J1", "limit": ("at most", 10), "goal": None, "unit": "mV"},
    {"label": "Input drop, J1 to F1 at 2.5 A", "key": "VBUS J1 to F1 at 2.5 A", "limit": ("at most", 11.5), "goal": None, "unit": "mV"},
    {"label": "+5V drop, F1 to J2", "key": "+5V F1 to J2", "limit": ("at most", 10), "goal": None, "unit": "mV"},
    {"label": "+3V3 drop, U2 to U3", "key": "+3V3 U2 to U3", "limit": ("at most", 35), "goal": None, "unit": "mV"},
    {"label": "Topmost copper, y (antenna)", "key": "top_y", "limit": ("at least", 3), "goal": None, "unit": "mm"},
    {"label": "Worst crosstalk, typical edges", "key": "noise_pct", "limit": ("at most", 100), "goal": None, "unit": "%", "step": 1},
    {"label": "Worst crosstalk, fast edges", "key": "noise_fast_pct", "limit": None, "goal": ("at most", 60), "unit": "%", "step": 1},
    {"label": "Panel clock crosstalk, fast edges", "key": "noise_clock_fast_pct", "limit": ("at most", 100), "goal": None, "unit": "%", "step": 1},
    {"label": "Latch crosstalk, fast edges", "key": "noise_latch_fast_pct", "limit": ("at most", 100), "goal": None, "unit": "%", "step": 1},
)
BY_LABEL = {c["label"]: c for c in CHECKS}
DROP_CASES = ("GND J2 to J1", "VBUS J1 to F1 at 2.5 A", "+5V F1 to J2", "+3V3 U2 to U3")
FACTS = (
    ("Copper layers", "layers"),
    ("Board size", "board_mm"),
    ("Logo space", "logo_mm"),
    ("Vias", "vias"),
    ("Signal length", "signal_mm"),
    ("Track on the back without ground", "back_mm"),
    ("Farthest part name", "name_far"),
    ("Part names off the board", "names_off"),
    ("Supply capacitors with their own pad in the way", "caps_turned"),
)
FOOTER = (
    "The limits for ground and vias, the keys in gate.BLOCKING, now fail in check.py. "
    'Everything else is still report only. ERC, DRC, netlist and panel checks are in the check "checks".'
)


def drops(text):
    """The four voltage-drop cases in mV from pi_report.py, None if a line is missing."""
    out = {name: None for name in DROP_CASES}
    for line in text.splitlines():
        if "|" not in line or " mV" not in line:
            continue
        name = line.split("|", 1)[0].strip()
        if name not in out:
            continue
        try:
            out[name] = float(line.split(" mV", 1)[0].split()[-1])
        except (ValueError, IndexError):
            pass
    return out


def met(value, rule):
    if value is None:
        return False
    kind, bound = rule
    if kind == "at most":
        return value <= bound
    if kind == "at least":
        return value >= bound
    if kind == "exactly":
        return value == bound
    raise ValueError(f"unknown limit kind: {kind}")


def judge(values):
    """One result dict for each check, in table order."""
    out = []
    for spec in CHECKS:
        value = values.get(spec["key"])
        limit = spec["limit"]
        goal = spec["goal"]
        out.append(
            {
                "label": spec["label"],
                "value": value,
                "limit": limit[1] if limit else None,
                "goal": goal[1] if goal else None,
                "unit": spec["unit"],
                "limit_met": met(value, limit) if limit else None,
                "goal_met": met(value, goal) if goal else None,
            }
        )
    return out


def rank(values):
    """One ranking dict for a measured board: valid, goals met, limits used, size."""
    valid = True
    goals_met = 0
    used = []
    for spec in CHECKS:
        value = values.get(spec["key"])
        limit = spec["limit"]
        goal = spec["goal"]
        if limit is not None:
            if not met(value, limit):
                valid = False
            kind, bound = limit
            if kind == "at most" and bound > 0:
                used.append(None if value is None else 100 * value / bound)
            elif kind == "at least" and spec["unit"] == "%":
                used.append(None if value is None else 100 * (100 - value) / (100 - bound))
        if goal is not None and met(value, goal):
            goals_met += 1

    board = values.get("board_mm")
    board_cm2 = round(board[0] * board[1] / 100, 1) if board is not None else None
    limits_used_pct = None
    if used and all(v is not None for v in used):
        limits_used_pct = round(sum(used) / len(used))
    return {
        "valid": valid,
        "goals_met": goals_met,
        "limits_used_pct": limits_used_pct,
        "board_cm2": board_cm2,
    }


def _spec(check):
    label = check if isinstance(check, str) else check["label"]
    if label in BY_LABEL:
        return BY_LABEL[label]
    return next(c for c in CHECKS if c["key"] == label)


def change(check, now, base):
    """How the value changed: same, new, lost, or a signed difference and better/worse."""
    if now is None and base is None:
        return "same"
    if base is None:
        return "new"
    if now is None:
        return "lost"
    spec = _spec(check)
    now_rounded, base_rounded = round(now, 1), round(base, 1)
    diff = round(now_rounded - base_rounded, 1)
    step = spec.get("step")
    if (abs(diff) < step) if step is not None else (now_rounded == base_rounded):
        return "same"
    if spec["key"] == "ground_pieces":
        better = abs(now - 1) < abs(base - 1)
    elif any(rule and rule[0] == "at least" for rule in (spec["limit"], spec["goal"])):
        better = now > base
    else:
        better = now < base
    return f"{diff:+.1f} {'better' if better else 'worse'}"


def _fmt_value(value, unit):
    if value is None:
        return "not measured"
    if not unit:
        return f"{value:.0f}"
    return f"{value:.1f} {unit}"


def _fmt_rule(rule, unit):
    if rule is None:
        return ""
    kind, bound = rule
    return f"{kind} {bound:g}" + (f" {unit}" if unit else "")


def _result(row):
    if row["value"] is None:
        return "**not measured**"
    if row["limit"] is not None and not row["limit_met"]:
        return "**over the limit**"
    if row["goal"] is not None and not row["goal_met"]:
        return "goal missed"
    return "met"


def _fact(value, key):
    if key == "board_mm" or key == "logo_mm":
        if value is None:
            return "none" if key == "logo_mm" else "not measured"
        return f"{value[0]:g} x {value[1]:g} mm"
    if value is None:
        return "not measured"
    if key == "name_far":
        return f"{value[0]}, {value[1]:.1f} mm"
    if key in ("names_off", "caps_turned"):
        return ", ".join(value) if value else "none"
    if key == "layers" or key == "vias":
        return str(value)
    if key == "signal_mm":
        return f"{value:.0f} mm"
    if key == "back_mm":
        return f"{value:.1f} mm"
    return str(value)


def _where(values):
    parts = []
    cut_at = values.get("cut_at")
    cut_nets = values.get("cut_nets") or []
    if cut_at is not None:
        text = f"cut at {cut_at[0]:g}, {cut_at[1]:g} mm"
        if cut_nets:
            text += f" ({', '.join(cut_nets)})"
        parts.append(text)
    elif cut_nets:
        parts.append(f"cut nets {', '.join(cut_nets)}")
    tight = values.get("tight_nets")
    if tight:
        parts.append(f"tight run {' and '.join(tight)}")
    if values.get("edge_at"):
        parts.append("edge without a via ends at {:g}, {:g} mm".format(*values["edge_at"]))
    if values.get("cap_gnd_at"):
        at = values["cap_gnd_at"]
        parts.append(f"farthest ground via at {at}" if values.get("cap_gnd_mm") is not None else at)
    if values.get("cap_gnd_vias_at"):
        parts.append(f"fewest ground vias at {values['cap_gnd_vias_at']}")
    if values.get("cap_way_at"):
        parts.append(f"supply capacitor: {values['cap_way_at']}")
    bare = values.get("bare_mm") or {}
    top = sorted(bare.items(), key=lambda item: -item[1])[:5]
    if top:
        parts.append("bare " + ", ".join(f"{net} {length:.1f} mm" for net, length in top))
    at = values.get("noise_fast_at")
    if at is not None:
        place = {"in": "before the buffers", "out": "at the panel"}.get(at["place"], at["place"])
        parts.append(f"crosstalk on {at['net']}, most from {at['neighbour']} ({place})")
    return "Where: " + "; ".join(parts) if parts else None


def markdown(now, base=None, base_name=""):
    """The text of comment.md."""
    rows = judge(now)
    limits = [r for r in rows if r["limit"] is not None]
    goals = [r for r in rows if r["goal"] is not None]
    limits_met = sum(1 for r in limits if r["limit_met"])
    goals_met = sum(1 for r in goals if r["goal_met"])
    summary = f"**{limits_met} of {len(limits)} limits met, {goals_met} of {len(goals)} goals met.**"
    name = base_name or "base"
    changes = []
    if base is not None:
        for row in rows:
            key = BY_LABEL[row["label"]]["key"]
            changes.append(change(row, now.get(key), base.get(key)))
        better = sum(1 for c in changes if c.endswith(" better"))
        worse = sum(1 for c in changes if c.endswith(" worse"))
        lost = sum(1 for c in changes if c == "lost")
        new = sum(1 for c in changes if c == "new")
        bits = [
            f"{n} {label}"
            for label, n in (("better", better), ("worse", worse), ("lost", lost), ("new", new))
            if n
        ]
        summary += f" Against {name}: {', '.join(bits) if bits else 'no change'}."

    cols = ["Check", "Now", "Limit", "Goal", "Result"] + (["Change"] if base is not None else [])
    lines = ["### Layout score", "", summary, "", "| " + " | ".join(cols) + " |", "|" + "|".join(["---"] * len(cols)) + "|"]
    for i, row in enumerate(rows):
        spec = BY_LABEL[row["label"]]
        cells = [
            row["label"],
            _fmt_value(row["value"], row["unit"]),
            _fmt_rule(spec["limit"], row["unit"]),
            _fmt_rule(spec["goal"], row["unit"]),
            _result(row),
        ]
        if base is not None:
            cells.append(changes[i])
        lines.append("| " + " | ".join(cells) + " |")

    where = _where(now)
    if where:
        lines += ["", where]
    if now.get("noise_error"):
        lines += ["", f"Crosstalk not calculated: {now['noise_error']}"]
    if base is not None and base.get("noise_error"):
        lines += ["", f"Crosstalk of {name} not calculated: {base['noise_error']}"]

    if "noise_groups" in now:
        groups = now["noise_groups"] or {}
        group_cols = ["Signal group", "Typical", "Fast"]
        if base is not None:
            group_cols += ["Base typical", "Base fast"]
        lines += [
            "",
            "<details><summary>Crosstalk by signal group</summary>",
            "",
            "| " + " | ".join(group_cols) + " |",
            "|" + "|".join(["---"] * len(group_cols)) + "|",
        ]
        base_groups = (base.get("noise_groups") or {}) if base is not None else {}
        for group, vals_ in groups.items():
            vals_ = vals_ or {}
            cells = [group, _fmt_value(vals_.get("nominal"), "%"), _fmt_value(vals_.get("fast"), "%")]
            if base is not None:
                base_vals = base_groups.get(group) or {}
                cells += [_fmt_value(base_vals.get("nominal"), "%"), _fmt_value(base_vals.get("fast"), "%")]
            lines.append("| " + " | ".join(cells) + " |")
        lines += [
            "",
            "In % of the noise that the input tolerates. Calculated, not measured: see scripts/score/noise.md.",
            "",
            "</details>",
        ]

    if "cap_paths" in now:
        import parts

        cap_cols = ["Capacitor", "Pin", "Path"] + (["Base path"] if base is not None else [])
        lines += [
            "",
            "<details><summary>Copper from each supply capacitor to its pin</summary>",
            "",
            "| " + " | ".join(cap_cols) + " |",
            "|" + "|".join(["---"] * len(cap_cols)) + "|",
        ]
        now_paths = now.get("cap_paths") or {}
        base_paths = ((base.get("cap_paths") or {}) if base is not None else {})
        for cap, pin, *_ in parts.CAP_PINS:
            cells = [cap, pin, _fmt_value(now_paths.get(cap), "mm")]
            if base is not None:
                cells.append(_fmt_value(base_paths.get(cap), "mm"))
            lines.append("| " + " | ".join(cells) + " |")
        lines += [
            "",
            "Shortest way through copper, a via counts with the board's thickness. Information only: no limit.",
            "",
            "</details>",
        ]

    if "distances" in now:
        dist_cols = ["Check", "Now", "Guide", "Result", "Where"]
        lines += [
            "",
            "<details><summary>Distances from design checklists</summary>",
            "",
            "| " + " | ".join(dist_cols) + " |",
            "|" + "|".join(["---"] * len(dist_cols)) + "|",
        ]
        for row in now.get("distances") or []:
            value = row.get("value")
            guide = row.get("guide")
            unit = row.get("unit", "")
            if value is None:
                result = "**not measured**"
            elif met(value, guide):
                result = "ok"
            else:
                result = "look"
            cells = [
                row["label"],
                _fmt_value(value, unit),
                _fmt_rule(guide, unit),
                result,
                row.get("where") or "",
            ]
            lines.append("| " + " | ".join(cells) + " |")
        lines += [
            "",
            "The guides are our own. Information only: nothing fails.",
            "",
            "</details>",
        ]

    fact_cols = ["Board fact", "Now"] + (["Base"] if base is not None else [])
    lines += [
        "",
        "<details><summary>Board facts</summary>",
        "",
        "| " + " | ".join(fact_cols) + " |",
        "|" + "|".join(["---"] * len(fact_cols)) + "|",
    ]
    base_cells = [_fact(base.get(key), key) for _, key in FACTS] if base is not None else None
    for i, (label, key) in enumerate(FACTS):
        cells = [label, _fact(now.get(key), key)]
        if base_cells is not None:
            cells.append(base_cells[i])
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "</details>", "", FOOTER]
    return "\n".join(lines) + "\n"


def add_noise(now, now_geometry, base, base_geometry, crosstalk):
    """Add calculated crosstalk values to now and base, in place. Reuse now's result if base has the same geometry."""
    result = crosstalk(now_geometry)
    _add_noise_values(now, result)
    if base is not None:
        if base_geometry is not None and base_geometry == now_geometry:
            base_result = result
        else:
            base_result = crosstalk(base_geometry)
        _add_noise_values(base, base_result)


def _add_noise_values(values, result):
    values.update(result)
    groups = result.get("noise_groups") or {}
    values["noise_clock_fast_pct"] = (groups.get("panel clock") or {}).get("fast")
    values["noise_latch_fast_pct"] = (groups.get("latch") or {}).get("fast")


def measure_board(board, work_dir):
    """Run geometry, si_report and pi_report on one board, then measure it."""
    board = Path(board)
    work_dir = Path(work_dir)
    for src in (board, board.with_suffix(".kicad_pro"), board.with_suffix(".kicad_dru")):
        if not src.is_file():
            raise SystemExit(f"Cannot measure board: missing {src}")
    work_dir.mkdir(parents=True, exist_ok=True)
    run(KPY, HERE / "geometry.py", board, work_dir)
    filled = work_dir / "board.kicad_pcb"
    copper = work_dir / "copper.json"
    run(KPY, SCRIPTS / "routing" / "si_report.py", filled, copper, "--copper-only")
    _, pi_text = run("uv", "run", "-q", SCRIPTS / "routing" / "pi_report.py", copper, check=False)
    import distances
    import metrics
    import parts

    with open(work_dir / "geometry.json") as f:
        geometry = json.load(f)
    values = metrics.measure(geometry)
    values.update(drops(pi_text))
    values["cap_paths"] = parts.capacitor_paths(geometry)
    values["cap_way"], values["cap_way_at"] = parts.capacitor_way(geometry, values["cap_paths"])
    values["distances"] = distances.measure_all(geometry)
    values["cap_gnd_mm"], values["cap_gnd_at"] = parts.ground_via(geometry) or (None, None)
    values["cap_gnd_vias"], values["cap_gnd_vias_at"] = parts.ground_vias(geometry)
    places = parts.name_places(geometry)
    values["name_far"] = places["name_far"]
    values["names_off"] = places["names_off"]
    values["caps_turned"] = parts.turned_caps(geometry)
    return values


def _git(*args, check=True):
    p = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)
    if check and p.returncode:
        raise SystemExit(f"git {' '.join(args)} failed: {p.stderr.strip()}")
    return p


def read_base(ref, dest):
    """Write the three board files of ref into dest."""
    if _git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False).returncode:
        raise SystemExit(f"Unknown commit: {ref}")
    dest.mkdir(parents=True, exist_ok=True)
    for suffix in (".kicad_pcb", ".kicad_pro", ".kicad_dru"):
        name = "calclock" + suffix
        p = _git("show", f"{ref}:{name}", check=False)
        if p.returncode:
            raise SystemExit(f"Cannot read {name} from {ref}: {p.stderr.strip()}")
        (dest / ("board" + suffix)).write_text(p.stdout)
    return dest / "board.kicad_pcb"


def base_name(ref):
    return "main" if ref in ("HEAD^1", "origin/main") else ref


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", help="git ref to compare with")
    ap.add_argument("--board", help="board file (default: calclock.kicad_pcb)")
    ap.add_argument("--out", help="output folder (default: build/score)")
    args = ap.parse_args()

    board = Path(args.board) if args.board else ROOT / "calclock.kicad_pcb"
    out = Path(args.out) if args.out else ROOT / "build" / "score"
    with tempfile.TemporaryDirectory(prefix="score-") as tmp:
        tmp = Path(tmp)
        base_board = read_base(args.base, tmp / "base_src") if args.base else None
        with ThreadPoolExecutor(2 if base_board else 1) as pool:
            now_job = pool.submit(measure_board, board, tmp / "now")
            base_job = pool.submit(measure_board, base_board, tmp / "base") if base_board else None
            now = now_job.result()
            base = base_job.result() if base_job else None
        with open(tmp / "now" / "geometry.json") as f:
            now_geometry = json.load(f)
        base_geometry = None
        if base is not None:
            with open(tmp / "base" / "geometry.json") as f:
                base_geometry = json.load(f)
        import noise

        add_noise(now, now_geometry, base, base_geometry, noise.crosstalk)

    out.mkdir(parents=True, exist_ok=True)
    text = markdown(now, base, base_name(args.base) if args.base else "")
    (out / "comment.md").write_text(text)
    (out / "score.json").write_text(
        json.dumps(
            {
                "now": now,
                "base": base,
                "checks": judge(now),
                "rank": {"now": rank(now), "base": rank(base) if base is not None else None},
            },
            indent=1,
        )
        + "\n"
    )
    print(text)


if __name__ == "__main__":
    main()
