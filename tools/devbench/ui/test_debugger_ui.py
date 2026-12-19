#!/usr/bin/env python3
"""Drives the /debug page in a real browser against the dbtest program.

Needs Playwright for Python and a Chromium (``DEVBENCH_CHROMIUM`` or one on PATH);
skips cleanly without them, so CI (stdlib only) never runs it.  The DevBench runs
in-process over the scripted 68000 of testkit.py (no emulator needed).
Screenshots go to $DEVBENCH_UI_SHOTS if set.

    python3 tools/devbench/ui/test_debugger_ui.py
"""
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
class DebuggerUi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.agent, _, cls.lab, cls.info, _ = testkit.dbtest_rig()
        ini = os.path.join(cls.tmp.name, "games.ini")
        with open(ini, "w") as f:
            f.write("[launcher]\nport = 1\n")
        cls.srv = devbench.serve(0, cls.agent.port, ini)
        threading.Thread(target=cls.srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        bench = devbench.Handler.bench
        bench.debug.info_override = cls.info
        bench.debug.symbols_extra = dict(cls.lab)
        cls.url = "http://127.0.0.1:%d/debug" % cls.srv.server_address[1]
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(executable_path=CHROMIUM, args=["--no-sandbox"])

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.srv.shutdown()
        cls.agent.stop_server()
        s = devbench.Handler.bench.debug._s
        if s:
            s.close()
        cls.tmp.cleanup()

    def setUp(self):
        self.page = self.browser.new_page(viewport={"width": 1500, "height": 950})
        self.addCleanup(self.page.close)
        self.errors = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        # every test starts from the program's first instruction, with no breakpoints
        c = self.agent.cpu
        c.pc, c.a[7], c.a[6] = self.lab["start"], 0x20000, 0
        c.mem[self.lab["counter"]:self.lab["counter"] + 2] = b"\0\0"
        self.agent.bps.clear()
        self.agent.state = "stopped"
        s = devbench.Handler.bench.debug.session()
        s.bps, s.watches, s.exprs = [], [], []
        s.invalidate()
        s.prev_regs = {}
        self.page.goto(self.url)

    def shot(self, name):
        if SHOTS:
            os.makedirs(SHOTS, exist_ok=True)
            self.page.screenshot(path=os.path.join(SHOTS, name + ".png"))

    def stopped(self):
        self.page.wait_for_function("document.getElementById('state').classList.contains('stopped')")

    def line(self):
        return int(self.page.locator("#source .line.current").first.get_attribute("data-line"))

    def test_attach_shows_state_registers_and_disassembly(self):
        self.page.click("#btn-attach")
        self.stopped()
        self.assertEqual(self.page.locator("#regs .reg").count(), 19)
        self.assertIn("bsr.w", self.page.locator("#disasm .line.current").inner_text())
        self.assertIn("No source", self.page.locator("#source").inner_text())     # still in the startup code
        self.shot("attach")

    def test_breakpoint_step_into_over_out_and_call_stack(self):
        self.page.click("#btn-attach")
        self.stopped()
        self.page.fill("#bp-spec", "dbtest.c:13")
        self.page.fill("#bp-cond", "long(a7 + 8) == 1")        # the innermost sum(1)
        self.page.click("#btn-addbp")
        self.page.wait_for_selector("#bps .item")
        self.page.click("#btn-resume")
        self.page.wait_for_function("document.getElementById('state').textContent.includes('stopped')", timeout=15000)
        self.assertEqual(self.line(), 13)
        self.assertIn("if (n <= 1)", self.page.locator("#source .line.current").inner_text())
        self.assertEqual(self.page.locator("#callstack li").first.inner_text().split()[0], "sum")
        self.assertGreaterEqual(self.page.locator("#callstack li").count(), 4)
        self.shot("breakpoint")
        self.page.click("#btn-out")                              # back in sum(2), after the recursive call
        self.page.wait_for_function("document.querySelector('#source .line.current') && "
                                    "document.querySelector('#source .line.current').dataset.line === '15'")
        self.page.click("#btn-over")
        self.page.wait_for_function("document.getElementById('where').textContent.includes('sum')")
        self.page.click("#btn-into")                             # not at a call: just one instruction
        self.stopped()
        # register diff: pc always changes
        self.assertGreaterEqual(self.page.locator("#regs .reg.changed").count(), 1)

    def test_line_step_run_to_cursor_and_reverse(self):
        self.page.click("#btn-attach")
        self.stopped()
        self.page.click("#btn-into")                             # bsr main
        self.page.wait_for_function("document.getElementById('where').textContent.includes('main')")
        self.assertEqual(self.line(), 19)
        self.page.click("#btn-line")
        self.page.wait_for_function("document.querySelector('#source .line.current').dataset.line === '21'")
        self.page.click("#source .line[data-line='23']")
        self.page.click("#btn-runto")
        self.page.wait_for_function("document.querySelector('#source .line.current').dataset.line === '23'")
        self.page.click("#btn-reverse")
        self.page.wait_for_function("document.querySelector('#source .line.current').dataset.line === '21'")
        self.shot("reverse")

    def test_watch_expression_watchpoint_memory_and_hardware(self):
        self.page.click("#btn-attach")
        self.stopped()
        self.page.fill("#expr", "word(counter)")
        self.page.click("#btn-addexpr")
        self.page.wait_for_selector("#watches .item")
        self.assertIn("0 (0x0)", self.page.locator("#watches .item").first.inner_text())
        self.page.fill("#wp-addr", "counter")
        self.page.click("#btn-addwp")
        self.page.wait_for_selector("#wps .item")
        self.page.click("#btn-resume")
        self.page.wait_for_function("document.getElementById('state').textContent.includes('watch')", timeout=15000)
        self.assertIn("1 (0x1)", self.page.locator("#watches .item").first.inner_text())
        self.assertIn("changed", self.page.locator("#watches .item span").nth(1).get_attribute("class") or "")
        self.page.fill("#mem-addr", "counter")
        self.page.fill("#mem-len", "16")
        self.page.click("#btn-mem")
        self.page.wait_for_selector("#mem .line")
        self.assertIn("counter", self.page.locator("#mem .line").first.inner_text())
        self.page.select_option("#hwpanel", "shifter")
        self.page.click("#btn-hw")
        self.page.wait_for_selector("#hwout pre")
        self.assertIn("palette", self.page.locator("#hwout").inner_text())
        self.shot("watch-memory-hardware")
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
