#!/usr/bin/env python3
"""Replays every game's walkthrough on the real emulator, one test per game id.

Each replay runs in a subprocess with a timeout (walkthrough.replay_subprocess), starting
Hatari through the DevBench's launcher and cold-resetting it (--reset).  Skips, with the
reason, when Hatari, the TOS image, the games checkout or the built PRG is missing.  CI
(ci/walkthroughs.sh) sets REQUIRE_WALKTHROUGH=1, which makes each of those a failure.

Environment: HATARI (binary), AGENT_ROMS (ROM directory), AGENT_PORT, AGENT_LOG,
WALKTHROUGH_TIMEOUT (seconds), WALKTHROUGH_SHARD=i/n (only every n-th game, from the i-th).
Games listed in walkthroughs/uncovered.txt ("id: reason") are skipped.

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


REQUIRE = os.environ.get("REQUIRE_WALKTHROUGH") == "1"


def ids():
    p = os.path.join(wt.ROOT, "games.ids")
    if not os.path.exists(p):
        return []
    with open(p) as f:
        return [l.strip() for l in f if l.strip()]


def uncovered():
    """id -> reason, for games that cannot be replayed."""
    p = os.path.join(wt.ROOT, "uncovered.txt")
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:
        rows = [l.split(":", 1) for l in f if l.strip() and not l.startswith("#")]
    return {r[0].strip(): r[1].strip() if len(r) > 1 else "" for r in rows}


def shard(all_ids, spec):
    """The games of shard "i/n" (empty spec: all).  ValueError on a bad spec."""
    if not spec:
        return all_ids
    i, n = (int(x) for x in spec.split("/"))
    if not 0 <= i < n:
        raise ValueError("WALKTHROUGH_SHARD=%s: want i/n with 0 <= i < n" % spec)
    return all_ids[i::n]


def hatari_built():
    env = os.environ.get("HATARI")
    cands = [env] if env else [os.path.join(launcher.REPO, b) for b in
                               ("build/src/hatari", "build/src/Hatari.app/Contents/MacOS/Hatari")]
    return os.path.exists(launcher.RUN_SCRIPT) and any(os.access(c, os.X_OK) for c in cands)


def log_tail():
    try:
        with open(os.environ.get("AGENT_LOG", "/tmp/hatari-agent.log"), errors="replace") as f:
            return "".join(f.readlines()[-30:])
    except OSError as e:
        return "(no Hatari log: %s)" % e


class WalkthroughReplay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hatari = launcher.Launcher(launcher.DEFAULT_INI) if os.path.exists(launcher.DEFAULT_INI) else None

    def unavailable(self, reason):
        if REQUIRE:
            self.fail(reason)
        self.skipTest(reason)

    def replay(self, gid):
        if gid in uncovered():
            self.skipTest("not covered: %s" % uncovered()[gid])
        if self.hatari is None:
            self.unavailable("games checkout not found (set ATARI_GAMES_DIR): %s" % launcher.DEFAULT_INI)
        game = next((g for g in self.hatari.games if g.id == gid), None)
        if game is None:
            self.unavailable("%s is not in games.ini" % gid)
        if not os.path.exists(os.path.join(game.build_dir, game.program)):
            self.unavailable("%s is not built (make in %s)" % (game.program, game.dir))
        if not os.path.exists(game.tos):
            self.unavailable("TOS image missing: tools/agent/fetch-emutos.sh")
        if not hatari_built():
            self.unavailable("Hatari is not built")
        self.hatari.port = PORT
        try:
            self.hatari.play(game, build=False, log=lambda m: None)
            rc, out = wt.replay_subprocess(gid, PORT, TIMEOUT, extra=["--reset"])
        except RuntimeError as e:
            self.fail("%s\n%s" % (e, log_tail()))
        finally:
            self.hatari.stop(lambda m: None)
        self.assertEqual(rc, 0, "%s\n--- Hatari log ---\n%s" % (out, log_tail()))


for _gid in shard(ids(), os.environ.get("WALKTHROUGH_SHARD")):
    setattr(WalkthroughReplay, "test_" + _gid, (lambda gid: lambda self: self.replay(gid))(_gid))

if __name__ == "__main__":
    unittest.main()
