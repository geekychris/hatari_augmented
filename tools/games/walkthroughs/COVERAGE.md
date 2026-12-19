# Walkthrough coverage (RETROKIT-26)

**Recorded: 0 of 38 games.** Recording needs a real Hatari run of each game, and none of the
inputs below exist in this repository or in Jenkins pr-check:

- the `atari_st_games` checkout (`ATARI_GAMES_DIR`; game sources and `games.ini` live in a separate repository, see `chore/move-games-out`),
- the built game PRGs (`make` in each game directory with the ST toolchain),
- a TOS image (`tools/agent/fetch-emutos.sh`),
- a built Hatari with the agent port.

No `expect` lines or screenshots are invented: they are only recorded from real runs, so every
walkthrough stays "not yet recorded" and its `WalkthroughReplay.test_<id>` skips with the reason above.

## How to record a game (on a machine with the checkout)

1. `ATARI_GAMES_DIR=... tools/games/launcher.py` (or DevBench) to start the game under Hatari.
2. `python3 tools/games/walkthrough.py record <id>` to write `walkthrough.inputs` (with `expect` lines), `WALKTHROUGH.md` and `screenshots/`.
3. `python3 tools/games/walkthrough.py index`, then run `test_walkthrough_replay` to confirm the replay passes.

Remaining for CI: provide Hatari, TOS and the PRGs to pr-check (infrastructure outside this repository).

## Games

All of these are blocked by the same missing inputs:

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
