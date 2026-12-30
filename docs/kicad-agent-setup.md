# Set up KiCad and coding agents on a new Mac

For a person who has never seen this repository, and for the coding agents that person uses.

**Status:** tested on Dec 26, 2026 on a Mac with Apple silicon, with fresh clones and separate KiCad settings.
Steps marked **(not tested)** were not run, mostly installers and clicks in windows.

## 1. The picture

| Tool | Does | Decides? |
|---|---|---|
| KiCad 10 | Holds the design: the `.kicad_*` files are the source of truth | |
| KiCad MCP server (`kicad-mcp-pro`) | Lets an agent look at the design, and edit it in write mode | No. Its own verdicts are not gates |
| Our scripts (`scripts/`) | Check, render, price and package the board | **Yes: `scripts/check.py` is the gate**, here and in CI |

There are two ways to edit. **Live**, with the MCP server and KiCad open: good for exploring and small moves.
**Scripted**, with KiCad's own Python: this made the present board. See [section 6](#6-how-we-edit-the-board).

## 2. Install

| Tool | Version we use | Install |
|---|---|---|
| KiCad | 10.0.9, the minimum | [kicad.org](https://www.kicad.org/download/macos/) or `brew install --cask kicad` **(not tested)** |
| uv | 0.11.21 | `brew install uv` **(not tested)** |
| git, GitHub CLI | 2.40.0, 2.91.0 | `brew install git gh`, then `gh auth login` **(not tested)** |
| Claude Code | 2.1.358 | [Setup page](https://code.claude.com/docs/en/setup) **(not tested)** |
| KiCad MCP server | 4.35.2, pinned in `.mcp.json` | Nothing to do: `uvx` downloads it on first use |

- Install KiCad in `/Applications`, with its libraries and 3D models.
- Docker is needed only for [KiBot](kibot-and-kigit.md), and Node.js only for re-routing, which [this board does not use](../scripts/routing/README.md#this-board-measure-only).

**Open KiCad once before you run any check**, and accept its default library tables **(not tested)**.
Without them the check reports 213 false findings, see [Traps](#8-traps).

## 3. First run

```sh
git clone https://github.com/jrwagz/cal-clock-v2-schematic.git
cd cal-clock-v2-schematic
uv run scripts/check.py
```

This takes 10 to 15 seconds. A good run has 0 findings on each line and ends like this:

```text
ERC: 0 findings, 0 not accepted
DRC: 0 findings, 0 not accepted
SAVED: 0 findings that a refill removes
...
RULES: 49 tested, 0 dead

All checks pass.
```

Then the script tests, which need no KiCad. They take one to two minutes and end with `Ran ... tests` (over 750 on Dec 30, 2026) and `OK`:

```sh
uv run --python 3.13 --with pyyaml==6.0.3 --with shapely==2.1.2 --with numpy==2.3.5 --with scipy==1.17.1 python -m unittest discover -s scripts/tests
```

To look at the board, open `calclock.kicad_pro` in KiCad. Close it without saving.

Now the agent. Start `claude` in the repo root, trust the folder and accept the prompts **(not tested: the prompts)**.
Type `/mcp`: `kicad` must be connected, with 25 tools. From the shell, `claude mcp get kicad` shows its settings, and
"Pending approval" until you have accepted it.

If Claude Code says that the `kicad-happy` plugin (design review skills, version 3.0.3) is not installed:

```sh
claude plugin marketplace add aklofas/kicad-happy@v3.0.3
claude plugin install kicad-happy@kicad-happy --scope project
```

## 4. Read-only mode

This is what [`.mcp.json`](../.mcp.json) sets. The 25 tools inspect; none can move a part or change a design file.
KiCad does not have to be open. Example requests:

- "Use the KiCad MCP server to summarize the board: footprints, nets, tracks, vias and stackup."
- "List the symbols on the Power sheet and explain the path from USB-C to 3.3 V."
- "Run DRC and ERC through the MCP server, then `scripts/check.py`, and explain any difference."
- "Show the design rules and say what each one protects."

## 5. Write mode, for one person

Do not edit `.mcp.json`: it is shared, and it needs the owner's yes. Make a personal file in `build/`, which git ignores.
**Try it first in the play copy of [section 7](#7-a-safe-place-to-play).** Run this in the repo root:

```sh
mkdir -p build
cat > build/kicad-write.json <<END
{
  "mcpServers": {
    "kicad": {
      "type": "stdio",
      "command": "uvx",
      "args": ["kicad-mcp-pro==4.35.2"],
      "env": {
        "KICAD_MCP_PROJECT_DIR": "$PWD",
        "KICAD_MCP_OUTPUT_DIR": "$PWD/build/mcp",
        "KICAD_MCP_PROFILE": "agent_full",
        "KICAD_MCP_OPERATING_MODE": "write",
        "KICAD_MCP_TRANSPORT": "stdio",
        "KICAD_API_SOCKET": "ipc:///tmp/kicad/api.sock"
      }
    }
  }
}
END
```

1. **Switch on KiCad's API:** in KiCad's preferences, page **Plugins**, tick **Enable KiCad API** **(clicks not tested)**. It is off by default.
2. Open `calclock.kicad_pcb` in the PCB editor.
3. **Check which board each KiCad window has open:**

   ```sh
   for s in /tmp/kicad/api*.sock; do echo "$s"; KICAD_API_SOCKET="ipc://$s" uvx --from kicad-mcp-pro==4.35.2 python -c 'from kipy import KiCad; [print(d.project.path, d.board_filename) for d in KiCad().get_open_documents(3)]'; done
   ```

   It prints a folder and `calclock.kicad_pcb` for each socket. If your board is not on `api.sock`, put its socket in the file above.
   "Connection refused" means a leftover socket of a KiCad that is closed.
4. Start the agent with only this server. Your other MCP servers are off in this session:

   ```sh
   claude --strict-mcp-config --mcp-config build/kicad-write.json
   ```

| Write mode with | Tools | Can do |
|---|--:|---|
| KiCad open on the board | 345 | All below, and move parts, add tracks and vias, refill, save |
| KiCad closed | 293 | Edit the schematic files. No moving of parts, no routing |

A move, a via, a refill and a save each took under 1 second. Ask for the refill and the save: the file does not change before the save.
To go back to read-only mode, start plain `claude`.

## 6. How we edit the board

**How it was really done.** The board file of today comes from pull requests
[91](https://github.com/jrwagz/cal-clock-v2-schematic/pull/91) (new layout) and
[95](https://github.com/jrwagz/cal-clock-v2-schematic/pull/95) (five corrections). Both used KiCad's Python (`pcbnew`), our scripts and `kicad-cli`.
The MCP server did not touch the board file. It did edit the schematic in pull request 91: labels, wires, no-connect flags and fields,
about 110 calls from a script, without KiCad open.

Steps for any edit:

1. **Get the owner's yes** for the change, see [section 10](#10-the-owners-yes-and-your-pull-request).
2. **Branch** in your own worktree, and commit before and after each edit:
   `git worktree add ../my-change -b my-change origin/main`
3. **Edit**, live or scripted:
   - *Live:* section 5. Good for "move R20 by 0.1 mm". A moved part does not take its tracks along.
   - *Scripted:* a short script for KiCad's Python, when the MCP has no tool or the edit must be exact and repeatable. Close KiCad first.
4. **Refill the zones and save.** The example below does both.
5. **Undo the noise:** `git checkout calclock.kicad_pro`, unless you meant to change project settings.
6. **Check:** `uv run scripts/check.py`. Then read `git diff --stat`, and list the changes with
   [kigit-semantic](kibot-and-kigit.md#design-diffs-with-kigit).
7. **Look at a picture.** `uv run scripts/routing/snapshot.py` draws the area that changed, before and after, in `renders/routing/`. A clean
   check does not show an ugly or silly result.
8. **Renders and pull request:** `uv run scripts/render-3d.py` (about 40 seconds) and the rest of [board-changes.md](board-changes.md).

A small scripted edit, saved as `build/edit.py`:

```python
import pcbnew

board = pcbnew.LoadBoard("calclock.kicad_pcb")
part = board.FindFootprintByReference("R20")
part.Move(pcbnew.VECTOR2I_MM(0, 0.1))
pcbnew.ZONE_FILLER(board).Fill(board.Zones())
pcbnew.SaveBoard("calclock.kicad_pcb", board)
```

```sh
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 build/edit.py
```

The script for pull request 95 had the same shape. It swapped the nets of two pads, replaced the tracks, moved pour corners and C14, then refilled and saved.
Two habits from it are worth copying: it finds each old track by both end points and stops unless exactly one matches, and it
writes to a copy in `build/`, which goes through DRC before it replaces the board.

**Do not run `scripts/routing/run.py` without `--check`.** It discards all copper, and it was made for the older four-layer board.
Read [scripts/routing/README.md](../scripts/routing/README.md) before you move a part.

## 7. A safe place to play

A separate clone without a remote, with its own KiCad settings. It cannot push anywhere, and it does not touch your own settings.
Close every other KiCad first: a live session edits the board behind its socket, wherever that board is.

```sh
git clone https://github.com/jrwagz/cal-clock-v2-schematic.git calclock-play
cd calclock-play
git remote remove origin
mkdir -p build/kicad build/kicad-docs
cp -R ~/Library/Preferences/kicad/10.0 build/kicad/10.0
perl -pi -e 's/("enable_server": )false/${1}true/' build/kicad/10.0/kicad_common.json
open -n -a "/Applications/KiCad/PCB Editor.app" --env KICAD_CONFIG_HOME="$PWD/build/kicad" --env KICAD_DOCUMENTS_HOME="$PWD/build/kicad-docs" --args "$PWD/calclock.kicad_pcb"
```

The `perl` line switches on the API in the copied settings only. Then do section 5 from the `mkdir` line on, in this folder.
Try "Move R20 by 0.1 mm, refill the zones and save", then run `check.py`. To start again, close KiCad and run `git checkout .`

## 8. Traps

| Trap | Way out |
|---|---|
| **The MCP server uses the KiCad window behind its socket, not the project in its settings.** With another board open, it edits and saves that one, without a warning. Read-only mode also reads the wrong board. | Check with step 3 of section 5. Use one live session at a time. The first KiCad gets `/tmp/kicad/api.sock`, a second one `api-<process number>.sock` |
| `check.py` reports 213 findings, "configuration does not include the library": KiCad was never opened | Open KiCad once. In a sandbox or for a test, use the `KICAD_CONFIG_HOME` line in [AGENTS.md](../AGENTS.md#run-and-test) |
| KiCad starts, but no socket appears: it was stuck opening its folder in Documents. We think that it waits for the macOS question about access to the Documents folder | Answer the question, or set `KICAD_DOCUMENTS_HOME` as in section 7 |
| Saving an unchanged board reorders the net classes in `calclock.kicad_pro` (18 lines out, 18 in). Then `check.py` fails with "24 differ from design-rules.txt" | `git checkout calclock.kicad_pro`. Do not run the `rule_check.py --write` that it suggests |
| The first MCP edit of a schematic sheet rewrites the whole file | Before the edit, run `kicad-cli sch upgrade --force <sheet>` and commit. Run it again after the edit. About 75 changed lines of line style remain |
| `sch_move_symbol` leaves the wires behind: ERC then finds unconnected pins | Move the wires too, or use KiCad. `sch_render_visual_diff` with the sheet name, in the same session, shows the change in red |
| Schematic tools say "contains no symbols" | They look at the top sheet. Name a sheet: Power, MCU, HUB75 or Peripherals |
| `project_quality_gate` says BLOCKED, "stored zone fill is stale", on a board that passes `check.py` | Ignore it. `check.py` decides: its line SAVED runs DRC on the stored fill |
| `check.py` says "SAVED: ... findings that a refill removes": the board was saved with empty or stale pours | Refill the zones and save, as in [section 6](#6-how-we-edit-the-board) |
| The MCP server leaves `output/` (read-only mode) and `.kicad-mcp/` (schematic edits) in the repo. Git does not ignore them | Delete them. Never commit them |
| KiCad and a script both change the same file. The last save wins | Close KiCad before a script or a git command changes the board |

`kicad-cli` is in `/Applications/KiCad/KiCad.app/Contents/MacOS/` and is not on the `PATH` by itself.

## 9. Other agents

The server is an ordinary local (stdio) MCP server: any agent that can start a command can use it, with the command and settings of
`.mcp.json`. [AGENTS.md](../AGENTS.md) holds the rules for all of them.

**Codex** (0.180.0) reads `.codex/config.toml` in the repo, but only if you trust the project:

```toml
[mcp_servers.kicad]
command = "uvx"
args = ["kicad-mcp-pro==4.35.2"]
env = { KICAD_MCP_PROJECT_DIR = ".", KICAD_MCP_PROFILE = "default", KICAD_MCP_OPERATING_MODE = "readonly", KICAD_MCP_TRANSPORT = "stdio" }
```

`codex mcp list` then shows `kicad` as enabled. Tested up to there: we have not run a Codex session with it. Git does not ignore `.codex/`, so do not commit it.

## 10. The owner's yes, and your pull request

Everything that changes the board, the schematic, the parts or the agent setup needs the owner's yes **before** you build it. The table is in
[AGENTS.md](../AGENTS.md#what-needs-the-owners-yes). Playing in a copy needs no yes.

After you commit, `uv run scripts/owner_check.py` lists what in your branch needs it. A pull request from another person contains:

- what changed and why, and where the owner said yes;
- the finding counts of `check.py`, by type;
- for a board change, what [board-changes.md](board-changes.md) asks for: renders, pictures, `BOM.md`, cost, and `VERSION` or why not;
- what you did not test;
- no names, e-mail addresses, home paths or keys: **the repository is public**.

Do not merge it yourself, and do not push to `main`.

## 11. First instruction for your agent

Start your agent in the repo root and paste this:

```text
You are new to this repository. Change nothing yet, and never commit or push to main.
1. Read AGENTS.md, docs/kicad-agent-setup.md, docs/design-decisions.md and docs/design-rule-checks.md.
2. Run `uv run scripts/check.py` and quote the finding counts. If it does not end with "All checks pass.", look in the
   Traps table of docs/kicad-agent-setup.md, and tell me before you change anything.
3. Check that you see the KiCad MCP server and that it is in read-only mode. Give me the number of footprints, nets, tracks
   and vias, and the path of the board that you read.
4. Tell me in ten lines what the board does, what is still open, and what needs the owner's yes.
Then stop and wait. If I ask for an edit, work in a play copy (section 7) unless I tell you that the owner said yes.
```
