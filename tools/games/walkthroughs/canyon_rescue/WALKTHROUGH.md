# Canyon Rescue: walkthrough

## Overview

Fly the valleys of a fractal planet and rescue downed pilots; some are mimics in disguise. Falcon030 true colour.

Machine: **falcon**, program `CANYON.PRG` (game id `canyon_rescue` in `atari_st_games/games.ini`).

## Controls

- A/D or left/right: turn, W/up: thrust, S/down: brake
- Q/Z: pitch, Space: fire / start, L: land
- Return: restart, Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The game boots into an attract flight over the canyon
2. A first press leaves the attract flight for the title and mission briefing
3. A second press starts the mission over the canyon
4. Turn, thrust and fire

## Screenshots

**title**: A first press leaves the attract flight for the title and mission briefing

![title](screenshots/title.png)

**started**: A second press starts the mission over the canyon

![started](screenshots/started.png)

**playing**: Turn, thrust and fire

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay canyon_rescue --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_canyon_rescue   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
