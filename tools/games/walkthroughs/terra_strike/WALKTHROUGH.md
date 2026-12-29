# Terra Strike: walkthrough

## Overview

Zarch-style landscape shooter over a wrapping fractal island: destroy the tanks, buildings and ships, land on the pad to refuel. MOD music. Needs an accelerated Falcon (68060).

Machine: **falcon**, program `TERRA.PRG` (game id `terra_strike` in `atari_st_games/games.ini`).

## Controls

- Arrows / joystick: turn, climb / dive, A / Z: throttle
- Space / Alt / fire: cannon, Return: start
- P: pause, Esc: title / quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen over the island
2. Return starts level 1, landed on the pad
3. Lift off and turn

## Screenshots

**title**: The title screen over the island

![title](screenshots/title.png)

**started**: Return starts level 1, landed on the pad

![started](screenshots/started.png)

**playing**: Lift off and turn

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay terra_strike --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_terra_strike   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
