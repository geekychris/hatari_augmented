#!/usr/bin/env python3
"""/api/walkthrough/* on a DevBench with a fake agent API (stdlib only)."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devbench  # noqa: E402
import testkit  # noqa: E402

SCRIPT = "caption First part\nrun 3\nkey space\ncaption Second part\njoy left 5\nrun 2\n"
SLOW = "caption Long one\n" + "run 1\n" * 400


class WalkApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = self.tmp.name
        os.makedirs(os.path.join(t, "lander", "build"))
        os.makedirs(os.path.join(t, "lander", "walkthrough", "screenshots"))
        open(os.path.join(t, "lander", "build", "LANDER.PRG"), "wb").close()
        with open(os.path.join(t, "lander", "walkthrough", "walkthrough.inputs"), "w") as f:
            f.write(SCRIPT)
        os.makedirs(os.path.join(t, "plain", "build"))
        self.ini = os.path.join(t, "games.ini")
        with open(self.ini, "w") as f:
            f.write("[launcher]\nport = 1\n\n[lander]\ntitle = Lander\ndir = lander\nprogram = lander.prg\nmachine = ste\n\n"
                    "[plain]\ntitle = Plain\ndir = plain\nprogram = plain.prg\nmachine = st\n")
        self.agent, _, _, _, _ = testkit.dbtest_rig()
        self.addCleanup(self.agent.stop_server)
        self.srv = devbench.serve(0, self.agent.port, self.ini)
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.srv.shutdown)
        self.bench = devbench.Handler.bench
        self.started = []
        self.bench.run = lambda gid, build=True: (self.started.append((gid, build)) or {"ok": True, "output": ""})
        self.base = "http://127.0.0.1:%d" % self.srv.server_address[1]

    def j(self, method, path, body=None):
        req = urllib.request.Request(self.base + path, method=method, data=json.dumps(body).encode() if body is not None else None)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def wait_done(self):
        for _ in range(500):
            s = self.j("GET", "/api/walkthrough/status")[1]
            if not s["running"]:
                return s
            time.sleep(0.02)
        self.fail("walkthrough did not finish")

    def test_list(self):
        code, d = self.j("GET", "/api/walkthrough/list")
        self.assertEqual(code, 200)
        by = {w["id"]: w for w in d["walkthroughs"]}
        self.assertEqual(by["lander"]["captions"], ["First part", "Second part"])
        self.assertFalse(by["lander"]["recorded"])
        self.assertFalse(by["plain"]["available"])

    def test_list_includes_the_recorded_sample(self):
        code, d = self.j("GET", "/api/walkthrough/list")
        sample = {w["id"]: w for w in d["walkthroughs"]}["dbtest"]
        self.assertTrue(sample["recorded"])
        self.assertTrue(sample["sample"])
        self.assertEqual(len(sample["captions"]), 3)
        code, err = self.j("POST", "/api/walkthrough/play", {"game": "dbtest"})
        self.assertEqual(code, 409)

    def test_play_runs_the_script_and_reports_captions(self):
        code, s = self.j("POST", "/api/walkthrough/play", {"game": "lander", "build": False})
        self.assertEqual(code, 200)
        self.assertEqual(self.started, [("lander", False)])
        done = self.wait_done()
        self.assertTrue(done["finished"])
        self.assertEqual((done["caption"], done["n"], done["of"]), ("Second part", 2, 2))
        self.assertIsNone(done["error"])
        paths = [p for m, p, q in self.agent.log if p.startswith(("/emu/run", "/input"))]
        hold = lambda path: [path, "/emu/run", path, "/emu/run"]     # press, N frames, release, 1 frame
        self.assertEqual(paths, ["/emu/run"] + hold("/input/key") + hold("/input/joystick") + ["/emu/run"])

    def test_errors(self):
        self.assertEqual(self.j("POST", "/api/walkthrough/play", {})[0], 400)
        self.assertEqual(self.j("POST", "/api/walkthrough/play", {"game": "nope"})[0], 404)
        self.assertEqual(self.j("POST", "/api/walkthrough/play", {"game": "plain"})[0], 404)
        self.assertEqual(self.j("GET", "/api/walkthrough/bogus")[0], 404)
        self.assertEqual(self.j("GET", "/api/health")[1]["features"].count("walkthroughs"), 1)

    def test_stop_and_no_double_play(self):
        with open(os.path.join(self.tmp.name, "lander", "walkthrough", "walkthrough.inputs"), "w") as f:
            f.write(SLOW)
        self.assertEqual(self.j("POST", "/api/walkthrough/play", {"game": "lander"})[0], 200)
        self.assertEqual(self.j("POST", "/api/walkthrough/play", {"game": "lander"})[0], 409)
        s = self.j("POST", "/api/walkthrough/stop", {})[1]
        self.assertFalse(s["running"])
        self.assertTrue(s["stopped"])
        self.assertLess(len([1 for m, p, q in self.agent.log if p == "/emu/run"]), 400)

    def test_agent_down_is_an_error_not_a_crash(self):
        self.agent.stop_server()
        self.j("POST", "/api/walkthrough/play", {"game": "lander"})
        s = self.wait_done()
        self.assertIsNotNone(s["error"])
        self.assertEqual(self.j("GET", "/api/health")[0], 200)


if __name__ == "__main__":
    unittest.main()
