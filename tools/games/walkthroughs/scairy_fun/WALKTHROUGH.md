# ScAIry Fun: walkthrough

## Overview

A self-driving car: score while the autopilot drives, take over just before it gets something wrong. Music and voice. Needs an accelerated Falcon (68060).

Machine: **falcon**, program `SCAIRY.PRG` (game id `scairy_fun` in `atari_st_games/games.ini`).

## Controls

- Left / right: steer, down: brake (both take over), up: accelerate
- Space / fire: autopilot on / off, V: view, Return: start
- P: pause, Help / H: rules, Esc: title / quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The game opens on its How to play pages
2. Return starts route 1
3. Take over from the autopilot: accelerate and steer

## Screenshots

**title**: The game opens on its How to play pages

![title](screenshots/title.png)

**started**: Return starts route 1

![started](screenshots/started.png)

**playing**: Take over from the autopilot: accelerate and steer

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay scairy_fun --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_scairy_fun   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
