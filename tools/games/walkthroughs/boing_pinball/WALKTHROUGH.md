# Boing Pinball: walkthrough

## Overview

Pinball with three tables and the Boing ball: the classic Amiga tilted, scrolling view with a dot-matrix display. MOD music. Needs an accelerated Falcon (68060).

Machine: **falcon**, program `BOINGPIN.PRG` (game id `boing_pinball` in `atari_st_games/games.ini`).

## Controls

- Left Shift / Z / Alt: left flippers, right Shift / /: right
- Space / down / Return: plunger, left / right / up: nudge
- Title: left / right table, fire / F1 start. P: pause, Esc: title / quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen: choose one of three tables
2. Fire starts the Comet Tour table
3. Pull the plunger to launch the ball, then flip

## Screenshots

**title**: The title screen: choose one of three tables

![title](screenshots/title.png)

**started**: Fire starts the Comet Tour table

![started](screenshots/started.png)

**playing**: Pull the plunger to launch the ball, then flip

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay boing_pinball --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_boing_pinball   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
