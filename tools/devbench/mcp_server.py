#!/usr/bin/env python3
"""MCP server for the ST DevBench: a stdio JSON-RPC 2.0 server (newline-delimited
messages) that is a thin client of the DevBench REST API, so all logic lives once,
in devbench.py and its modules.

    DEVBENCH_URL=http://127.0.0.1:3520 python3 tools/devbench/mcp_server.py

Register it with an MCP client, e.g. in .mcp.json:
    {"mcpServers": {"st-devbench": {"command": "python3", "args": ["tools/devbench/mcp_server.py"]}}}

Stdlib only.  The tool list and schemas are pinned by test_mcp.py.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

PROTOCOL = "2024-11-05"
VERSION = "1.0"


class ToolError(Exception):
    pass


class Client:
    def __init__(self, base=None):
        self.base = (base or os.environ.get("DEVBENCH_URL") or "http://127.0.0.1:3520").rstrip("/")

    def request(self, method, path, params=None, body=None, raw=False):
        if params:
            path += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
        req = urllib.request.Request(self.base + path, data=data, method=method)
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                out = r.read()
                return out.decode("utf-8", "replace") if raw else json.loads(out)
        except urllib.error.HTTPError as e:
            out = e.read()
            try:
                msg = json.loads(out).get("error", out.decode("utf-8", "replace"))
            except ValueError:
                msg = out.decode("utf-8", "replace")
            raise ToolError("%s %s: %s (HTTP %d)" % (method, path, msg, e.code))
        except OSError as e:
            raise ToolError("DevBench not reachable at %s (%s): start tools/devbench/run.sh" % (self.base, getattr(e, "reason", e)))


def obj(props, required=()):
    return {"type": "object", "properties": props, "required": list(required), "additionalProperties": False}


ADDR = {"type": "string", "description": "address: $hex, 0xhex or decimal"}
SRC = {"src": {"type": "string", "enum": ["prg", "mem"], "description": "image: the running/uploaded PRG (default) or live memory"},
       "base": {"type": "string", "description": "src=mem: window start (even)"},
       "len": {"type": "string", "description": "src=mem: window length in bytes"}}

TOOLS = []


def tool(name, description, schema):
    def deco(fn):
        TOOLS.append({"name": name, "description": description, "inputSchema": schema, "fn": fn})
        return fn
    return deco


def pick(args, *keys):
    return {k: args[k] for k in keys if k in args}


@tool("devbench_health", "DevBench and Hatari status: is Hatari up, which game is playing, which features exist.", obj({}))
def _health(c, a):
    return c.request("GET", "/api/health")


@tool("disasm_range", "Disassemble `count` listing rows from `addr` (whole image when omitted): address, bytes, "
      "kind (code/data), label, text, comment, xref count.",
      obj(dict(addr=ADDR, count={"type": "integer", "minimum": 1, "maximum": 2000}, **SRC)))
def _range(c, a):
    return c.request("GET", "/api/disasm/range", pick(a, "addr", "count", "src", "base", "len"))


@tool("disasm_xrefs", "Cross-references to the instruction or data item at addr: from, kind (jsr jmp branch read write "
      "rmw ref), offset into the item.", obj(dict(addr=ADDR, **SRC), ["addr"]))
def _xrefs(c, a):
    return c.request("GET", "/api/disasm/xrefs", pick(a, "addr", "src", "base", "len"))


@tool("disasm_annotate", "Save a label and/or comment at addr, or mark a region as code/data/byte/word/long/string/auto.",
      obj(dict(addr=ADDR, label={"type": "string"}, comment={"type": "string"},
               region={"type": "object", "properties": {"start": ADDR, "end": ADDR, "kind": {
                   "type": "string", "enum": ["code", "data", "byte", "word", "long", "string", "auto"]}},
                   "required": ["start", "end", "kind"], "additionalProperties": False}, **SRC)))
def _annotate(c, a):
    return c.request("POST", "/api/disasm/annotate", pick(a, "src", "base", "len"), pick(a, "addr", "label", "comment", "region"))


@tool("disasm_export", "Export the whole image as assembler source that assembles back to byte-identical bytes.",
      obj(dict(**SRC)))
def _export(c, a):
    return c.request("GET", "/api/disasm/export", pick(a, "src", "base", "len"), raw=True)


@tool("disasm_coverage", "Execution coverage for code/data classification: action start (profile on), capture "
      "(add executed addresses), clear or status.",
      obj(dict(action={"type": "string", "enum": ["start", "capture", "clear", "status"]}, **SRC)))
def _coverage(c, a):
    return c.request("POST", "/api/disasm/coverage", pick(a, "src", "base", "len"), {"action": a.get("action", "status")})


def _call(c, method, path, params=None, body=None):
    return c.request(method, "/api/debug/" + path, params, body)


@tool("dbg_state", "Debugger view: state, registers (with the ones changed since the last stop), flags, source "
      "line, disassembly at PC, call stack, watch expressions, breakpoints, watchpoints.", obj({}))
def _dstate(c, a):
    return _call(c, "GET", "state")


@tool("dbg_pause", "Stop the CPU at the next instruction and return the debugger view.", obj({}))
def _dpause(c, a):
    return _call(c, "POST", "pause", body={})


@tool("dbg_resume", "Run. With wait=true block until the next stop (breakpoint, watchpoint, ...).",
      obj({"wait": {"type": "boolean"}, "timeout_ms": {"type": "integer", "minimum": 100}}))
def _dresume(c, a):
    return _call(c, "POST", "resume", body=a)


@tool("dbg_step", "Step: into, over, out, line (over) or line_into; returns the new view.",
      obj({"kind": {"type": "string", "enum": ["into", "over", "out", "line", "line_into"]}}, ["kind"]))
def _dstep(c, a):
    return _call(c, "POST", "step", body=a)


@tool("dbg_run_to", "Run to a source line {file, line} or an address {addr} and stop there.",
      obj({"file": {"type": "string"}, "line": {"type": "integer"}, "addr": ADDR}))
def _drunto(c, a):
    return _call(c, "POST", "run", body={"to": a})


@tool("dbg_run_frames", "Run exactly N emulated frames, then stop.", obj({"frames": {"type": "integer", "minimum": 1}}, ["frames"]))
def _dframes(c, a):
    return _call(c, "POST", "run", body=a)


@tool("dbg_reverse", "Go back to the previous stop (deterministic snapshots taken before each forward action).", obj({}))
def _drev(c, a):
    return _call(c, "POST", "reverse", body={})


@tool("dbg_breakpoint", "Add a breakpoint at {file, line} or {addr} (address or symbol), optional condition "
      "(C-like: d0 == 3 && word(counter) > 2) and once.",
      obj({"file": {"type": "string"}, "line": {"type": "integer"}, "addr": ADDR, "cond": {"type": "string"},
           "once": {"type": "boolean"}}))
def _dbp(c, a):
    return _call(c, "POST", "breakpoints", body=a)


@tool("dbg_breakpoints", "List breakpoints; with delete_id remove one.", obj({"delete_id": {"type": "integer"}}))
def _dbps(c, a):
    if "delete_id" in a:
        return _call(c, "DELETE", "breakpoints", {"id": a["delete_id"]}, {})
    return _call(c, "GET", "breakpoints")


@tool("dbg_watchpoint", "Add a watchpoint on an address/symbol: mode w (native, fast), r or rw (host single-stepping, "
      "slow; run_scan=true then steps until it is touched, bounded by `bound`).",
      obj({"addr": ADDR, "size": {"type": "integer", "enum": [1, 2, 4]}, "mode": {"type": "string", "enum": ["w", "r", "rw"]},
           "cond": {"type": "string"}, "run_scan": {"type": "boolean"}, "bound": {"type": "integer", "minimum": 1}}, ["addr"]))
def _dwp(c, a):
    a = dict(a)
    scan, bound = a.pop("run_scan", False), a.pop("bound", 5000)
    out = _call(c, "POST", "watchpoints", body=a)
    return _call(c, "POST", "watchpoints/run", body={"bound": bound}) if scan else out


@tool("dbg_watch", "Add a watch expression (d0, a7, pc, flags fz fc.., byte()/word()/long(), symbols, * deref, "
      "C operators) or remove one with delete_id.", obj({"expr": {"type": "string"}, "delete_id": {"type": "integer"}}))
def _dwatch(c, a):
    if "delete_id" in a:
        return _call(c, "DELETE", "exprs", {"id": a["delete_id"]}, {})
    if "expr" in a:
        return _call(c, "POST", "exprs", body={"expr": a["expr"]})
    return _call(c, "GET", "exprs")


@tool("dbg_memory", "Read memory (hex + ASCII + nearest symbol), or write with hex=. Writes clear the reverse history. "
      "The I/O area $ff0000+ needs io=true (reads there can have side effects).",
      obj({"addr": ADDR, "len": {"type": "integer", "minimum": 1, "maximum": 4096}, "hex": {"type": "string"},
           "io": {"type": "boolean"}}, ["addr"]))
def _dmem(c, a):
    if "hex" in a:
        return _call(c, "POST", "memory", body={"addr": a["addr"], "hex": a["hex"]})
    return _call(c, "GET", "memory", {"addr": a["addr"], "len": a.get("len", 256), "io": "1" if a.get("io") else None})


@tool("dbg_regs", "Set registers (d0-d7, a0-a7, pc, sr) to values; clears the reverse history.",
      obj({r: {"type": "string"} for r in ["d%d" % i for i in range(8)] + ["a%d" % i for i in range(8)] + ["pc", "sr"]}))
def _dregs(c, a):
    return _call(c, "POST", "regs", body=a)


@tool("dbg_source", "A source file of the program being debugged (confined to its project directory).",
      obj({"file": {"type": "string"}}, ["file"]))
def _dsrc(c, a):
    return _call(c, "GET", "source", {"file": a["file"]})


@tool("dbg_hw", "Hardware inspector panel: shifter, mfp, blitter, dmasound, videl, ym, crossbar, ikbd, acia, video.",
      obj({"panel": {"type": "string"}, "machine": {"type": "string", "enum": ["st", "ste", "falcon"]}}, ["panel"]))
def _dhw(c, a):
    return _call(c, "GET", "hw", pick(a, "panel", "machine"))


@tool("walkthrough_list", "The games that have a walkthrough, with their captions and whether screenshots were recorded.", obj({}))
def _wlist(c, a):
    return c.request("GET", "/api/walkthrough/list")


@tool("walkthrough_play", "Start the game and play its captioned walkthrough in the background (watch the arcade page).",
      obj({"game": {"type": "string"}, "build": {"type": "boolean"}}, ["game"]))
def _wplay(c, a):
    return c.request("POST", "/api/walkthrough/play", None, a)


@tool("walkthrough_status", "Progress of the walkthrough being played: current caption, step, finished, error.", obj({}))
def _wstatus(c, a):
    return c.request("GET", "/api/walkthrough/status")


@tool("walkthrough_stop", "Stop the walkthrough being played.", obj({}))
def _wstop(c, a):
    return c.request("POST", "/api/walkthrough/stop", None, {})


def validate(schema, args):
    if not isinstance(args, dict):
        raise ToolError("arguments must be an object")
    props = schema["properties"]
    for k in schema["required"]:
        if k not in args:
            raise ToolError("missing required argument %r" % k)
    for k, v in args.items():
        if k not in props:
            raise ToolError("unknown argument %r" % k)
        t = props[k].get("type")
        ok = {"string": isinstance(v, str), "integer": isinstance(v, int) and not isinstance(v, bool),
              "boolean": isinstance(v, bool), "object": isinstance(v, dict), "array": isinstance(v, list),
              "number": isinstance(v, (int, float)) and not isinstance(v, bool)}.get(t, True)
        if not ok:
            raise ToolError("argument %r must be %s" % (k, t))
        if "enum" in props[k] and v not in props[k]["enum"]:
            raise ToolError("argument %r must be one of %s" % (k, ", ".join(props[k]["enum"])))


class Server:
    def __init__(self, client=None):
        self.client = client or Client()
        self.tools = {t["name"]: t for t in TOOLS}

    def handle(self, msg):
        """One JSON-RPC message -> response dict, or None for notifications."""
        mid, method = msg.get("id"), msg.get("method")
        if not isinstance(method, str):
            return self.err(mid, -32600, "invalid request")
        if mid is None:
            return None                         # notification (initialized, cancelled...)
        params = msg.get("params") or {}
        if method == "initialize":
            return self.ok(mid, {"protocolVersion": PROTOCOL, "capabilities": {"tools": {}},
                                 "serverInfo": {"name": "st-devbench", "version": VERSION}})
        if method == "ping":
            return self.ok(mid, {})
        if method == "tools/list":
            return self.ok(mid, {"tools": [{k: t[k] for k in ("name", "description", "inputSchema")} for t in TOOLS]})
        if method == "tools/call":
            t = self.tools.get(params.get("name"))
            if not t:
                return self.err(mid, -32602, "unknown tool %r" % params.get("name"))
            try:
                validate(t["inputSchema"], params.get("arguments") or {})
            except ToolError as e:
                return self.err(mid, -32602, str(e))
            try:
                res = t["fn"](self.client, params.get("arguments") or {})
                text = res if isinstance(res, str) else json.dumps(res, indent=1)
                return self.ok(mid, {"content": [{"type": "text", "text": text}], "isError": False})
            except ToolError as e:
                return self.ok(mid, {"content": [{"type": "text", "text": str(e)}], "isError": True})
        return self.err(mid, -32601, "method not found: %s" % method)

    @staticmethod
    def ok(mid, result):
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    @staticmethod
    def err(mid, code, msg):
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": msg}}

    def serve(self, rd=sys.stdin, wr=sys.stdout):
        for line in rd:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
                if not isinstance(msg, dict):
                    raise ValueError
            except ValueError:
                resp = self.err(None, -32700, "parse error")
            else:
                resp = self.handle(msg)
            if resp is not None:
                wr.write(json.dumps(resp) + "\n")
                wr.flush()


if __name__ == "__main__":
    Server().serve()
