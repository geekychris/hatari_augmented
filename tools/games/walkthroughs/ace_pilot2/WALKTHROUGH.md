# Ace Pilot 2: walkthrough

## Overview

A biplane war in 3D over the trenches and the river Sellen: eight missions of dogfights, balloons, escorts and ground attack, from behind or from the cockpit. Needs an accelerated Falcon (68060).

Machine: **falcon**, program `ACEPILT2.PRG` (game id `ace_pilot2` in `atari_st_games/games.ini`).

## Controls

- Left / right: bank, up / down: nose down / up (I inverts)
- Space / fire: guns, A / Z: throttle, V / C: view, B: autopilot
- Return / F1: start, P: pause, Help / H: how to fly, Esc: title / quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen: choose the mission
2. Fire opens the briefing and a second press takes off
3. Bank over the front line and fire

## Screenshots

**title**: The title screen: choose the mission

![title](screenshots/title.png)

**started**: Fire opens the briefing and a second press takes off

![started](screenshots/started.png)

**playing**: Bank over the front line and fire

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay ace_pilot2 --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_ace_pilot2   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
