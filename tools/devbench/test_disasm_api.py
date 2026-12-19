#!/usr/bin/env python3
"""/api/disasm/* against a DevBench with a fake agent API (stdlib only)."""
import json
import os
import socket
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devbench  # noqa: E402
import disasm  # noqa: E402
import m68k_asm  # noqa: E402
import test_prg  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "testdata", "fixture.s")) as _f:
    IMG, LAB = m68k_asm.assemble(_f.read())
BASE = 0x10000
PROFILE = "# disassembly with profile data\n" + "".join(
    "$%08x :  nop\n" % a for a in (LAB["fn0"], LAB["fn0"] + 6)) + "\n"


class Agent(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, obj, code=200, ctype="application/json"):
        out = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def handle_any(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n).decode() if n else ""
        u = urllib.parse.urlsplit(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        if u.path == "/mem":
            a, ln = int(q["addr"], 0), int(q["len"])
            mem = bytearray(0x200000)
            mem[BASE:BASE + len(IMG)] = IMG
            return self.reply(bytes(mem[a:a + ln]), ctype="application/octet-stream")
        if u.path == "/debug/cmd":
            cmd = urllib.parse.parse_qs(body).get("cmd", [""])[0]
            out = {"e TEXT": "$%x (hex)" % BASE, "profile addresses": PROFILE}.get(cmd, "")
            return self.reply({"ok": True, "output": out})
        self.reply({"ok": True})

    do_GET = do_POST = do_DELETE = handle_any


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        os.environ["DEVBENCH_STATE"] = self.tmp.name
        self.addCleanup(os.environ.pop, "DEVBENCH_STATE", None)
        ini = os.path.join(self.tmp.name, "games.ini")
        with open(ini, "w") as f:
            f.write("[launcher]\nport = 1\n")

    def start(self, hatari=True):
        hport = free_port()
        if hatari:
            fake = ThreadingHTTPServer(("127.0.0.1", hport), Agent)
            threading.Thread(target=fake.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
            self.addCleanup(fake.shutdown)
        bench = devbench.serve(0, hport, os.path.join(self.tmp.name, "games.ini"))
        threading.Thread(target=bench.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(bench.shutdown)
        self.base = "http://127.0.0.1:%d" % bench.server_address[1]

    def call(self, method, path, body=None):
        data = body if isinstance(body, bytes) else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(self.base + path, method=method, data=data)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, r.headers.get("Content-Type"), r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get("Content-Type"), e.read()

    def j(self, method, path, body=None):
        code, _, out = self.call(method, path, body)
        return code, json.loads(out)


class DisasmApi(Base):
    def upload(self):
        syms = [test_prg.sym("start", 0xA200, 0), test_prg.sym("init", 0xA200, LAB["init"] - BASE),
                test_prg.sym("table_call", 0xA200, LAB["table_call"] - BASE)]
        prg = test_prg.build(IMG, b"", 0, syms)
        self.assertEqual(self.call("POST", "/api/disasm/upload?name=fixture", prg)[0], 200)

    def test_page_and_health_keys(self):
        self.start()
        code, ctype, body = self.call("GET", "/disasm")
        self.assertEqual((code, ctype.split(";")[0]), (200, "text/html"))
        h = json.loads(self.call("GET", "/api/health")[2])
        for k in ("ok", "hatari", "hatari_port", "playing", "games_ini", "repo", "toolchain"):
            self.assertIn(k, h)
        self.assertIn("disasm", h["features"])

    def test_range_from_uploaded_prg(self):
        self.start(hatari=False)
        self.upload()
        code, d = self.j("GET", "/api/disasm/range?count=10")
        self.assertEqual(code, 200)
        self.assertEqual((d["base"], d["size"], d["source"]), (0x10000, len(IMG), "fixture"))
        self.assertEqual(d["rows"][0]["label"], "start")
        self.assertEqual(d["rows"][0]["kind"], "code")
        self.assertEqual(len(d["rows"]), 10)

    def test_xrefs_and_annotate_and_export(self):
        self.start(hatari=False)
        self.upload()
        a = "0x%x" % LAB["init"]
        code, x = self.j("GET", "/api/disasm/xrefs?addr=" + a)
        self.assertEqual(code, 200)
        self.assertEqual([r["kind"] for r in x["xrefs"]], ["jsr"])
        self.assertEqual(self.j("POST", "/api/disasm/annotate", {"addr": a, "label": "setup", "comment": "clears count"})[0], 200)
        d = self.j("GET", "/api/disasm/range?addr=" + a + "&count=1")[1]
        self.assertEqual((d["rows"][0]["label"], d["rows"][0]["comment"]), ("setup", "clears count"))
        self.assertEqual(self.j("POST", "/api/disasm/annotate", {"region": {
            "start": "0x%x" % LAB["msg"], "end": "0x%x" % LAB["table"], "kind": "string"}})[0], 200)
        code, ctype, text = self.call("GET", "/api/disasm/export")
        self.assertEqual((code, ctype.split(";")[0]), (200, "text/plain"))
        out, _ = m68k_asm.assemble(text.decode())
        self.assertEqual(out, IMG)
        self.assertIn("setup:", text.decode())

    def test_errors(self):
        self.start(hatari=False)
        self.assertEqual(self.j("GET", "/api/disasm/range")[0], 502)       # no program, no Hatari
        self.assertEqual(self.j("GET", "/api/disasm/range?src=prg")[0], 404)
        self.upload()
        self.assertEqual(self.j("GET", "/api/disasm/xrefs")[0], 400)
        self.assertEqual(self.j("GET", "/api/disasm/xrefs?addr=0x5")[0], 404)
        self.assertEqual(self.j("GET", "/api/disasm/xrefs?addr=zz")[0], 400)
        self.assertEqual(self.j("POST", "/api/disasm/annotate", {"addr": "0x10000", "label": "d0"})[0], 400)
        self.assertEqual(self.j("POST", "/api/disasm/annotate", {})[0], 400)
        self.assertEqual(self.j("POST", "/api/disasm/upload", b"not a prg")[0], 400)
        self.assertEqual(self.j("GET", "/api/disasm/nothing")[0], 404)
        self.assertEqual(self.j("GET", "/api/disasm/range?src=bogus")[0], 400)

    def test_memory_source_needs_hatari(self):
        self.start(hatari=False)
        code, d = self.j("GET", "/api/disasm/range?src=mem&base=0x10000&len=0x100")
        self.assertEqual(code, 502)
        self.assertFalse(d["ok"])

    def test_memory_source_and_io_guard(self):
        self.start()
        code, d = self.j("GET", "/api/disasm/range?src=mem&base=0x10000&len=0x400&count=3")
        self.assertEqual(code, 200)
        self.assertEqual(d["base"], 0x10000)
        self.assertEqual(self.j("GET", "/api/disasm/range?src=mem&base=0xfe0000&len=0x40000")[0], 400)
        self.assertEqual(self.j("GET", "/api/disasm/range?src=mem&base=0x10001&len=0x40")[0], 400)

    def test_coverage_capture_changes_classification(self):
        self.start()
        q = "?src=mem&base=0x10000&len=%d" % len(IMG)
        before = self.j("GET", "/api/disasm/coverage" + q)[1]
        self.assertEqual(before["trace_addresses"], 0)
        code, c = self.j("POST", "/api/disasm/coverage" + q, {"action": "capture"})
        self.assertEqual((code, c["added"]), (200, 2))
        after = self.j("GET", "/api/disasm/coverage" + q)[1]
        self.assertEqual(after["by_source"]["trace"], before["by_source"]["trace"] + 8)
        self.assertEqual(self.j("POST", "/api/disasm/coverage" + q, {"action": "bogus"})[0], 400)
        self.assertEqual(self.j("POST", "/api/disasm/coverage" + q, {"action": "clear"})[1]["trace_addresses"], 0)

    def test_mcp_tools_hit_these_routes(self):
        import mcp_server
        self.start(hatari=False)
        self.upload()
        srv = mcp_server.Server(mcp_server.Client(self.base))

        def call(name, args):
            r = srv.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}})
            self.assertFalse(r["result"]["isError"], r)
            return r["result"]["content"][0]["text"]
        self.assertEqual(json.loads(call("disasm_range", {"count": 3}))["rows"][0]["label"], "start")
        self.assertEqual(json.loads(call("disasm_xrefs", {"addr": "0x%x" % LAB["init"]}))["xrefs"][0]["kind"], "jsr")
        self.assertEqual(json.loads(call("disasm_annotate", {"addr": "0x10000", "label": "entry"}))["ok"], True)
        out, _ = m68k_asm.assemble(call("disasm_export", {}))
        self.assertEqual(out, IMG)
        self.assertEqual(json.loads(call("disasm_coverage", {"action": "status"}))["ok"], True)

    def test_newer_annotation_file_is_read_only(self):
        self.start(hatari=False)
        self.upload()
        path = os.path.join(self.tmp.name, "fixture.disasm.json")
        with open(path, "w") as f:
            json.dump({"version": 2, "labels": {}}, f)
        code, d = self.j("GET", "/api/disasm/range?count=1")
        self.assertTrue(d["read_only"])
        self.assertEqual(self.j("POST", "/api/disasm/annotate", {"addr": "0x10000", "label": "x"})[0], 409)


if __name__ == "__main__":
    unittest.main()
