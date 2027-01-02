# The guided test of one board

`validate.py` leads a person through all checks of [`docs/prototype-test-plan.md`](../../docs/prototype-test-plan.md) and the bring-up of
[`panel-verification.md`](../../panel-verification.md). It asks for one thing at a time, says where to measure and what to expect, reads by itself what the
[firmware](README.md) can read, and writes one page for each board. **It has never seen a real board.**

```sh
./build.sh                                             # once: fetches the tools
./validate.py --board bench                            # before the boards arrive: supplies (M1) and box (M5)
./validate.py --board 1 --first --port PORT            # first board: everything
./validate.py --board 2 --second --port PORT           # second board: also noise (M7) and heat (M4)
./validate.py --board 3 --port PORT                    # the others
./validate.py --compare                                # all boards side by side
./validate.py --list --first                           # every step, and the time they take
```

**Use the files of the version that is printed on the board.** The program reads the places of the probe points from the board file, and says which version that is.

| | Steps | Automatic | A person's time (estimated) |
|---|---|---|---|
| Boards 3 to 5 | 203 | 48 | About 2 h 5 min, and 50 min of waiting |
| Second board | 248 | 64 | About 4 h, and 11 hours of waiting, mostly heat tests |
| First board | 353 | 91 | About 9 h 10 min, and 14.2 hours of waiting, mostly heat tests |

- **The chip's own temperature sensor (M4, first and second board).** Every heat reading also stores what the chip says of itself (`chip=`), so the rule for the firmware needs no second warm-up.
- **Before you begin:** get the [tools of the plan](../../docs/prototype-test-plan.md#tools), with **two** multimeters. The first start of board 1 needs `--first`: forgotten, delete `boards/board-1.json` and start again.
  Do M1 first (`--board bench`): no board gets power before supply A has passed its volts there, a supply that went over 5.5 V at any load is not used in M3 and M10, and one whose hour is missing or outside never feeds a board.
- **A known point comes first** in each group of checks that a lead in the air would pass: ground to ground, or 5 V. If it does not read right, nothing after it counts.
- **One bad solder joint:** 21 steps, about 13 minutes (estimated), look for joints and bridges that the other steps miss. Those that could do damage come before the first power.
  One of them, `joints`, is a command: the chip feels its own pins. Beep steps begin at two ground points: no beep there means that the meter or a lead is wrong. The two capacitance steps belong to all five boards, to compare them: a reading outside is no fault of the board alone.
- **PORT** is the 3.3 V serial adapter at TP8 to TP10 (`ls /dev/cu.*`), its supply wire off, with 1 kohm in both data wires. **Board power first, adapter last;
  adapter off first, then the power.**
- **Answer** with a number and its unit (`4.98 V`, `75 mV`, `open`), `yes`, `no`, `ok`, `skip` or `quit`. The same command goes on where you stopped.
- **Never on a changed board:** the plan's [trials that change a board](../../docs/prototype-test-plan.md#trials-that-change-a-board) come after this program, by hand.
- **Several boards side by side:** one window and one adapter for each. The program knows each board by its module and refuses another one.
- **Buzzer and motion sensor (M13, M14):** the program asks first whether they are fitted. `skip` leaves out all their steps, and the board can still be good.
  Where you judge by ear, `not sure` is an answer: the page then says "works, with questions".
- **While the panel is lit**, the program sends a sign of life. If the computer falls asleep, the program ends or the wire comes off, the board makes the panel dark after
  60 s. So keep the computer awake (`caffeinate -i ./validate.py ...`). If nobody answers for 20 minutes, or on `quit` or Ctrl+C, the panel goes dark too.
- **STOP:** switch off and unplug first. After the repair: `--redo STEP`; for a protecting step it also asks everything after it again. Before it clears more than 5 results, it says how many and waits for "yes".
- **Outside, but no STOP:** a protecting step keeps the rest closed. Measure again with `--redo STEP`, or the owner decides: `--accept STEP --why "..."`.
- **Wi-Fi (M4, first and second board; M12, first board):** the program asks for name, password and channel. They go into the board only, never into a file, and are erased from the board after each part.
- After M6 and M7, write the result to `boards/chosen.json`, for example `{"phase": "false", "drive": 1}`. All boards then use it.

`boards/` holds the answers and pages of the real boards. It is not in git, because it holds the address of each module.

## When the plan or the board changes

`steps.toml` holds every step: probe points, expected values, and the words of the document that they come from. The program has no value of its own.
A unit test (`scripts/tests/test_board_test_steps.py`) fails if a quoted number changes in the documents, if a new instruction in them is not a step, or if a probe point is
not on the board. Then correct the step, or add the line to `left` at the end of `steps.toml`, with the reason. `own` marks a limit that is our choice.

`./prove_validate.py` proves the program against a simulated board, in about seven minutes: good boards, a fault at every step that protects, wrong answers, a silent computer, and the slips of a person who reads quickly.
