#!/usr/bin/env python3
"""The arcade's "Watch walkthrough" button and caption bar in Chromium (Playwright; skips without it)."""
import os
import shutil
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
try:
    from playwright.sync_api import sync_playwright
except ImportError:                                     # pragma: no cover
    sync_playwright = None
import devbench  # noqa: E402
import testkit  # noqa: E402

CHROMIUM = os.environ.get("DEVBENCH_CHROMIUM") or next(
    (p for p in (shutil.which(n) for n in ("chromium", "chromium-browser", "google-chrome")) if p), None)
SHOTS = os.environ.get("DEVBENCH_UI_SHOTS")


@unittest.skipIf(sync_playwright is None, "playwright for Python is not installed")
@unittest.skipIf(CHROMIUM is None, "no Chromium found (set DEVBENCH_CHROMIUM)")
class WatchWalkthrough(unittest.TestCase):
    def test_button_plays_and_shows_captions(self):
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, "lander", "build"))
            os.makedirs(os.path.join(t, "lander", "walkthrough"))
            open(os.path.join(t, "lander", "build", "LANDER.PRG"), "wb").close()
            with open(os.path.join(t, "lander", "walkthrough", "walkthrough.inputs"), "w") as f:
                f.write("caption Land gently on the pad\n" + "run 1\n" * 60 + "caption Done\n")
            ini = os.path.join(t, "games.ini")
            with open(ini, "w") as f:
                f.write("[launcher]\nport = 1\n\n[lander]\ntitle = Lander\ndir = lander\nprogram = lander.prg\nmachine = ste\n")
            agent, _, _, _, _ = testkit.dbtest_rig()
            srv = devbench.serve(0, agent.port, ini)
            threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
            devbench.Handler.bench.run = lambda gid, build=True: {"ok": True, "output": ""}
            pw = sync_playwright().start()
            try:
                b = pw.chromium.launch(executable_path=CHROMIUM, args=["--no-sandbox"])
                page = b.new_page(viewport={"width": 1200, "height": 800})
                page.goto("http://127.0.0.1:%d/arcade" % srv.server_address[1])
                page.click("button[data-watch=lander]")
                page.wait_for_function("document.getElementById('captext').textContent.includes('Land gently')", timeout=10000)
                self.assertFalse(page.locator("#capbar").is_hidden())
                if SHOTS:
                    os.makedirs(SHOTS, exist_ok=True)
                    page.screenshot(path=os.path.join(SHOTS, "walkthrough.png"))
                page.click("#capstop")
                page.wait_for_function("document.getElementById('capbar').hidden", timeout=10000)
                b.close()
            finally:
                pw.stop()
                srv.shutdown()
                agent.stop_server()


if __name__ == "__main__":
    unittest.main()
