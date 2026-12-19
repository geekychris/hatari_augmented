# dbtest: walkthrough

## Overview

Sample walkthrough of the bundled debug-test program `tools/devbench/testprog/dbtest.s`, the project the
debugger tests drive. It shows the walkthrough tooling end to end (record, replay, expect lines); it is not a game.

## Controls

None: the script only runs frames and reads memory.

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order:

1. dbtest is loaded and still at its first instruction: the palette is black
2. Run two frames: the program sets palette register 0 and counts its loop
3. The loop counter in memory reached 4

## Screenshots

**before**: dbtest is loaded and still at its first instruction: the palette is black

![before](screenshots/before.png)

**after**: Run two frames: the program sets palette register 0 and counts its loop

![after](screenshots/after.png)

**done**: The loop counter in memory reached 4

![done](screenshots/done.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay dbtest --port <agent port>
python3 tools/devbench/testkit.py                 # serves the fake agent this was recorded on
python3 tools/games/test_walkthrough_sample.py    # replay in a subprocess, plus failure and timeout cases
```

## Status

**Recorded on: the deterministic fake agent (tools/devbench/testkit.py) running dbtest.** The screenshots are rendered by that fake from machine state (background = palette
register 0, bar = loop counter), so they show the tooling, not real Atari video. The same script is also
registered as a live test on real Hatari (`test_walkthrough_replay`), which is skipped where Hatari and TOS are
missing and has not been run here. Per-game walkthroughs are out of scope for RETROKIT-14 (see RETROKIT-26).
