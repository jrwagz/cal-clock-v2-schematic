# KiBot and the two kigit tools

Read this before you touch KiBot or compare two versions of the design. Paths and commands are from the repo root.

## KiBot

- **KiBot is in shadow mode** (issue #19). `calclock.kibot.yaml` makes the same
  kinds of file as the scripts, and `.github/workflows/kibot.yml` compares the two
  on each PR that changes the design. Order only from `scripts/release.py`. Locally, run
  `uv run scripts/fab_outputs.py`, then `uv run scripts/kibot.py` (needs Docker).
  - Pinned: KiBot 1.9.1-2 with KiCad 10.0.9, by digest in `scripts/kibot.py` and
    `kibot.yml`. Change both together, and keep KiCad the same as in `checks.yml`.
  - Never run KiBot on the repo folder: some preflights rewrite the design files.
  - No ERC or DRC filters without owner approval, as for `known-violations.txt`.
  - Cutover needs owner approval, matching results on two releases or PRs in a
    row, and every difference in its table explained. The PI/SI scripts,
    `calclock.kicad_dru`, `check.py` and `render-3d.py` stay in any case.

## Design diffs with kigit

- **Design diffs: two unrelated tools are both called `kigit`** (issue #20). Say
  which one you mean, and never run a bare `pip install kigit` or `uvx kigit`. Both
  are report-only: making either a gate needs owner approval. On a PR that changes
  the design, `.github/workflows/kigit.yml` runs both and keeps one PR comment up to
  date with the text diff and a link to the picture. Do not paste them in by hand.
  - **kigit-semantic** (PyPI `kigit` 1.0.0, github.com/ilyd1628/kigit; tested with
    KiCad 10.0.9) lists changed parts, fields, nets and placement as text. On any
    PR that changes a `.kicad_*` file, run this before you push and check that it
    lists only what you meant to change:
    `PATH="$PATH:/Applications/KiCad/KiCad.app/Contents/MacOS" uvx --from kigit==1.0.0 kigit diff -c1 "$(git merge-base origin/main HEAD)" -v`
    It does not see tracks, vias or silkscreen; those show at most as a copper area
    change. Its "drill holes" counts kinds of hole, not holes.
  - **kigit-visual** (github.com/KhalidOwlWalid/kigit) draws the board and
    schematic with changes coloured, in one HTML file. CI builds it from the branch
    `mac-os-working` of the fork github.com/jrwagz/kigit, at its newest commit, to
    test fixes that are not released yet; the PR comment names the commit. It runs
    only in CI. Do not commit the HTML. Its text summary leaves out silkscreen
    changes; look at the picture. To go back to a release, use its Linux tarball in
    place of the `build-kigit` job. The comment also links the 3D diff of the board
    (beta, report only): CI exports the old and new models with `kigit --3d`, writes
    the changes with `kigit --json`, and packs kigit's GUI page and those files into
    one self-contained HTML file with `scripts/kigit_3d_page.py`.
