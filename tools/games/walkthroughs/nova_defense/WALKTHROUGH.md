# Nova Defense: walkthrough

## Overview

Fixed-screen alien shooter: 48 aliens in staggered rows, crystal shields and a comet.

Machine: **st**, program `NOVA.PRG` (game id `nova_defense` in `atari_st_games/games.ini`).

## Controls

- Mouse, cursor keys / A,D or joystick: move
- Left button, Space, Alt or fire: shoot
- Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen: know your enemy
2. Space starts wave 1: the swarm forms above the three bunkers
3. Slide along the bottom and shoot at the swarm

## Screenshots

**title**: The title screen: know your enemy

![title](screenshots/title.png)

**started**: Space starts wave 1: the swarm forms above the three bunkers

![started](screenshots/started.png)

**playing**: Slide along the bottom and shoot at the swarm

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay nova_defense --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_nova_defense   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
