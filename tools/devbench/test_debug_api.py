#!/usr/bin/env python3
"""/api/debug/* through a real DevBench over the scripted 68000 (stdlib only)."""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devbench  # noqa: E402
import mcp_server  # noqa: E402
import testkit  # noqa: E402


class DebugApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.agent, _, self.lab, self.info, _ = testkit.dbtest_rig()
        self.addCleanup(self.agent.stop_server)
        ini = os.path.join(self.tmp.name, "games.ini")
        with open(ini, "w") as f:
            f.write("[launcher]\nport = 1\n")
        self.start(self.agent.port, ini)
        self.srv.RequestHandlerClass.bench.debug.info_override = self.info
        self.srv.RequestHandlerClass.bench.debug.symbols_extra = dict(self.lab)

    def start(self, hport, ini):
        self.srv = devbench.serve(0, hport, ini)
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.srv.shutdown)
        self.addCleanup(lambda: devbench.Handler.bench.debug._s and devbench.Handler.bench.debug._s.close())
        self.base = "http://127.0.0.1:%d" % self.srv.server_address[1]

    def j(self, method, path, body=None):
        req = urllib.request.Request(self.base + path, method=method, data=json.dumps(body).encode() if body is not None else None)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_pages_and_health(self):
        for page in ("/debug", "/disasm", "/debug.js", "/debug.css"):
            with urllib.request.urlopen(self.base + page) as r:
                self.assertEqual(r.status, 200)
        h = self.j("GET", "/api/health")[1]
        for k in ("ok", "hatari", "hatari_port", "playing", "games_ini", "repo", "toolchain"):
            self.assertIn(k, h)
        self.assertIn("debugger", h["features"])

    def test_state_step_shapes(self):
        code, v = self.j("GET", "/api/debug/state")
        self.assertEqual(code, 200)
        for k in ("state", "pc", "regs", "flags", "changed", "where", "disasm", "callstack", "watches", "breakpoints",
                  "watchpoints", "snapshots", "debuginfo"):
            self.assertIn(k, v)
        self.assertEqual(v["regs"]["pc"], self.lab["start"])
        code, v = self.j("POST", "/api/debug/step", {"kind": "into"})
        self.assertEqual((code, v["where"]["function"]), (200, "main"))
        self.assertEqual(self.j("POST", "/api/debug/step", {"kind": "sideways"})[0], 400)
        self.assertEqual(self.j("POST", "/api/debug/step", {"kind": "over"})[0], 200)

    def test_breakpoints_watch_exprs_roundtrip(self):
        code, b = self.j("POST", "/api/debug/breakpoints", {"file": "dbtest.c", "line": 23})
        self.assertEqual((code, b["breakpoint"]["label"]), (200, "dbtest.c:23"))
        self.assertEqual(self.j("POST", "/api/debug/breakpoints", {"file": "dbtest.c", "line": 1})[0], 404)
        self.assertEqual(self.j("POST", "/api/debug/breakpoints", {})[0], 400)
        code, v = self.j("POST", "/api/debug/resume", {"wait": True})
        self.assertEqual(v["where"]["line"], 23)
        self.assertEqual(self.j("DELETE", "/api/debug/breakpoints?id=%d" % b["breakpoint"]["id"])[0], 200)
        self.assertEqual(self.j("DELETE", "/api/debug/breakpoints?id=99")[0], 404)
        code, w = self.j("POST", "/api/debug/watchpoints", {"addr": "counter", "size": 2, "mode": "w"})
        self.assertEqual(code, 200)
        self.assertEqual(self.j("POST", "/api/debug/watchpoints", {"addr": "counter", "size": 5})[0], 400)
        self.assertEqual(self.j("POST", "/api/debug/exprs", {"expr": "word(counter)"})[0], 200)
        self.assertEqual(self.j("POST", "/api/debug/exprs", {"expr": "1 +"})[0], 400)
        self.assertEqual(self.j("GET", "/api/debug/exprs")[1]["watches"][0]["value"], 0)
        code, v = self.j("POST", "/api/debug/run", {"to": {"file": "dbtest.c", "line": 26}})
        self.assertEqual(v["stop"]["kind"], "watch")              # the counter changed on the way
        self.assertEqual(v["watches"][0]["value"], 1)
        self.assertEqual(self.j("POST", "/api/debug/run", {})[0], 400)

    def test_memory_regs_hw_symbols(self):
        code, m = self.j("GET", "/api/debug/memory?addr=main&len=32")
        self.assertEqual((code, m["rows"][0]["symbol"]), (200, "main"))
        self.assertEqual(self.j("GET", "/api/debug/memory?addr=0xff8240&len=16")[0], 400)
        self.assertEqual(self.j("GET", "/api/debug/memory?addr=zzz")[0], 400)
        self.assertEqual(self.j("POST", "/api/debug/memory", {"addr": "0x1000", "hex": "zz"})[0], 400)
        self.assertEqual(self.j("POST", "/api/debug/memory", {"addr": "0x1000", "hex": "0102"})[0], 200)
        self.assertEqual(self.agent.cpu.mem[0x1000:0x1002], bytes([1, 2]))
        self.assertEqual(self.j("POST", "/api/debug/regs", {"d2": "0x55"})[1]["regs"]["d2"], 0x55)
        self.assertEqual(self.j("POST", "/api/debug/regs", {"zz": 1})[0], 400)
        code, hw = self.j("GET", "/api/debug/hw?panel=shifter")
        self.assertEqual(code, 200)
        self.assertIn("palette", hw["registers"])
        self.assertEqual(self.j("GET", "/api/debug/hw?panel=nope")[0], 400)
        self.assertIn("mfp", self.j("GET", "/api/debug/panels")[1]["panels"])
        self.assertEqual([s["name"] for s in self.j("GET", "/api/debug/symbols?find=sum")[1]["symbols"]], ["sum"])

    def test_source_is_confined(self):
        code, s = self.j("GET", "/api/debug/source?file=dbtest.c")
        self.assertEqual(code, 200)
        self.assertIn("int main(void)", "\n".join(s["lines"]))
        for bad in ("../devbench.py", "/etc/passwd", "..%2f..%2fetc%2fpasswd.c", "load.py", "Makefile"):
            self.assertIn(self.j("GET", "/api/debug/source?file=" + bad)[0], (400, 404), bad)
        self.assertEqual(self.j("GET", "/api/debug/files")[1]["files"], ["dbtest.c"])

    def test_not_stopped_is_409_and_hatari_down_is_502(self):
        self.agent.state = "running"
        self.assertEqual(self.j("POST", "/api/debug/step", {"kind": "into"})[0], 409)
        self.agent.stop_server()
        code, d = self.j("GET", "/api/debug/state")
        self.assertEqual(code, 502)
        self.assertFalse(d["ok"])

    def test_reverse(self):
        self.assertEqual(self.j("POST", "/api/debug/reverse")[0], 409)
        self.j("POST", "/api/debug/step", {"kind": "into"})
        code, v = self.j("POST", "/api/debug/reverse")
        self.assertEqual((code, v["exact"], v["pc"]), (200, True, self.lab["start"]))

    def test_mcp_debug_tools_hit_these_routes(self):
        srv = mcp_server.Server(mcp_server.Client(self.base))

        def call(name, args=None):
            r = srv.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args or {}}})
            self.assertFalse(r["result"]["isError"], r)
            return json.loads(r["result"]["content"][0]["text"])
        self.assertEqual(call("dbg_state")["state"], "stopped")
        self.assertEqual(call("dbg_step", {"kind": "into"})["where"]["function"], "main")
        self.assertEqual(call("dbg_breakpoint", {"file": "dbtest.c", "line": 23})["ok"], True)
        self.assertEqual(call("dbg_resume", {"wait": True})["where"]["line"], 23)
        self.assertEqual(call("dbg_memory", {"addr": "counter", "len": 4})["rows"][0]["symbol"], "counter")
        self.assertEqual(call("dbg_hw", {"panel": "shifter"})["ok"], True)
        self.assertEqual(call("dbg_reverse")["reversed"], True)


if __name__ == "__main__":
    unittest.main()
