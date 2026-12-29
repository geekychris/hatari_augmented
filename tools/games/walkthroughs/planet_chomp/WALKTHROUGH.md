# Planet Chomp: walkthrough

## Overview

Maze chase on a tiny planet: the maze wraps round a sphere. Grab a golden key to turn the tables. Needs an accelerated Falcon (68060).

Machine: **falcon**, program `PCHOMP.PRG` (game id `planet_chomp` in `atari_st_games/games.ini`).

## Controls

- Cursor keys / WASD or joystick: steer, Q / E: spin the view
- C: whole planet, P: pause, Space: start, Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen over the maze planet
2. Space starts level 1 on the planet
3. Steer the chomper around the maze, eating crumbs

## Screenshots

**title**: The title screen over the maze planet

![title](screenshots/title.png)

**started**: Space starts level 1 on the planet

![started](screenshots/started.png)

**playing**: Steer the chomper around the maze, eating crumbs

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay planet_chomp --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_planet_chomp   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
