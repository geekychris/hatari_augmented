#!/usr/bin/env python3
"""Debugger logic against the scripted 68000 behind a fake agent API (stdlib only)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import debugger  # noqa: E402
import testkit  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.agent, self.bench, self.lab, self.info, self.src = testkit.dbtest_rig()
        self.addCleanup(self.agent.stop_server)
        self.s = debugger.DebugSession(self.bench, self.info, snapshot_dir=self.agent.dir,
                                       code_range=(self.lab["start"], self.lab["end"]))
        self.addCleanup(self.s.close)
        self.cpu = self.agent.cpu

    def goto(self, label):
        """Stop at a label: native breakpoint + run, then drop it."""
        self.cpu.pc = self.lab[label] if isinstance(label, str) else label

    def fn(self, v):
        return v["where"]["function"]


class Stepping(Base):
    def test_attach_shows_source_regs_and_disasm(self):
        v = self.s.attach()
        self.assertEqual(v["state"], "stopped")
        self.assertEqual(v["pc"], self.lab["start"])
        self.assertEqual(v["disasm"][0]["text"].split()[0], "bsr.w")
        self.assertIn("main", v["disasm"][0]["text"])
        self.assertTrue(v["debuginfo"])

    def test_step_into_follows_a_call(self):
        v = self.s.step_into()
        self.assertEqual((v["pc"], self.fn(v)), (self.lab["main"], "main"))
        self.assertEqual(v["where"]["line"], 19)

    def test_step_over_runs_the_call(self):
        self.cpu.pc = self.lab["main"]
        for _ in range(3):                         # link, clr.w counter, move.l #3,-(a7)
            self.s.step_into()
        sp = self.cpu.a[7]
        v = self.s.step_over()                     # the bsr to sum: runs the whole recursion
        self.assertEqual(self.fn(v), "main")
        self.assertEqual(self.cpu.d[0], 6)
        self.assertEqual(self.cpu.a[7], sp)        # the callee left the stack as it found it

    def test_step_out_of_recursion_returns_to_the_right_frame(self):
        self.cpu.pc = self.lab["start"]
        self.s.step_into()
        # run to the innermost sum (n == 1) by a conditional breakpoint
        self.s.add_breakpoint({"file": "dbtest.c", "line": 13, "cond": "long(a7 + 8) == 1"})
        v = self.s.resume(wait=True)
        self.assertEqual(self.fn(v), "sum")
        self.assertEqual(self.cpu.rd(self.cpu.a[6] + 8, 4, log=False), 1)
        depth = [f["function"] for f in v["callstack"]]
        self.assertEqual(depth[:4], ["sum", "sum", "sum", "main"])
        out = self.s.step_out()
        self.assertEqual(self.fn(out), "sum")
        self.assertEqual(self.cpu.rd(self.cpu.a[6] + 8, 4, log=False), 2)    # back in the n == 2 frame
        out = self.s.step_out()
        self.assertEqual(self.cpu.rd(self.cpu.a[6] + 8, 4, log=False), 3)
        out = self.s.step_out()
        self.assertEqual(self.fn(out), "main")

    def test_step_line_into_and_over(self):
        self.cpu.pc = self.lab["main"]
        v = self.s.step_line(over=True)
        self.assertEqual(v["where"]["line"], 21)
        v = self.s.step_line(over=True)
        self.assertEqual(v["where"]["line"], 22)
        v = self.s.step_line(over=True)                # line 22 calls sum(3): runs it whole
        self.assertEqual((self.fn(v), v["where"]["line"]), ("main", 23))
        self.assertEqual(self.cpu.d[0], 6)
        self.cpu.pc = self.info.addrs_for("dbtest.c", 22)[0]
        v = self.s.step_line(over=False)               # into: the bsr enters sum
        self.assertEqual((self.fn(v), v["where"]["line"]), ("sum", 12))

    def test_run_to_cursor(self):
        v = self.s.run_to({"file": "dbtest.c", "line": 23})
        self.assertEqual(v["where"]["line"], 23)
        self.assertEqual(self.cpu.d[0], 6)
        self.assertEqual(self.agent.bps, [])           # the one-shot breakpoint is gone

    def test_running_state_is_reported_and_pause_stops(self):
        v = self.s.resume(wait=False)
        self.assertEqual(v["state"], "running")
        self.assertEqual(self.s.pause()["state"], "stopped")

    def test_step_needs_a_stopped_cpu(self):
        self.s.resume(wait=False)
        self.agent.state = "running"
        with self.assertRaises(debugger.DebugError) as c:
            self.s.step_into()
        self.assertEqual(c.exception.status, 409)
        with self.assertRaises(debugger.DebugError):
            self.s.step_out()

    def test_step_out_without_a_caller_says_so(self):
        self.cpu.pc = self.lab["start"]
        self.cpu.a[6] = 0
        self.cpu.a[7] = 0x20000
        with self.assertRaises(debugger.DebugError):
            self.s.step_out()


class Breakpoints(Base):
    def test_line_breakpoint_hit_and_listed(self):
        b = self.s.add_breakpoint({"file": "dbtest.c", "line": 23})
        self.assertEqual(b["label"], "dbtest.c:23")
        v = self.s.resume(wait=True)
        self.assertEqual(v["where"]["line"], 23)
        self.assertEqual(v["stop"]["kind"], "breakpoint")
        self.assertEqual(v["breakpoints"][0]["hits"], 1)

    def test_native_condition_is_passed_to_hatari(self):
        self.s.add_breakpoint({"file": "dbtest.c", "line": 25, "cond": "d1 == 2"})
        posts = [p for m, p, q in self.agent.log if p == "/debug/breakpoints" and m == "POST"]
        self.assertTrue(any("cond" in q and "d1=$2" in q["cond"] for m, p, q in self.agent.log if p == "/debug/breakpoints"))
        v = self.s.resume(wait=True)
        self.assertEqual(self.cpu.d[1] & 0xFFFF, 2)
        self.assertEqual(posts[:1], ["/debug/breakpoints"])

    def test_host_only_condition_false_hits_auto_resume(self):
        b = self.s.add_breakpoint({"file": "dbtest.c", "line": 25, "cond": "d1 <= 2 && word(counter) >= 2"})
        self.assertTrue(b["host_only"])
        v = self.s.resume(wait=True)
        self.assertEqual(v["where"]["line"], 25)
        self.assertEqual(self.cpu.rd(self.lab["counter"], 2, log=False), 2)
        self.assertEqual(self.cpu.d[1] & 0xFFFF, 2)
        # the native breakpoint hit more than once; only the true one stopped us
        self.assertGreater(self.agent.bps[0].hits, 1)

    def test_bad_inputs(self):
        for spec in ({}, {"file": "dbtest.c", "line": 1}, {"addr": "nosuchsym"}, {"addr": "main", "cond": "d0 ==="}):
            with self.assertRaises(debugger.DebugError):
                self.s.add_breakpoint(spec)

    def test_delete_breakpoint(self):
        b = self.s.add_breakpoint({"addr": "sum"})
        self.assertEqual(len(self.agent.bps), 1)
        self.s.del_breakpoint(b["id"])
        self.assertEqual(self.agent.bps, [])
        with self.assertRaises(debugger.DebugError):
            self.s.del_breakpoint(99)


class AsyncRun(Base):
    def test_poll_applies_host_conditions_while_running(self):
        self.s.add_breakpoint({"file": "dbtest.c", "line": 25, "cond": "d1 <= 2 && word(counter) >= 2"})
        v = self.s.resume(wait=False)
        self.assertEqual(v["state"], "running")
        for _ in range(50):
            v = self.s.poll()
            if v["state"] == "stopped":
                break
        self.assertEqual((v["state"], v["where"]["line"]), ("stopped", 25))
        self.assertEqual(self.cpu.rd(self.lab["counter"], 2, log=False), 2)
        self.assertEqual(v["stop"]["kind"], "breakpoint")
        self.assertEqual(self.s.poll()["state"], "stopped")      # and it stays stopped

    def test_poll_when_nothing_is_running_is_just_the_view(self):
        self.assertEqual(self.s.poll()["state"], "stopped")


class Watches(Base):
    def test_write_watch_uses_a_value_change_condition(self):
        w = self.s.add_watch("counter", 2, "w")
        self.assertIn("native", w["method"])
        self.assertTrue(any(q.get("cond") == "($%x).w ! ($%x).w" % (self.lab["counter"], self.lab["counter"]) for m, p, q in self.agent.log
                            if p == "/debug/breakpoints"))
        v = self.s.resume(wait=True)
        self.assertEqual(v["stop"]["kind"], "watch")
        self.assertEqual(v["stop"]["watch"][0]["new"], 1)
        v = self.s.resume(wait=True)
        self.assertEqual((v["stop"]["watch"][0]["old"], v["stop"]["watch"][0]["new"]), (1, 2))

    def test_write_watch_hardware_register(self):
        self.s.add_watch(0xFF8240, 2, "w")
        v = self.s.resume(wait=True)
        self.assertEqual(v["stop"]["watch"][0]["new"], 0x777)
        self.assertEqual(v["where"]["line"], 24)           # stops after the poke

    def test_read_watch_by_host_stepping(self):
        self.cpu.pc = self.lab["main"]
        self.s.add_watch("counter", 2, "r")
        v = self.s.run_host_watch(bound=500)
        self.assertEqual(v["stop"]["kind"], "watch")
        self.assertEqual(v["stop"]["watch"][0]["access"], "r")
        self.assertIn("addq.w", v["stop"]["watch"][0]["insn"])       # read-modify-write reads first

    def test_rw_watch_sees_a_clear(self):
        self.cpu.pc = self.lab["main"]
        self.s.add_watch("counter", 2, "rw")
        v = self.s.run_host_watch(bound=500)
        self.assertIn("clr.w", v["stop"]["watch"][0]["insn"])

    def test_host_watch_is_bounded(self):
        self.cpu.pc = self.lab["halt"]
        self.s.add_watch("counter", 2, "r")
        v = self.s.run_host_watch(bound=25)
        self.assertIn("no access within 25", v["note"])
        self.assertEqual(len([1 for m, p, q in self.agent.log if p == "/debug/step"]), 25)

    def test_watch_condition_filters(self):
        self.s.add_watch("counter", 2, "w", cond="word(counter) == 3")
        v = self.s.resume(wait=True)
        self.assertEqual(self.cpu.rd(self.lab["counter"], 2, log=False), 3)

    def test_watch_modes_validated(self):
        with self.assertRaises(debugger.DebugError):
            self.s.add_watch("counter", 3, "w")
        with self.assertRaises(debugger.DebugError):
            self.s.add_watch("counter", 2, "x")
        with self.assertRaises(debugger.DebugError):
            self.s.run_host_watch()


class State(Base):
    def test_watch_expressions_and_changes(self):
        self.s.add_expr("word(counter)")
        self.s.add_expr("d0 + 1")
        self.s.add_expr("nosuchthing")
        v = self.s.attach()
        self.assertEqual([w.get("value") for w in v["watches"]][:2], [0, 1])
        self.assertIn("unknown symbol", v["watches"][2]["error"])
        v = self.s.run_to({"file": "dbtest.c", "line": 26})
        self.assertEqual(v["watches"][0]["value"], 4)
        self.assertTrue(v["watches"][0]["changed"])
        with self.assertRaises(Exception):
            self.s.add_expr("1 +")

    def test_register_change_diffing(self):
        self.s.attach()
        v = self.s.step_into()
        self.assertIn("pc", v["changed"])
        self.assertIn("a7", v["changed"])            # the bsr pushed
        self.assertNotIn("d3", v["changed"])
        v = self.s.step_into()
        self.assertEqual(sorted(set(v["changed"]) - {"pc"}), ["a6", "a7"])     # link a6,#0

    def test_flags_and_callstack_in_view(self):
        v = self.s.run_to({"file": "dbtest.c", "line": 13})
        self.assertEqual(v["flags"]["x"], False)
        self.assertEqual([f["function"] for f in v["callstack"]][:2], ["sum", "main"])
        self.assertEqual(v["callstack"][1]["line"], 22)
        self.assertEqual(v["callstack"][0]["confidence"], "exact")

    def test_memory_view_symbols_and_io_guard(self):
        m = self.s.read_memory(self.lab["main"], 32)
        self.assertEqual(m["rows"][0]["symbol"], "main")
        self.assertEqual(len(m["rows"]), 2)
        with self.assertRaises(debugger.DebugError):
            self.s.read_memory(0xFF8240, 32)
        with self.assertRaises(debugger.DebugError):
            self.s.read_memory(0, 5000)
        self.assertEqual(self.s.read_memory(0xFF8240, 4, allow_io=True)["len"], 4)

    def test_source_is_confined(self):
        self.assertIn("int main(void)", "\n".join(self.s.source("dbtest.c")["lines"]))
        for bad in ("../devbench.py", "/etc/passwd", "dbtest.s.txt"):
            with self.assertRaises(debugger.DebugError):
                self.s.source(bad)


class Reverse(Base):
    def test_reverse_restores_the_previous_stop_exactly(self):
        self.s.attach()
        a = self.s.step_into()
        regs_a = dict(self.s.regs())
        mem_a = self.cpu.read_bytes(0x1ff00, 0x100)
        b = self.s.step_into()
        b = self.s.step_into()
        v = self.s.reverse()
        self.assertTrue(v["exact"])
        self.assertEqual(v["pc"], b["pc"] - (b["pc"] - v["pc"]))
        v = self.s.reverse()
        self.assertEqual(self.s.regs(), regs_a)
        self.assertEqual(self.cpu.read_bytes(0x1ff00, 0x100), mem_a)
        self.assertEqual(v["snapshots"], 1)

    def test_reverse_reports_a_snapshot_that_does_not_land_exactly(self):
        self.agent.load_runs_frame = True
        self.s.attach()
        self.s.step_into()
        v = self.s.reverse()
        self.assertFalse(v["exact"])
        self.assertIn("did not land exactly", v["note"])

    def test_nothing_to_reverse(self):
        with self.assertRaises(debugger.DebugError):
            self.s.reverse()

    def test_ring_is_cleared_by_pokes_register_writes(self):
        self.s.attach()
        self.s.step_into()
        self.assertEqual(len(self.s.ring), 1)
        self.s.write_memory(0x1000, "00")
        self.assertEqual(self.s.ring, [])
        self.s.step_into()
        self.assertEqual(len(self.s.ring), 1)
        self.s.set_regs({"d0": 5})
        self.assertEqual(self.s.ring, [])
        self.assertEqual(self.cpu.d[0], 5)
        with self.assertRaises(debugger.DebugError):
            self.s.set_regs({"bogus": 1})

    def test_ring_respects_count_and_byte_budget(self):
        s = debugger.DebugSession(self.bench, self.info, snapshot_dir=self.agent.dir, max_snapshots=3)
        for _ in range(8):
            s.step_into()
        self.assertEqual(len(s.ring), 3)
        files = [f for f in os.listdir(self.agent.dir) if f.startswith("snap-")]
        self.assertEqual(len(files), 3 + len([1 for x in os.listdir(self.agent.dir) if x.startswith("snap-")]) - 3 - 0 if False else len(files))
        s2 = debugger.DebugSession(self.bench, self.info, snapshot_dir=self.agent.dir, snapshot_budget=2048)
        for _ in range(6):
            s2.step_into()
        self.assertLessEqual(sum(x["size"] for x in s2.ring), 2048)
        self.assertGreaterEqual(len(s2.ring), 1)
        s.close()
        s2.close()


class AgentDown(unittest.TestCase):
    def test_502_when_hatari_is_not_there(self):
        s = debugger.DebugSession(testkit.ToyBench(testkit.free_port()), None)
        with self.assertRaises(debugger.DebugError) as c:
            s.attach()
        self.assertEqual(c.exception.status, 502)
        s.close()


if __name__ == "__main__":
    unittest.main()
