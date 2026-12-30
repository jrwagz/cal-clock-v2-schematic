#!/usr/bin/env -S uv run --script
# SPDX-License-Identifier: CERN-OHL-P-2.0
# /// script
# requires-python = ">=3.10"
# ///
"""List what in a change needs the owner's yes, and what to check first.

Usage:
  uv run scripts/owner_check.py [BASE] [HEAD]      BASE defaults to origin/main, HEAD to HEAD

Compares BASE...HEAD (three dots) using git alone. Prints an OWNER line for
each changed file that needs the owner's yes and a CHECK line for each change
that could loosen a check or left generated files behind. Exits 1 if there is
anything, and 0 with "Routine change." if there is nothing. Needs no KiCad or
network.
"""

import fnmatch
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISIONS = "docs/design-decisions.md"
OWNER_DIRS = ("CalClock.pretty/", "3dmodels/", "renders/", ".github/", ".claude/")
OWNER_FILES = {
    "fp-lib-table", "sym-lib-table", "netlist-check.txt", "design-rules.txt", "BOM.md", "VERSION",
    ".mcp.json", "calclock.kibot.yaml", "scripts/release.py",
    "calclock-placement.pdf", "LICENSE.txt",
}
CHECKS = (
    "scripts/check.py", "scripts/panel_check.py", "scripts/break_board.py",
    "scripts/routing/netcheck.py", "scripts/owner_check.py", "scripts/pad_copper.py", "scripts/copper_paths.py", "scripts/fab_check.py", "scripts/rule_check.py",
    "scripts/value_check.py", "scripts/constraints.py", "scripts/sexpr.py", "docs/placement-constraints.yaml",
    "scripts/order_check.py", "scripts/jlc_pads.json",
)


def is_root_svg(path):
    return "/" not in path and fnmatch.fnmatchcase(path, "calclock-*.svg")


def locked(text):
    """The locked decisions section, from its heading to the next ## heading."""
    start = None
    offset = 0
    for line in text.splitlines(keepends=True):
        if start is None:
            if line.startswith("## Locked decisions"):
                start = offset
        elif line.startswith("## "):
            return text[start:offset]
        offset += len(line)
    return "" if start is None else text[start:]


def judge(changes, locked_changed):
    """Sorted (owner, check) lists for changed files (path, added, deleted, is_new)."""
    owner = set()
    check = set()
    paths = {path for path, _, _, _ in changes}

    for path, added, deleted, is_new in changes:
        name = os.path.basename(path)
        if (
            ".kicad_" in name
            or path.startswith(OWNER_DIRS)
            or path in OWNER_FILES
            or is_root_svg(path)
            or (path == "known-violations.txt" and added > 0)
        ):
            owner.add(path)

        if path in CHECKS and not is_new:
            check.add(f"{path}: an existing check changed. Is anything looser?")
        if path.startswith("scripts/tests/") and not is_new and deleted > 0:
            check.add(f"{path}: test lines were removed. Is anything looser?")
        if path == "AGENTS.md" and not is_new:
            check.add("AGENTS.md: the rules changed. Is anything looser?")

    if locked_changed:
        owner.add("docs/design-decisions.md (locked decisions)")

    schematic = any(os.path.basename(p).endswith(".kicad_sch") for p in paths)
    board = "calclock.kicad_pcb" in paths
    svg = any(is_root_svg(p) for p in paths)
    render = any(p.startswith("renders/") for p in paths)

    if schematic and not svg:
        check.add("A schematic changed, but no calclock-*.svg did.")
    if board and not render:
        check.add("The board changed, but nothing in renders/ did.")
    if (schematic or board) and "VERSION" not in paths:
        check.add("The design changed, but VERSION did not.")

    return sorted(owner), sorted(check)


def git(*args):
    p = subprocess.run(["git", "-C", ROOT, *args], capture_output=True, text=True)
    if p.returncode != 0:
        sys.stderr.write(p.stderr or p.stdout)
        sys.exit(p.returncode or 1)
    return p.stdout


def show(ref, path):
    """File text at ref, or None if it does not exist there."""
    if not git("ls-tree", "--name-only", ref, "--", path).strip():
        return None
    return git("show", f"{ref}:{path}")


def changes(base, head):
    out = git("diff", "--numstat", "--no-renames", "-z", f"{base}...{head}")
    new = set(filter(None, git(
        "diff", "--name-only", "--no-renames", "-z", "--diff-filter=A", f"{base}...{head}"
    ).split("\0")))
    result = []
    for record in filter(None, out.split("\0")):
        added, deleted, path = record.split("\t", 2)
        result.append((
            path,
            0 if added == "-" else int(added),
            0 if deleted == "-" else int(deleted),
            path in new,
        ))
    return result


def locked_changed(base, head):
    merge_base = git("merge-base", base, head).strip()
    before = show(merge_base, DECISIONS)
    if before is None:
        return False
    after = show(head, DECISIONS)
    return locked(before) != locked(after or "")


def main():
    args = sys.argv[1:]
    if len(args) > 2:
        sys.exit(__doc__.splitlines()[3])
    base = args[0] if len(args) > 0 else "origin/main"
    head = args[1] if len(args) > 1 else "HEAD"
    owner, check = judge(changes(base, head), locked_changed(base, head))
    for item in owner:
        print(f"OWNER {item}")
    for item in check:
        print(f"CHECK {item}")
    if owner or check:
        print(f"{len(owner)} need the owner's yes, {len(check)} to check.")
        sys.exit(1)
    print("Routine change.")


if __name__ == "__main__":
    main()
