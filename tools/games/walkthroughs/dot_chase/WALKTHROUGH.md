# Dot Chase: walkthrough

## Overview

Maze chase: a ladybug gathers seeds in a hedge maze while four spiders hunt it; a flower turns the tables.

Machine: **ste**, program `DOTCHASE.PRG` (game id `dot_chase` in `atari_st_games/games.ini`).

## Controls

- Cursor keys / WASD or joystick: move
- Space / Return / fire: start, Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen introduces the spiders
2. Fire starts level 1 in the hedge maze
3. Steer the ladybug through the dots

## Screenshots

**title**: The title screen introduces the spiders

![title](screenshots/title.png)

**started**: Fire starts level 1 in the hedge maze

![started](screenshots/started.png)

**playing**: Steer the ladybug through the dots

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay dot_chase --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_dot_chase   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
