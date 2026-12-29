# Jump Quest: walkthrough

## Overview

Platformer with RJ and Dale, one or two players.

Machine: **ste**, program `JUMPQST.PRG` (game id `jump_quest` in `atari_st_games/games.ini`).

## Controls

- Cursor keys, WASD or joystick: move
- Space, Alt, Z, X or fire: jump
- Return: start, Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen: pick a player
2. Fire starts level 1
3. Run and jump

## Screenshots

**title**: The title screen: pick a player

![title](screenshots/title.png)

**started**: Fire starts level 1

![started](screenshots/started.png)

**playing**: Run and jump

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay jump_quest --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_jump_quest   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
