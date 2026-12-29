#!/usr/bin/env python3
"""The sample walkthrough (samples/dbtest) recorded and replayed against the deterministic fake agent
running the bundled dbtest program.  Needs no emulator, TOS or games checkout; each replay runs in its
own subprocess with a timeout (walkthrough.replay_subprocess)."""
import filecmp
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "devbench"))
import testkit  # noqa: E402
import walkthrough as wt  # noqa: E402


class Fresh:
    """A fresh fake agent per replay (a replay assumes the program has not run yet)."""

    def __enter__(self):
        self.agent, self.port = testkit.serve_dbtest()
        return self.port

    def __exit__(self, *a):
        self.agent.stop_server()


class SampleReplay(unittest.TestCase):
    def test_replay_passes_in_subprocess(self):
        with Fresh() as port:
            rc, out = wt.replay_subprocess("dbtest", port, 60)
        self.assertEqual(rc, 0, out)
        self.assertIn("[3/3]", out)
        self.assertTrue(out.rstrip().endswith("ok"))

    def test_failed_expect_nonzero(self):
        with tempfile.TemporaryDirectory() as t:
            d = os.path.join(t, "bad")
            os.makedirs(d)
            with open(os.path.join(d, "walkthrough.inputs"), "w") as f:
                f.write("caption wrong\nrun 5\nexpect mem 0x1005e 2 == 9\n")
            old = wt.SAMPLES
            wt.SAMPLES = t
            self.addCleanup(setattr, wt, "SAMPLES", old)
            with Fresh() as port:
                pl = wt.Player(wt.HttpApi(port))
                with self.assertRaises(wt.ExpectFailed) as cm:
                    pl.play(wt.load("bad")[1])
        self.assertIn("line 3", str(cm.exception))
        self.assertIn("expected == $9", str(cm.exception))

    def test_failed_expect_exit_code_in_subprocess(self):
        with Fresh() as port:
            self.assertTrue(urlopen_poke(port))
            rc, out = wt.replay_subprocess("dbtest", port, 60)
        self.assertEqual(rc, 1)
        self.assertIn("FAILED: line 10", out)

    def test_timeout_kills_subprocess(self):
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(5)                       # accepts connections, never answers
        self.addCleanup(srv.close)
        t0 = time.time()
        rc, out = wt.replay_subprocess("dbtest", srv.getsockname()[1], 3)
        self.assertEqual(rc, -9)
        self.assertIn("timed out", out)
        self.assertLess(time.time() - t0, 20)

    def test_timeout_without_permission_to_signal(self):
        """Some sandboxes (AppArmor) refuse kill(): the child must still stop at the deadline."""
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(5)
        self.addCleanup(srv.close)
        t0 = time.time()
        with mock.patch("subprocess.Popen.send_signal", side_effect=PermissionError(13, "denied")):
            rc, out = wt.replay_subprocess("dbtest", srv.getsockname()[1], 3)
        self.assertEqual(rc, -9)
        self.assertIn("timed out", out)
        self.assertLess(time.time() - t0, 20)


def urlopen_poke(port):
    """Run the program before the replay so 'before' and 'after' screens are identical."""
    import urllib.request
    req = urllib.request.Request("http://127.0.0.1:%d/emu/run" % port, data=b"frames=5&pause=1", method="POST")
    return urllib.request.urlopen(req, timeout=10).status == 200


class SampleRecord(unittest.TestCase):
    def test_record_writes_shots_and_md(self):
        with tempfile.TemporaryDirectory() as t, Fresh() as port:
            names = wt.record("dbtest", port, "test", root=t)
            self.assertEqual(names, ["before", "after", "done"])
            shots = os.path.join(t, "dbtest", "screenshots")
            for n in names:
                with open(os.path.join(shots, n + ".png"), "rb") as f:
                    w, h, _, _ = wt.png_pixels(f.read())
                self.assertEqual((w, h), (64, 40))
            with open(os.path.join(t, "dbtest", "WALKTHROUGH.md"), encoding="utf-8") as f:
                md = f.read()
            pos = [md.index("screenshots/%s.png" % n) for n in names]
            self.assertEqual(pos, sorted(pos))
            for c in wt.captions(wt.load("dbtest")[1]):
                self.assertIn(c, md)
            self.assertIn("Recorded on: test", md)

    def test_committed_files_equal_a_fresh_record(self):
        with tempfile.TemporaryDirectory() as t, Fresh() as port:
            wt.record("dbtest", port, wt_emulator(), root=t)
            fresh, kept = os.path.join(t, "dbtest"), wt.locate("dbtest")
            for rel in ["WALKTHROUGH.md"] + ["screenshots/%s.png" % n for n in ("before", "after", "done")]:
                self.assertTrue(filecmp.cmp(os.path.join(fresh, rel), os.path.join(kept, rel), shallow=False), rel)

    def test_directory_checks_out(self):
        self.assertEqual(wt.check_dir(wt.locate("dbtest")), [])


def wt_emulator():
    return "the deterministic fake agent (tools/devbench/testkit.py) running dbtest"


if __name__ == "__main__":
    unittest.main()
