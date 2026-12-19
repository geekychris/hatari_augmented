#!/usr/bin/env python3
"""Replays every game's walkthrough on the real emulator, one test per game id.

Each replay runs in a subprocess with a timeout (walkthrough.replay_subprocess), starting
Hatari through the DevBench's launcher.  Skips, with the reason, when Hatari, the TOS
image, the games checkout or the built PRG is missing; not run in CI.

    ATARI_GAMES_DIR=../atari_st_games python3 tools/games/test_walkthrough_replay.py
    python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_uranus_lander
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import launcher  # noqa: E402
import walkthrough as wt  # noqa: E402

TIMEOUT = int(os.environ.get("WALKTHROUGH_TIMEOUT", "300"))
PORT = int(os.environ.get("AGENT_PORT", "7777"))


def ids():
    p = os.path.join(wt.ROOT, "games.ids")
    return [l.strip() for l in open(p) if l.strip()] if os.path.exists(p) else []


class WalkthroughReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hatari = launcher.Launcher(launcher.DEFAULT_INI) if os.path.exists(launcher.DEFAULT_INI) else None

    def replay(self, gid):
        if self.hatari is None:
            self.skipTest("games checkout not found (set ATARI_GAMES_DIR): %s" % launcher.DEFAULT_INI)
        game = next((g for g in self.hatari.games if g.id == gid), None)
        if game is None:
            self.skipTest("%s is not in games.ini" % gid)
        if not os.path.exists(os.path.join(game.build_dir, game.program)):
            self.skipTest("%s is not built (make in %s)" % (game.program, game.dir))
        if not os.path.exists(game.tos):
            self.skipTest("TOS image missing: tools/agent/fetch-emutos.sh")
        if not os.path.exists(launcher.RUN_SCRIPT) or not any(
                os.access(os.path.join(launcher.REPO, b), os.X_OK) for b in ("build/src/hatari", "build/src/Hatari.app/Contents/MacOS/Hatari")):
            self.skipTest("Hatari is not built")
        self.hatari.port = PORT
        self.hatari.play(game, build=False, log=lambda m: None)
        try:
            rc, out = wt.replay_subprocess(gid, PORT, TIMEOUT)
        finally:
            self.hatari.stop(lambda m: None)
        self.assertEqual(rc, 0, out)


class SampleLive(unittest.TestCase):
    """The sample script on real Hatari: needs a dbtest PRG built for the ST (not part of this repo's CI)."""

    def test_dbtest_live(self):
        self.skipTest("dbtest has no ST PRG build in this repository; the sample is replayed against the "
                      "fake agent in test_walkthrough_sample (needs Hatari, TOS and a built dbtest.prg)")


for _gid in ids():
    setattr(WalkthroughReplay, "test_" + _gid, (lambda gid: lambda self: self.replay(gid))(_gid))

if __name__ == "__main__":
    unittest.main()
