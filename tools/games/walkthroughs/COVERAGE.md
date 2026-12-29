# Walkthrough coverage (RETROKIT-26)

**Recorded: 38 of 38 games**, each with a replay test (`test_walkthrough_replay.WalkthroughReplay.test_<id>`)
that Jenkins pr-check runs on the Hatari it builds (`ci/walkthroughs.sh`). No game of `games.ini` is left out.

Not covered, because they are not games in `games.ini` (libraries, menus, demos, tools): `a3d_falcon`,
`falcon_3do`, `falcon_port`, `st_port`, `st_launcher`, `gemdemo`, `interact`, `tools`.

## What a replay checks

The game's own console lines for its title and play states, that the screen is not blank, that the screen
changes during play, and that the CPU is not stopped. It does not compare screenshots pixel by pixel (some
games differ from run to run), and it plays only a few seconds: it is not a test that a level can be finished.

## Pinned inputs

* games: `geekychris/atari_st_games` at `281551e98e81b86d0b94d8d68b0ad277dfe9f77e`
* TOS: EmuTOS 1.4 (192k for `st`, 1024k for the others)
* toolchain: the m68k-atari-mintelf tarballs of `tools/agent/fetch-cross-mint.sh`

## Checked-in game binaries

The toolchain is x86-64 binaries only, so that the replays run on any host CPU its output is checked in:
`prebuilt.tar.xz` holds the programs, and `prebuilt.manifest` the games commit and the SHA-256 of every
file the games' Makefiles put in `build/`. Files that are copies of files the games repository tracks
(music, levels) are not in the archive; they are copied from the checkout (`../prebuilt.py`). The programs
are built from the MIT-licensed `atari_st_games` and statically link mintlib and libgcc.

On x86-64 pr-check rebuilds every game and fails if anything differs from the manifest. Elsewhere (arm64
Jenkins) that check is skipped by name, so only an x86-64 run shows that the binaries match the sources.

Moving the games pin (x86-64 only) means recording again and re-packing: change the pin in
`ci/walkthroughs.sh`, build the games in a fresh checkout of it, then

```sh
python3 tools/games/prebuilt.py pack /path/to/atari_st_games \
    tools/games/walkthroughs/prebuilt.tar.xz tools/games/walkthroughs/prebuilt.manifest
```

## Re-recording a game

With the games built and Hatari built with libpng, start the game and record from a cold reset:

```sh
export ATARI_GAMES_DIR=/path/to/atari_st_games
python3 tools/games/launcher.py --play <id> --no-build
python3 tools/games/walkthrough.py record <id> --reset   # checks the expect lines, rewrites shots and WALKTHROUGH.md
python3 tools/games/walkthrough.py index
```

Look at the screenshots before committing them. A game that can no longer be replayed goes, with its reason,
both here and in `uncovered.txt` (`<id>: <reason>`), which makes its replay test skip.

## Games

- `uranus_lander`
- `nova_defense`
- `frank_the_frog`
- `rock_blaster`
- `orbital_patrol`
- `jump_quest`
- `stakattack`
- `dot_chase`
- `lunar_rider`
- `pea_shooter_blast`
- `canyon_rescue`
- `void_trader`
- `sky_knights`
- `orb_hunter`
- `ace_pilot`
- `bullion_dash`
- `rj_birthday`
- `spectral_keep`
- `rolling_steel`
- `planet_chomp`
- `emberkeep`
- `warden_keep`
- `miner_meteor`
- `block_breaker_3d`
- `marble_tilt`
- `harbour_crane`
- `tank_duel`
- `orbit_docking`
- `stack_tower`
- `ridge_runner`
- `drone_courier`
- `canyon_rail`
- `lander_3d`
- `boing_pinball`
- `scairy_fun`
- `terra_strike`
- `ace_pilot2`
- `rotoball`
