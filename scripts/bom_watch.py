#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml==6.0.3"]
# ///
"""Record today's stock and price of every part we fit or could fit.

Usage:
  uv run scripts/bom_watch.py --history FILE [--parts C1 C2 ...]
  uv run scripts/bom_watch.py --history FILE --report DIR [--no-fetch]

Reads BOM.md and, when it exists, cost/requirements.yaml. Each part is read once
from JLCPCB and LCSC, and added to FILE as one JSON object per line. --parts
limits the run to the named LCSC numbers. --report writes report.md and
report.json from the history, with risk, changes and savings. Exits 1 only if
every part failed.
"""

import argparse
import datetime
import json
import math
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

import cost_report as cr
from fab_outputs import BY_HAND, bom_md

REQUIREMENTS = cr.ROOT / "cost" / "requirements.yaml"


def part_key(code):
    return int(code[1:])


def wanted(bom, requirements):
    """Sorted LCSC numbers of the fitted parts and all their substitutes."""
    codes = set(bom.values())
    for line in (requirements or {}).get("lines") or []:
        for sub in line.get("substitutes") or []:
            codes.add(sub["part"] if isinstance(sub, dict) else sub)
    return sorted(codes, key=part_key)


def row(day, lcsc, part, shop, error=None):
    """One history row from raw JLCPCB and LCSC replies, or an error row."""
    date = day.isoformat() if hasattr(day, "isoformat") else str(day)
    if error is None and (isinstance(part, BaseException) or (isinstance(part, str) and shop is None)):
        error, part = str(part), None
    if error is None and not part:
        error = f"no price for {lcsc}"
    if error is not None:
        return {"date": date, "part": lcsc, "error": str(error)}
    kind = "Preferred Extended" if part["preferredComponentFlag"] else cr.CLASSES[part["componentLibraryType"]]
    return {
        "date": date,
        "part": lcsc,
        "mpn": part["componentModelEn"],
        "jlc_stock": part["stockCount"],
        "lcsc_stock": shop["stockNumber"] if shop else None,
        "class": kind,
        "cycle": shop.get("productCycle") if shop else None,
        "no_buy": part.get("noBuyReason"),
        "prices": {
            str(p["startNumber"]): p["productPrice"]
            for p in sorted(part["componentPrices"], key=lambda p: p["startNumber"])
        },
    }


def merge(old_rows, new_rows):
    """All rows, new ones replacing the same date and part, unless a new error would hide a good row."""
    rows = {(r["date"], r["part"]): r for r in old_rows}
    for r in new_rows:
        key = (r["date"], r["part"])
        old = rows.get(key)
        if old is not None and "error" not in old and "error" in r:
            continue
        rows[key] = r
    return sorted(rows.values(), key=lambda r: (r["date"], part_key(r["part"])))


def read_history(path):
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_history(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


def read_part(day, lcsc):
    try:
        part, shop = cr.fetch_raw(lcsc)
        if not part or not part.get("componentPrices"):
            raise SystemExit(f"JLCPCB lists no price for {lcsc}")
        return row(day, lcsc, part, shop)
    except (Exception, SystemExit) as e:
        return row(day, lcsc, None, None, error=str(e))


# --- Watch rules ----------------------------------------------------------

_WORK = {"none": 0, "value": 1, "firmware": 2, "layout": 3, "schematic": 4}


def _date(value):
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    return datetime.date.fromisoformat(str(value))


def _good(rows, today=None):
    """Good readings for one part, oldest first, up to today."""
    out = []
    for r in rows or []:
        if "error" in r:
            continue
        d = _date(r["date"])
        if today is not None and d > today:
            continue
        out.append((d, r))
    out.sort(key=lambda x: x[0])
    return out


def _stock(row, by_hand):
    return row.get("lcsc_stock") if by_hand else row.get("jlc_stock")


def _group_rows(rows):
    grouped = {}
    for r in rows or []:
        grouped.setdefault(r.get("part"), []).append(r)
    return grouped


def _latest_good(rows, day):
    good = _good(rows, day)
    return good[-1][1] if good else None


def _by_hand(refs, by_hand_refs):
    refs = list(refs or [])
    return bool(refs) and set(refs) <= set(by_hand_refs)


def need(line, bom, boards):
    """Boards x fitted references of a line."""
    return boards * sum(1 for ref in (line.get("refs") or []) if ref in bom)


def assess(rows, need, watch, today, by_hand):
    """State, stock and days_left of one part from its rows."""
    today = _date(today)
    good = _good(rows, today)
    if not good:
        return {"state": "unknown", "stock": None, "days_left": None}
    latest_date, latest = good[-1]
    stock = _stock(latest, by_hand)
    if stock is None:
        return {"state": "unknown", "stock": None, "days_left": None}
    if (today - latest_date).days >= 3:
        return {"state": "unknown", "stock": stock, "days_left": None}
    days_left = None
    window = [(d, r) for d, r in good if (today - d).days <= 30]
    if len(window) >= 3:
        span = (window[-1][0] - window[0][0]).days
        if span >= 7:
            drops = 0
            for (_, a), (_, b) in zip(window, window[1:]):
                sa, sb = _stock(a, by_hand), _stock(b, by_hand)
                if sa is not None and sb is not None:
                    drops += max(0, sa - sb)
            rate = drops / span
            if rate > 0 and stock is not None:
                days_left = 0.0 if stock <= need else (stock - need) / rate
    low_cover = watch.get("low_cover", 10)
    low_stock = watch.get("low_stock", 0)
    lead_days = watch.get("lead_days", 60)
    if stock is not None and stock < need:
        state_name = "out"
    elif latest.get("cycle") not in (None, "normal") or latest.get("no_buy"):
        state_name = "ending"
    elif stock is not None and (stock < low_cover * need or stock < low_stock):
        state_name = "low"
    elif days_left is not None and days_left < lead_days:
        state_name = "falling"
    else:
        state_name = "good"
    return {"state": state_name, "stock": stock, "days_left": days_left}


def state(rows, need, watch, today, by_hand):
    return assess(rows, need, watch, today, by_hand)["state"]


def is_backup(sub):
    """Whether a substitute can act as a backup, whatever its stock state."""
    return (sub.get("change") == "none" or bool(sub.get("approved"))) and sub.get("checked") != "listing"


def risk(fitted_state, substitutes):
    """Risk of a line, from the fitted part's state and its substitutes."""
    fitted_good = fitted_state == "good"
    backup = any(is_backup(s) and s.get("state") == "good" for s in substitutes or [])
    if not fitted_good:
        return "medium" if backup else "high"
    return "low" if backup else "medium"


def price_at(row, need):
    prices = row.get("prices") or {}
    if not prices:
        return None
    parsed = {}
    for k, v in prices.items():
        try:
            parsed[int(k)] = float(v)
        except (TypeError, ValueError):
            continue
    if not parsed:
        return None
    return cr.step_price(parsed, need)


def line_data(rows, requirements, bom, watch, today, by_hand_refs=BY_HAND):
    """One dict per fitted requirement line, with its part and substitutes assessed."""
    today = _date(today)
    boards = (requirements.get("build") or {}).get("boards", 0)
    grouped = _group_rows(rows)
    out = []
    for line in requirements.get("lines") or []:
        refs = list(line.get("refs") or [])
        fitted = [r for r in refs if r in bom]
        if not fitted:
            continue
        n = need(line, bom, boards)
        hand = _by_hand(refs, by_hand_refs)
        part = line["part"]
        fa = assess(grouped.get(part, []), n, watch, today, hand)
        substitutes = []
        for raw in line.get("substitutes") or []:
            sub = {"part": raw} if isinstance(raw, str) else dict(raw)
            sa = assess(grouped.get(sub["part"], []), n, watch, today, hand)
            sub.update({"state": sa["state"], "stock": sa["stock"], "need": n, "days_left": sa["days_left"]})
            substitutes.append(sub)
        out.append({
            "id": line.get("id", part),
            "refs": cr.in_order(fitted),
            "part": part,
            "state": fa["state"],
            "stock": fa["stock"],
            "need": n,
            "days_left": fa["days_left"],
            "risk": risk(fa["state"], substitutes),
            "substitutes": substitutes,
        })
    return out


def savings(rows, lines, today, duty):
    """Good substitutes that cost less at need, in dollars per board, largest first."""
    today = _date(today)
    grouped = _group_rows(rows)
    out = []
    for line in lines:
        nrefs = len(line.get("refs") or [])
        if not nrefs:
            continue
        n = line["need"]
        fitted_row = _latest_good(grouped.get(line["part"], []), today)
        if fitted_row is None:
            continue
        fitted_price = price_at(fitted_row, n)
        if fitted_price is None:
            continue
        for sub in line.get("substitutes") or []:
            if sub.get("state") != "good":
                continue
            sub_row = _latest_good(grouped.get(sub["part"], []), today)
            if sub_row is None:
                continue
            sub_price = price_at(sub_row, n)
            if sub_price is None:
                continue
            amount = (fitted_price - sub_price) * nrefs * (1 + duty)
            if amount >= 0.01 - 1e-9:
                out.append({
                    "id": line["id"],
                    "refs": line["refs"],
                    "part": line["part"],
                    "substitute": sub["part"],
                    "saving": amount,
                    "change": sub.get("change"),
                    "checked": sub.get("checked"),
                })
    out.sort(key=lambda s: (-s["saving"], part_key(s["substitute"])))
    return out


def news(rows, requirements, bom, watch, older, newer, by_hand_refs=BY_HAND):
    """Human lines for what changed between two days (older uses only rows up to it)."""
    if older is None:
        return []
    older, newer = _date(older), _date(newer)
    grouped = _group_rows(rows)
    old_lines = {l["id"]: l for l in line_data(rows, requirements, bom, watch, older, by_hand_refs)}
    new_lines = line_data(rows, requirements, bom, watch, newer, by_hand_refs)
    req_by_id = {(line.get("id", line.get("part"))): line for line in requirements.get("lines") or []}
    out = []
    for now in new_lines:
        before = old_lines.get(now["id"])
        if before is None:
            continue
        changes = []
        no_reading = any(
            side["state"] == "unknown"
            or any(
                is_backup(s) and s.get("state") == "unknown"
                for s in side.get("substitutes") or []
            )
            for side in (before, now)
        )
        if before["risk"] != now["risk"] and not no_reading:
            changes.append(f"risk {before['risk']} -> {now['risk']}")
        if before["state"] != now["state"]:
            changes.append(f"state {before['state']} -> {now['state']}")
        line = req_by_id.get(now["id"], {})
        hand = _by_hand(line.get("refs"), by_hand_refs)
        part_rows = grouped.get(now["part"], [])
        old_row = _latest_good(part_rows, older)
        new_row = _latest_good(part_rows, newer)
        if old_row is not None and new_row is not None:
            old_stock, new_stock = _stock(old_row, hand), _stock(new_row, hand)
            if old_stock is not None and new_stock is not None and old_stock > 0 and (old_stock - new_stock) * 2 >= old_stock:
                changes.append(f"stock {old_stock} -> {new_stock}")
            old_price = price_at(old_row, now["need"])
            new_price = price_at(new_row, now["need"])
            if old_price and new_price is not None:
                pct = (new_price - old_price) / old_price
                if abs(pct) >= 0.20 - 1e-12:
                    changes.append(f"price at {now['need']} ${old_price:g} -> ${new_price:g} ({pct:+.0%})")
        if changes:
            out.append(f"{', '.join(now['refs'])} {now['part']} ({now['id']}): " + "; ".join(changes))
    return out


def default_since(rows, today):
    today = _date(today)
    days = [_date(r["date"]) for r in rows or [] if "error" not in r and _date(r["date"]) < today]
    return max(days) if days else None


def duty_rate():
    pricing = yaml.safe_load(cr.PRICING.read_text())
    return pricing["landed"]["duty"]["rate"]


def _substitute_key(sub):
    stock = sub.get("stock")
    return (
        0 if sub.get("state") == "good" else 1,
        _WORK.get(sub.get("change"), 99),
        -(stock if stock is not None else -1),
    )


def best_substitute(substitutes):
    if not substitutes:
        return None
    return sorted(substitutes, key=_substitute_key)[0]


def build_data(rows, requirements, bom, today, since=None, duty=None, by_hand_refs=BY_HAND):
    today = _date(today)
    watch = requirements.get("watch") or {}
    boards = (requirements.get("build") or {}).get("boards", 0)
    lines = line_data(rows, requirements, bom, watch, today, by_hand_refs)
    if duty is None:
        duty = duty_rate()
    since_date = None if since is None else (since if isinstance(since, datetime.date) else _date(since))
    changes = news(rows, requirements, bom, watch, since_date, today, by_hand_refs) if since_date else []
    counts = {k: sum(1 for l in lines if l["risk"] == k) for k in ("high", "medium", "low")}
    return {
        "today": today.isoformat(),
        "boards": boards,
        "risk": counts,
        "since": since_date.isoformat() if since_date else None,
        "news": changes,
        "lines": lines,
        "savings": savings(rows, lines, today, duty),
    }


def _num(value):
    return "-" if value is None else str(value)


def render_markdown(data):
    counts = data["risk"]
    out = [
        f"**{data['today']}:** {counts['high']} high, {counts['medium']} medium, {counts['low']} low risk. "
        f"One build: {data['boards']} boards.",
        "",
    ]
    since = data.get("since")
    if data.get("news"):
        out += [f"## What changed since {since}", ""]
        out += [f"- {item}" for item in data["news"]]
        out.append("")
    elif since:
        out += [f"Nothing changed since {since}.", ""]
    else:
        out += ["No earlier day in the history to compare.", ""]
    shown = [l for l in data["lines"] if l["risk"] == "high"] + [l for l in data["lines"] if l["risk"] == "medium"]
    if shown:
        out += [
            "| Refs | Part | State | Stock | Boards | Substitute | Work | Sub state | Sub stock |",
            "|---|---|---|---:|---:|---|---|---|---:|",
        ]
        for line in shown:
            per_board = len(line["refs"]) or 1
            enough = line["stock"] // per_board if line["stock"] is not None else None
            sub = best_substitute(line.get("substitutes"))
            if sub:
                cells = [
                    ", ".join(line["refs"]), line["part"], line["state"], _num(line["stock"]),
                    _num(enough), sub["part"], sub.get("change") or "-", sub["state"], _num(sub.get("stock")),
                ]
            else:
                cells = [
                    ", ".join(line["refs"]), line["part"], line["state"], _num(line["stock"]),
                    _num(enough), "none", "-", "-", "-",
                ]
            out.append("| " + " | ".join(cells) + " |")
        out.append("")
    else:
        out += ["No line is at high or medium risk.", ""]
    swap_lines = [l for l in data["lines"] if l["risk"] == "high" and l.get("substitutes")]
    if swap_lines:
        out += ["## Swap options", ""]
        for line in swap_lines:
            out += [
                f"### {', '.join(line['refs'])} ({line['id']}), fitted {line['part']}",
                "",
                "| Option | Type | Work | Misses | State | Stock | Days left |",
                "|---|---|---|---|---|---:|---:|",
            ]
            for sub in sorted(line["substitutes"], key=_substitute_key):
                misses = sub.get("misses") or []
                days = sub.get("days_left")
                cells = [
                    sub["part"],
                    sub.get("mpn") or "-",
                    sub.get("change") or "-",
                    ", ".join(misses) if misses else "-",
                    sub.get("state") or "-",
                    _num(sub.get("stock")),
                    "-" if days is None else str(math.floor(days)),
                ]
                out.append("| " + " | ".join(cells) + " |")
            out.append("")
    out += [
        "## Savings",
        "",
        "Price of the part with duty, without the work of the change (dollars per board).",
        "",
    ]
    if data.get("savings"):
        out += ["| Refs | Part | Substitute | Saving per board | Work | Checked |", "|---|---|---|---:|---|---|"]
        for s in data["savings"]:
            out.append(
                "| " + " | ".join([
                    ", ".join(s["refs"]), s["part"], s["substitute"], f"${s['saving']:.2f}",
                    s.get("change") or "-", s.get("checked") or "-",
                ]) + " |"
            )
        out.append("")
    else:
        out += ["No saving.", ""]
    low = [l for l in data["lines"] if l["risk"] == "low"]
    if low:
        out.append("Low risk: " + ", ".join(f"{', '.join(l['refs'])} ({l['id']})" for l in low) + ".")
    else:
        out.append("Low risk: none.")
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--history", required=True, help="JSON lines history file to add today's reading to")
    ap.add_argument("--parts", nargs="+", help="only read these LCSC numbers")
    ap.add_argument("--report", metavar="DIR", help="write report.md and report.json in DIR")
    ap.add_argument("--no-fetch", action="store_true", help="do not read anything from the network")
    ap.add_argument("--since", metavar="YYYY-MM-DD", help="older day for what changed")
    ap.add_argument("--requirements", metavar="FILE", help="requirements file (default: cost/requirements.yaml)")
    ap.add_argument("--today", metavar="YYYY-MM-DD", help="day to report, for tests, with --no-fetch")
    args = ap.parse_args(argv)
    if args.today and not args.no_fetch:
        raise SystemExit("--today works only with --no-fetch")
    req_path = Path(args.requirements) if args.requirements else Path(REQUIREMENTS)
    if args.report and not req_path.exists():
        raise SystemExit(f"--report needs a requirements file: {req_path} (use --requirements FILE)")
    if args.requirements and not req_path.exists() and not args.report:
        raise SystemExit(f"requirements file not found: {req_path}")
    history = Path(args.history)
    failed, numbers = [], []
    if not args.no_fetch:
        if args.parts:
            numbers = sorted(set(args.parts), key=part_key)
        else:
            requirements = yaml.safe_load(req_path.read_text()) if req_path.exists() else None
            numbers = wanted(bom_md(), requirements)
        day = datetime.date.today()
        with ThreadPoolExecutor(2) as pool:  # few at a time: the site answers 429 to too many
            new_rows = list(pool.map(lambda c: read_part(day, c), numbers))
        write_history(history, merge(read_history(history), new_rows))
        failed = [r["part"] for r in new_rows if "error" in r]
        print(f"Read {len(new_rows) - len(failed)} parts, {len(failed)} failed" + (f": {', '.join(failed)}" if failed else ""))
    if args.report:
        requirements = yaml.safe_load(req_path.read_text())
        rows = read_history(history)
        today = datetime.date.fromisoformat(args.today) if args.today else datetime.date.today()
        since = datetime.date.fromisoformat(args.since) if args.since else default_since(rows, today)
        data = build_data(rows, requirements, bom_md(), today, since, duty_rate())
        report_dir = Path(args.report)
        report_dir.mkdir(parents=True, exist_ok=True)
        (report_dir / "report.json").write_text(json.dumps(data, indent=1) + "\n")
        (report_dir / "report.md").write_text(render_markdown(data))
    if not args.no_fetch:
        return 1 if numbers and len(failed) == len(numbers) else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
