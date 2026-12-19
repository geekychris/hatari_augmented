#!/usr/bin/env python3
"""MCP server tests: protocol, pinned tool list and schemas, tool -> REST route mapping."""
import io
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mcp_server  # noqa: E402

# Pinned: adding or renaming a tool is a deliberate change that updates this list.
EXPECTED = ["devbench_health", "disasm_range", "disasm_xrefs", "disasm_annotate", "disasm_export", "disasm_coverage",
            "dbg_state", "dbg_pause", "dbg_resume", "dbg_step", "dbg_run_to", "dbg_run_frames", "dbg_reverse",
            "dbg_breakpoint", "dbg_breakpoints", "dbg_watchpoint", "dbg_watch", "dbg_memory", "dbg_regs", "dbg_source",
            "dbg_hw", "walkthrough_list", "walkthrough_play", "walkthrough_status", "walkthrough_stop"]
REQUIRED = {"disasm_xrefs": ["addr"], "dbg_step": ["kind"], "dbg_run_frames": ["frames"], "dbg_watchpoint": ["addr"],
            "dbg_memory": ["addr"], "dbg_source": ["file"], "dbg_hw": ["panel"], "walkthrough_play": ["game"]}


class Rec(mcp_server.Client):
    def __init__(self):
        super().__init__("http://x")
        self.calls = []

    def request(self, method, path, params=None, body=None, raw=False):
        self.calls.append((method, path, params, body, raw))
        return "text" if raw else {"ok": True}


class McpTest(unittest.TestCase):
    def setUp(self):
        self.rec = Rec()
        self.srv = mcp_server.Server(self.rec)

    def rpc(self, method, params=None, mid=1):
        return self.srv.handle({"jsonrpc": "2.0", "id": mid, "method": method, "params": params or {}})

    def test_initialize_and_list(self):
        r = self.rpc("initialize")["result"]
        self.assertEqual(r["serverInfo"]["name"], "st-devbench")
        self.assertIn("tools", r["capabilities"])
        tools = self.rpc("tools/list")["result"]["tools"]
        self.assertEqual([t["name"] for t in tools], EXPECTED)
        for t in tools:
            self.assertEqual(t["inputSchema"]["type"], "object")
            self.assertEqual(t["inputSchema"]["required"], REQUIRED.get(t["name"], []))
            self.assertFalse(t["inputSchema"]["additionalProperties"])
            self.assertTrue(t["description"])

    def test_calls_map_to_routes(self):
        cases = [("devbench_health", {}, ("GET", "/api/health")),
                 ("disasm_range", {"addr": "$1000", "count": 5}, ("GET", "/api/disasm/range")),
                 ("disasm_xrefs", {"addr": "0x1000", "src": "mem", "base": "0x1000", "len": "0x100"}, ("GET", "/api/disasm/xrefs")),
                 ("disasm_annotate", {"addr": "0x1000", "label": "x"}, ("POST", "/api/disasm/annotate")),
                 ("disasm_export", {}, ("GET", "/api/disasm/export")),
                 ("disasm_coverage", {"action": "capture"}, ("POST", "/api/disasm/coverage"))]
        for name, args, route in cases:
            self.rec.calls.clear()
            r = self.rpc("tools/call", {"name": name, "arguments": args})["result"]
            self.assertFalse(r["isError"], name)
            self.assertEqual(self.rec.calls[0][:2], route)
        self.assertEqual(self.rec.calls[0][3], {"action": "capture"})

    def test_debug_calls_map_to_routes(self):
        cases = [("dbg_state", {}, ("GET", "/api/debug/state")),
                 ("dbg_step", {"kind": "into"}, ("POST", "/api/debug/step")),
                 ("dbg_run_to", {"file": "a.c", "line": 3}, ("POST", "/api/debug/run")),
                 ("dbg_breakpoint", {"addr": "main", "cond": "d0 == 1"}, ("POST", "/api/debug/breakpoints")),
                 ("dbg_breakpoints", {"delete_id": 3}, ("DELETE", "/api/debug/breakpoints")),
                 ("dbg_watch", {"expr": "d0"}, ("POST", "/api/debug/exprs")),
                 ("dbg_memory", {"addr": "main", "len": 16}, ("GET", "/api/debug/memory")),
                 ("dbg_memory", {"addr": "0x1000", "hex": "00"}, ("POST", "/api/debug/memory")),
                 ("dbg_hw", {"panel": "mfp"}, ("GET", "/api/debug/hw"))]
        for name, args, route in cases:
            self.rec.calls.clear()
            self.assertFalse(self.rpc("tools/call", {"name": name, "arguments": args})["result"]["isError"], name)
            self.assertEqual(self.rec.calls[0][:2], route, name)
        self.rec.calls.clear()
        self.rpc("tools/call", {"name": "dbg_watchpoint", "arguments": {"addr": "counter", "mode": "r", "run_scan": True, "bound": 9}})
        self.assertEqual([c[1] for c in self.rec.calls], ["/api/debug/watchpoints", "/api/debug/watchpoints/run"])
        self.assertEqual(self.rec.calls[1][3], {"bound": 9})

    def test_errors(self):
        self.assertEqual(self.rpc("tools/call", {"name": "nope"})["error"]["code"], -32602)
        self.assertEqual(self.rpc("tools/call", {"name": "disasm_xrefs", "arguments": {}})["error"]["code"], -32602)
        self.assertEqual(self.rpc("tools/call", {"name": "disasm_range", "arguments": {"bogus": 1}})["error"]["code"], -32602)
        self.assertEqual(self.rpc("tools/call", {"name": "disasm_range", "arguments": {"count": "3"}})["error"]["code"], -32602)
        self.assertEqual(self.rpc("tools/call", {"name": "disasm_coverage", "arguments": {"action": "x"}})["error"]["code"], -32602)
        self.assertEqual(self.rpc("bogus")["error"]["code"], -32601)
        self.assertEqual(self.srv.handle({"id": 3})["error"]["code"], -32600)
        self.assertIsNone(self.srv.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))

    def test_rest_failure_is_a_tool_error_not_a_crash(self):
        def boom(*a, **k):
            raise mcp_server.ToolError("DevBench not reachable")
        self.rec.request = boom
        r = self.rpc("tools/call", {"name": "devbench_health"})["result"]
        self.assertTrue(r["isError"])

    def test_stdio_loop(self):
        lines = [json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}), "", "not json",
                 json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"})]
        out = io.StringIO()
        self.srv.serve(io.StringIO("\n".join(lines) + "\n"), out)
        got = [json.loads(x) for x in out.getvalue().splitlines()]
        self.assertEqual(got[0]["result"], {})
        self.assertEqual(got[1]["error"]["code"], -32700)
        self.assertEqual(len(got), 2)


if __name__ == "__main__":
    unittest.main()
