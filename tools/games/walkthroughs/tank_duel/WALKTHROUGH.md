# Tank Duel: walkthrough

## Overview

A tank fight in a walled arena, seen from the turret: shells bounce off the walls, four kinds of enemy. Needs an accelerated Falcon (68060).

Machine: **falcon**, program `TANKDUEL.PRG` (game id `tank_duel` in `atari_st_games/games.ini`).

## Controls

- Up / down (W / S): drive, left / right (A / D): turn
- Space / fire: fire, B: autopilot, P: pause
- Help / H: rules, Esc: title / quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen
2. Fire starts round 1 against two enemy tanks
3. Drive, turn and fire

## Screenshots

**title**: The title screen

![title](screenshots/title.png)

**started**: Fire starts round 1 against two enemy tanks

![started](screenshots/started.png)

**playing**: Drive, turn and fire

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay tank_duel --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_tank_duel   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
