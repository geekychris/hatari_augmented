# Bullion Dash: walkthrough

## Overview

Puzzle platformer: collect the gold, dig traps for the guards, escape. With the built-in level editor (E on the title).

Machine: **ste**, program `BULLION.PRG` (game id `bullion_dash` in `atari_st_games/games.ini`).

## Controls

- Cursor keys or joystick: run and climb
- Space / Return / fire + left or right: dig
- Fire: start, E: editor, Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen with the controls and legend
2. Fire starts level 1: ladders, bricks and five pieces of gold
3. Run and dig

## Screenshots

**title**: The title screen with the controls and legend

![title](screenshots/title.png)

**started**: Fire starts level 1: ladders, bricks and five pieces of gold

![started](screenshots/started.png)

**playing**: Run and dig

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay bullion_dash --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_bullion_dash   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
