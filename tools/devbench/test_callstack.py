#!/usr/bin/env python3
"""Call-stack walker tests, on real stacks produced by the scripted CPU (stdlib only)."""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "testprog"))
import callstack  # noqa: E402
import load  # noqa: E402
import testkit  # noqa: E402

IMG, LAB, INFO, _ = load.load()


def fresh():
    cpu = testkit.FakeCpu(IMG, load.BASE)
    cpu.a[7] = 0x20000
    return cpu


def run_to_depth(cpu, depth):
    """Run until the innermost sum (n == 1) is at ``line 13``."""
    for _ in range(5000):
        if cpu.pc == LAB["sum"] + 4 and cpu.rd(cpu.a[6] + 8, 4, log=False) == depth:
            return
        cpu.step()
    raise AssertionError("did not reach depth")


def walk(cpu, **kw):
    regs = cpu.regs()
    return callstack.walk(regs, lambda a, n: cpu.read_bytes(a, n), (LAB["start"], LAB["end"]),
                          lambda a: (INFO.function(a) or (None,))[0], **kw)


class Chain(unittest.TestCase):
    def test_a6_chain_through_recursion(self):
        cpu = fresh()
        run_to_depth(cpu, 1)
        fr = walk(cpu)
        self.assertEqual([f["func"] for f in fr], ["sum", "sum", "sum", "main", None][:len(fr)])
        self.assertEqual([f["how"] for f in fr][:4], ["pc", "a6", "a6", "a6"])
        # the last frame returns into main: its call site is the bsr to sum on C line 22
        self.assertEqual(INFO.lookup(fr[3]["call_site"])[1], 22)
        self.assertTrue(all(f["verified"] for f in fr))

    def test_each_frame_points_after_its_call(self):
        cpu = fresh()
        run_to_depth(cpu, 1)
        fr = walk(cpu)
        self.assertEqual(fr[1]["pc"], LAB["recurse"] + 12)    # after the bsr inside sum
        self.assertEqual(fr[1]["pc"], fr[2]["pc"])               # recursion: same return address twice
        self.assertGreater(fr[2]["sp"], fr[1]["sp"])

    def test_function_entry_uses_the_return_slot(self):
        cpu = fresh()
        while cpu.pc != LAB["sum"]:
            cpu.step()
        fr = walk(cpu, entry=True)
        self.assertEqual([f["func"] for f in fr][:2], ["sum", "main"])
        self.assertEqual(fr[1]["how"], "scan")

    def test_scan_when_there_is_no_frame_pointer(self):
        cpu = fresh()
        run_to_depth(cpu, 1)
        cpu.a[6] = 0                                # as if built with -fomit-frame-pointer
        fr = walk(cpu)
        funcs = [f["func"] for f in fr]
        self.assertEqual(funcs[:2], ["sum", "sum"])
        self.assertIn("main", funcs)
        self.assertTrue(all(f["how"] in ("pc", "scan") for f in fr))

    def test_only_verified_return_addresses_are_accepted(self):
        cpu = fresh()
        run_to_depth(cpu, 1)
        cpu.a[6] = 0
        sp = cpu.a[7]
        cpu.wr(sp - 4, 4, LAB["sum"] + 2, log=False)       # an address in code, but not after a call
        cpu.a[7] = sp - 4
        fr = walk(cpu)
        self.assertNotIn(LAB["sum"] + 2, [f["pc"] for f in fr])

    def test_bounded_depth(self):
        cpu = fresh()
        run_to_depth(cpu, 1)
        fr = walk(cpu, max_depth=2)
        self.assertEqual(len(fr), 2)

    def test_loop_in_the_chain_terminates(self):
        cpu = fresh()
        run_to_depth(cpu, 1)
        a6 = cpu.a[6]
        cpu.wr(a6, 4, a6, log=False)               # saved a6 points at itself
        self.assertLessEqual(len(walk(cpu)), callstack.MAX_DEPTH)

    def test_garbage_stack_does_not_crash(self):
        rnd = random.Random(7)
        for _ in range(30):
            cpu = fresh()
            cpu.pc = rnd.choice([LAB["main"], LAB["sum"] + 4, 0x30000, 0, 1])
            cpu.a[6] = rnd.choice([0, 1, 0x20000, 0xFFFFFFFF, rnd.randrange(0x40000)])
            cpu.a[7] = rnd.choice([0x1fff0, 0x3fff0, 0xFFFFFFF0, rnd.randrange(0x40000) & ~1])
            for i in range(0, 0x100, 2):
                cpu.mem[0x1f000 + i] = rnd.randrange(256)
            fr = walk(cpu)
            self.assertGreaterEqual(len(fr), 1)
            self.assertLessEqual(len(fr), callstack.MAX_DEPTH)

    def test_unreadable_memory(self):
        fr = callstack.walk({"pc": 0x1000, "a6": 0x2000, "a7": 0x3000}, lambda a, n: None, (0, 0xFFFFFF))
        self.assertEqual(len(fr), 1)

    def test_call_site(self):
        read = lambda a, n: IMG[a - load.BASE:a - load.BASE + n]
        self.assertEqual(callstack.call_site(read, LAB["start"] + 4, LAB["start"], LAB["end"]), LAB["start"])
        self.assertIsNone(callstack.call_site(read, LAB["start"] + 3, LAB["start"], LAB["end"]))
        self.assertIsNone(callstack.call_site(read, LAB["main"] + 2, LAB["start"], LAB["end"]))
        self.assertIsNone(callstack.call_site(read, 0x500, LAB["start"], LAB["end"]))


if __name__ == "__main__":
    unittest.main()
