#!/usr/bin/env python3
"""Walkthrough format, player and the checked-in walkthroughs (stdlib only, no emulator)."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import walkthrough as wt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = """# a comment
caption Boot to the title        # captions are verbatim
run 100
key space
key return 4
keydown left
keyup left
type hello\\n
joy left,fire 12
joy none
mouse 160 100
mouse rel -3 4
click
click right 10 20
shot a
run 5
shot b
expect running
expect console "Hello"
expect screen_not_blank
expect screen_differs a b
expect mem 0x400 2 == 0x1234
"""


class FakeAgent:
    """api(method, path, params): records calls, answers what the player asks for."""

    def __init__(self, blank=False, console="Hello world", mem=0x1234, state="paused"):
        self.calls, self.blank, self.console, self.mem, self.state = [], blank, console, mem, state
        self.frame = 0

    def __call__(self, method, path, params=None):
        self.calls.append((method, path, dict(params or {})))
        if path == "/screen":
            self.frame += 1
            f = self.frame
            px = (lambda x, y: (0, 0, 0)) if self.blank else (lambda x, y: ((x * 7 + f) % 256, y % 256, f % 256))
            return 200, "image/png", wt.make_png(8, 6, px)
        if path == "/status":
            return 200, "application/json", json.dumps({"ok": True, "state": self.state}).encode()
        if path == "/console":
            return 200, "application/json", json.dumps({"ok": True, "text": self.console}).encode()
        if path == "/mem":
            return 200, "application/json", json.dumps({"ok": True, "hex": "%04x" % self.mem}).encode()
        return 200, "application/json", b'{"ok":true}'


class Grammar(unittest.TestCase):
    def test_sample_parses_to_the_expected_steps(self):
        steps = wt.parse(SAMPLE)
        self.assertEqual([s.op for s in steps], ["caption", "run", "key", "key", "keydown", "keyup", "type", "joy", "joy",
                                                 "mouse", "mouse", "click", "click", "shot", "run", "shot", "expect",
                                                 "expect", "expect", "expect", "expect"])
        self.assertEqual(steps[0].kw["text"], "Boot to the title        # captions are verbatim")
        self.assertEqual(steps[2].kw, {"key": "space", "frames": 2})
        self.assertEqual(steps[3].kw, {"key": "return", "frames": 4})
        self.assertEqual(steps[6].kw["text"], "hello\n")
        self.assertEqual(steps[7].kw, {"dirs": "left,fire", "frames": 12})
        self.assertEqual(steps[10].kw, {"dx": -3, "dy": 4})
        self.assertEqual(steps[12].kw, {"button": "right", "x": 10, "y": 20})
        self.assertEqual(steps[-1].kw["addr"], 0x400)
        self.assertEqual(wt.validate(steps), [])

    def test_errors_carry_line_numbers(self):
        bad = [("caption\n", 1), ("run x\n", 1), ("\n\nrun 0\n", 3), ("run 1 2\n", 1), ("joy up,sideways\n", 1),
               ("key\n", 1), ("mouse 1\n", 1), ("click middle\n", 1), ("shot bad name\n", 1), ("expect nothing\n", 1),
               ("expect mem 1 3 == 1\n", 1), ("expect mem 1 2 ~ 1\n", 1), ("fly away\n", 1), ("caption ok\nrun 99999999\n", 2),
               ('type\n', 1), ('expect console "unterminated\n', 1)]
        for text, line in bad:
            with self.assertRaises(wt.ParseError, msg=text) as c:
                wt.parse(text)
            self.assertEqual(c.exception.line, line, text)
            self.assertIn("line %d" % line, str(c.exception))

    def test_validate_cross_checks(self):
        self.assertIn("no caption line", wt.validate(wt.parse("run 1\n")))
        probs = wt.validate(wt.parse("caption x\nexpect screen_differs a b\n"))
        self.assertEqual(len(probs), 2)


class PlayerTest(unittest.TestCase):
    def play(self, text=SAMPLE, **kw):
        api = FakeAgent(**kw)
        events = []
        pl = wt.Player(api, on_event=lambda *a: events.append(a))
        pl.play(wt.parse(text))
        return api, events, pl

    def test_calls_in_order(self):
        api, events, _ = self.play()
        paths = [(m, p) for m, p, _ in api.calls]
        self.assertEqual(paths[:3], [("POST", "/emu/run"), ("POST", "/input/key"), ("POST", "/input/key")])
        self.assertEqual(api.calls[0][2], {"frames": 100, "pause": 1})
        self.assertEqual(api.calls[1][2], {"key": "space", "action": "press", "frames": 2})
        self.assertEqual(api.calls[3][2], {"key": "left", "action": "down"})
        self.assertEqual(api.calls[4][2], {"key": "left", "action": "up"})
        self.assertEqual(api.calls[5], ("POST", "/input/type", {"text": "hello\n"}))
        self.assertEqual(api.calls[6][2], {"port": 1, "dirs": "left,fire", "frames": 12})
        self.assertEqual(api.calls[8], ("POST", "/input/mouse", {"x": 160, "y": 100}))
        self.assertEqual(api.calls[9], ("POST", "/input/mouse", {"dx": -3, "dy": 4}))
        self.assertEqual(api.calls[10], ("POST", "/input/click", {"button": "left", "action": "click"}))
        self.assertEqual(api.calls[11][2], {"button": "right", "action": "click", "x": 10, "y": 20})
        self.assertEqual(events[0][0], "caption")
        self.assertEqual(events[0][3], {"text": "Boot to the title        # captions are verbatim", "n": 1, "of": 1})
        self.assertEqual(events[-1][0], "done")

    def test_expectations_pass(self):
        self.play()

    def test_expectations_fail_with_the_line(self):
        for kw, text in [({"state": "stopped"}, "expect running\n"), ({"console": "nope"}, 'expect console "Hello"\n'),
                         ({"blank": True}, "expect screen_not_blank\n"), ({"mem": 7}, "expect mem 0x400 2 == 0x1234\n")]:
            with self.assertRaises(wt.ExpectFailed, msg=text) as c:
                self.play("caption c\n" + text, **kw)
            self.assertIn("line 2", str(c.exception))

    def test_identical_screens_fail_screen_differs(self):
        api = FakeAgent()
        orig = api.__call__
        shots = {}

        class Same(FakeAgent):
            def __call__(self, method, path, params=None):
                if path == "/screen":
                    self.calls.append((method, path, {}))
                    return 200, "image/png", wt.make_png(4, 4, lambda x, y: (x, y, 0))
                return super().__call__(method, path, params)
        pl = wt.Player(Same())
        with self.assertRaises(wt.ExpectFailed):
            pl.play(wt.parse("caption c\nshot a\nshot b\nexpect screen_differs a b\n"))

    def test_agent_errors_surface(self):
        def api(m, p, params=None):
            return 409, "application/json", b'{"ok":false,"error":"not paused"}'
        with self.assertRaises(RuntimeError) as c:
            wt.Player(api).play(wt.parse("caption c\nrun 1\n"))
        self.assertIn("not paused", str(c.exception))

    def test_stop_flag(self):
        flag = {"stop": False}
        events = []

        def on(kind, i, n, info):
            events.append(kind)
            if kind == "step" and info.op == "run":
                flag["stop"] = True
        api = FakeAgent()
        done = wt.Player(api, on_event=on, stop=lambda: flag["stop"]).play(wt.parse("caption c\nrun 1\nrun 2\nrun 3\n"))
        self.assertFalse(done)
        self.assertEqual(len([c for c in api.calls if c[1] == "/emu/run"]), 1)
        self.assertEqual(events[-1], "stopped")

    def test_shots_saved(self):
        with tempfile.TemporaryDirectory() as d:
            wt.Player(FakeAgent(), shots_dir=d).play(wt.parse("caption c\nshot one\nshot two\n"))
            self.assertEqual(sorted(os.listdir(d)), ["one.png", "two.png"])
            self.assertEqual(open(os.path.join(d, "one.png"), "rb").read()[:4], b"\x89PNG")

    def test_png_decoding(self):
        png = wt.make_png(5, 4, lambda x, y: (10, 20, 30))
        self.assertEqual(wt.colour_count(png), 1)
        w, h, ch, rows = wt.png_pixels(wt.make_png(3, 2, lambda x, y: (x, y, 9)))
        self.assertEqual((w, h, ch), (3, 2, 3))
        self.assertEqual(rows[1][3:6], bytes([1, 1, 9]))
        with self.assertRaises(ValueError):
            wt.png_pixels(b"not a png")

    def test_replay_subprocess_times_out(self):
        rc, out = wt.replay_subprocess("no_such_game", port=1, timeout=30)
        self.assertEqual(rc, 2)                         # a clean "no walkthrough" exit, not a hang
        self.assertIn("no walkthrough", out)


class CheckedInWalkthroughs(unittest.TestCase):
    def dirs(self):
        return sorted(d for d in os.listdir(wt.ROOT) if os.path.isdir(os.path.join(wt.ROOT, d)))

    def test_every_directory_is_complete(self):
        self.assertGreater(len(self.dirs()), 30)
        for gid in self.dirs():
            d = os.path.join(wt.ROOT, gid)
            self.assertEqual(wt.check_dir(d), [], gid)
            steps = wt.parse(open(os.path.join(d, "walkthrough.inputs"), encoding="utf-8").read())
            self.assertGreaterEqual(len(wt.captions(steps)), 1, gid)

    def test_ids_file_matches_directories(self):
        ids = [l.strip() for l in open(os.path.join(wt.ROOT, "games.ids")) if l.strip()]
        self.assertEqual(sorted(ids), self.dirs())

    def test_every_game_in_games_ini_has_a_walkthrough(self):
        ini = os.path.join(os.environ.get("ATARI_GAMES_DIR") or os.path.join(wt.HERE, "..", "..", "..", "atari_st_games"), "games.ini")
        if not os.path.exists(ini):
            self.skipTest("games.ini not available (set ATARI_GAMES_DIR)")
        missing = [g["id"] for g in wt.read_ini(ini) if g["id"] not in self.dirs()]
        self.assertEqual(missing, [])

    def test_status_is_honest_about_recording(self):
        for gid in self.dirs():
            d = os.path.join(wt.ROOT, gid)
            shots = [f for f in os.listdir(os.path.join(d, "screenshots")) if f.endswith((".png", ".gif"))]
            with open(os.path.join(d, "WALKTHROUGH.md"), encoding="utf-8") as f:
                text = f.read()
            if not shots:
                self.assertIn("not yet recorded", text, gid)

    def test_coverage_lists_every_game(self):
        with open(os.path.join(wt.ROOT, "COVERAGE.md"), encoding="utf-8") as f:
            cov = f.read()
        for gid in self.dirs():
            self.assertEqual(cov.count("`%s`" % gid), 1, gid)

    def test_index_lists_every_game(self):
        with open(os.path.join(wt.ROOT, "INDEX.md"), encoding="utf-8") as f:
            idx = f.read()
        for gid in self.dirs():
            self.assertIn("`%s`" % gid, idx)


class Scaffold(unittest.TestCase):
    def test_scaffold_from_an_ini(self):
        with tempfile.TemporaryDirectory() as t:
            ini = os.path.join(t, "games.ini")
            open(ini, "w").write("[launcher]\nport = 1\n\n[demo_game]\ntitle = Demo Game\ndir = demo\nprogram = DEMO.PRG\n"
                                 "machine = ste\ndescription = A demo.\n    Two lines.\ncontrols = Cursor keys: move\n    Space: start\n")
            made = wt.scaffold(ini, root=os.path.join(t, "w"))
            self.assertEqual(len(made), 2)
            d = os.path.join(t, "w", "demo_game")
            self.assertEqual(wt.check_dir(d), [])
            self.assertEqual(wt.scaffold(ini, root=os.path.join(t, "w")), [])    # idempotent: nothing overwritten
            self.assertIn("A demo. Two lines.", open(os.path.join(d, "WALKTHROUGH.md")).read())


if __name__ == "__main__":
    unittest.main()
