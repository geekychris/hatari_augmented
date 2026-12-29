# Stack Tower: walkthrough

## Overview

The falling-block puzzle wrapped round a tower: no side walls, rings clear only when the back is full too. Three modes, MOD music. Needs an accelerated Falcon (68060).

Machine: **falcon**, program `STACKTWR.PRG` (game id `stack_tower` in `atari_st_games/games.ini`).

## Controls

- Left / right: turn the tower, up / X: rotate, Z: rotate back
- Down: soft drop, Space / fire: hard drop, C: hold, G: ghost
- P: pause, Help / H: rules, Esc: title / quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen with the mode and level menu
2. Fire starts a marathon: the first block falls around the tower
3. Turn the tower, rotate the block and drop it

## Screenshots

**title**: The title screen with the mode and level menu

![title](screenshots/title.png)

**started**: Fire starts a marathon: the first block falls around the tower

![started](screenshots/started.png)

**playing**: Turn the tower, rotate the block and drop it

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay stack_tower --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_stack_tower   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
