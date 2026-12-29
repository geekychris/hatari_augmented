# Marble Tilt: walkthrough

## Overview

Tilt a floating maze board to roll a marble to the exit: holes, gates, bumpers and sand against the clock, eight levels. Needs an accelerated Falcon (68060).

Machine: **falcon**, program `MARBLE.PRG` (game id `marble_tilt` in `atari_st_games/games.ini`).

## Controls

- Cursor keys / WASD or joystick: tilt the board
- Space / fire: start, B: autopilot, P: pause
- Help / H: rules, Esc: title / quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen with the first board
2. Fire starts level 1, First Roll
3. Tilt the board to roll the marble

## Screenshots

**title**: The title screen with the first board

![title](screenshots/title.png)

**started**: Fire starts level 1, First Roll

![started](screenshots/started.png)

**playing**: Tilt the board to roll the marble

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay marble_tilt --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_marble_tilt   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
