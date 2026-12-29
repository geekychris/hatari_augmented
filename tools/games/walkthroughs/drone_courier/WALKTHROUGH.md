# Drone Courier: walkthrough

## Overview

Parcel deliveries by drone across a city of towers: depot to customer against the clock, mind the battery. Needs an accelerated Falcon (68060).

Machine: **falcon**, program `DRONE.PRG` (game id `drone_courier` in `atari_st_games/games.ini`).

## Controls

- Up / down (W / S): forward / back, left / right (A / D): turn
- Space / fire: climb, B: autopilot, P: pause
- Help / H: rules, Esc: title / quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen over the city
2. Fire starts day 1: the drone lifts off with a parcel
3. Climb, fly forward and turn towards the delivery pad

## Screenshots

**title**: The title screen over the city

![title](screenshots/title.png)

**started**: Fire starts day 1: the drone lifts off with a parcel

![started](screenshots/started.png)

**playing**: Climb, fly forward and turn towards the delivery pad

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay drone_courier --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_drone_courier   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
