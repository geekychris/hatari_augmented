#!/usr/bin/env python3
"""Tests for the disassembly model and its annotation file (stdlib only)."""
import json
import os
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import disasm  # noqa: E402
import m68k_asm  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = 0x10000


def jload(path):
    with open(path) as f:
        return json.load(f)


def jraw(path):
    with open(path) as f:
        return f.read()


def fixture():
    with open(os.path.join(HERE, "testdata", "fixture.s")) as f:
        return m68k_asm.assemble(f.read())


class Classification(unittest.TestCase):
    def setUp(self):
        self.img, self.lab = fixture()

    def test_static_reaches_code_and_leaves_data(self):
        d = disasm.Disassembly(self.img, BASE, entries=[self.lab["start"]])
        code = {a for a, i in d.insns.items()}
        for n in ("start", "init", "table_call", "loop", "done"):
            self.assertIn(self.lab[n], code, n)
        # fn0.. are only reached through the jump table: static analysis can't see them
        self.assertNotIn(self.lab["fn0"], code)
        self.assertEqual(d.item_at(self.lab["msg"]).kind, "data")

    def test_trace_beats_static_data(self):
        d = disasm.Disassembly(self.img, BASE, entries=[self.lab["start"]],
                               trace=[self.lab["fn0"], self.lab["fn0"] + 6])
        self.assertIn(self.lab["fn0"], d.insns)
        self.assertEqual(d.insns[self.lab["fn0"]].mnem, "addq")
        self.assertEqual(d.item_at(self.lab["fn0"]).why, "trace")

    def test_manual_beats_trace(self):
        # the trace claims code in the string; the manual data region wins
        a = self.lab["msg"]
        ann = {"labels": {}, "comments": {}, "regions": [{"start": a, "end": a + 6, "kind": "string"}]}
        d = disasm.Disassembly(self.img, BASE, annotations=ann, trace=[a, a + 2, a + 4])
        self.assertNotIn(a, d.insns)
        self.assertEqual(d.item_at(a).why, "manual")
        # and a manual code region beats "data"
        ann = {"labels": {}, "comments": {}, "regions": [{"start": self.lab["fn0"], "end": self.lab["fn0"] + 8, "kind": "code"}]}
        d = disasm.Disassembly(self.img, BASE, annotations=ann)
        self.assertEqual(d.item_at(self.lab["fn0"]).why, "manual")

    def test_no_overlap_and_full_coverage(self):
        d = disasm.Disassembly(self.img, BASE, entries=[BASE], trace=range(BASE, BASE + len(self.img), 2))
        pos = BASE
        for it in d.items:
            self.assertEqual(it.addr, pos)
            pos += it.size
        self.assertEqual(pos, BASE + len(self.img))
        self.assertEqual(sum(1 for i in d.insns.values()), sum(1 for it in d.items if it.insn))

    def test_odd_trace_ignored(self):
        d = disasm.Disassembly(self.img, BASE, trace=[BASE + 1])
        self.assertEqual(d.insns, {})


class Xrefs(unittest.TestCase):
    def setUp(self):
        self.img, self.lab = fixture()
        self.d = disasm.Disassembly(self.img, BASE, entries=[self.lab["start"]], trace=[self.lab["fn0"], self.lab["fn2"]])

    def kinds(self, name):
        return {(x["from"], x["kind"]) for x in self.d.xrefs(self.lab[name])["xrefs"]}

    def test_call_and_branch_kinds(self):
        self.assertEqual(self.kinds("init"), {(self.lab["start"] + 6, "jsr")})
        self.assertIn(("branch"), {k for _, k in self.kinds("loop")})
        self.assertIn("jsr", {k for _, k in self.kinds("table_call")})

    def test_data_kinds_read_write_rmw_ref(self):
        k = {k for _, k in self.kinds("count")}
        self.assertTrue({"write", "rmw"} <= k, k)
        self.assertIn("ref", {k for _, k in self.kinds("msg")})
        self.assertIn("ref", {k for _, k in self.kinds("table")})
        self.assertIn("branch", {k for _, k in self.kinds("fn2")})

    def test_mid_instruction_target_reports_offset(self):
        a = self.lab["done"]                    # move.w d0,count.l: 6 bytes
        img = bytearray(self.img)
        d = disasm.Disassembly(bytes(img), BASE, entries=[self.lab["start"]])
        xs = d.xrefs(a)
        self.assertEqual(xs["addr"], a)
        # a reference into the middle of the instruction is reported on it, with the offset
        d.refs.setdefault(a + 2, []).append((BASE, "read"))
        d._rk = None
        x = d.xrefs(a)["xrefs"]
        self.assertIn({"from": BASE, "kind": "read", "offset": 2}, x)

    def test_dynamic_jump_sites(self):
        self.assertEqual(len(self.d.dynamic_sites()), 1)
        self.assertEqual(self.d.insns[self.d.dynamic_sites()[0]].mnem, "jmp")


class Names(unittest.TestCase):
    def setUp(self):
        self.img, self.lab = fixture()

    def test_precedence(self):
        a = self.lab["init"]
        syms = {a: "from_symbol", self.lab["start"]: "sym_start"}
        ann = {"labels": {"%x" % a: "from_annotation"}, "comments": {}, "regions": []}
        d = disasm.Disassembly(self.img, BASE, symbols=syms, annotations=ann, entries=[self.lab["start"]])
        self.assertEqual(d.names[a], "from_annotation")
        self.assertEqual(d.names[self.lab["start"]], "sym_start")
        self.assertTrue(d.names[self.lab["loop"]].startswith("L_"))

    def test_builtin_st_names(self):
        d = disasm.Disassembly(self.img, BASE, entries=[self.lab["start"]])
        text = d.row(d.item_at(self.lab["done"] + 6))["text"]
        self.assertIn("palette0", text)
        self.assertEqual(d.namer(0xFFFA07), "mfp_iera")
        self.assertEqual(d.namer(0x4BA), "_hz_200")
        self.assertIsNone(d.namer(0x7000))

    def test_mid_item_name_plus_offset(self):
        d = disasm.Disassembly(self.img, BASE, entries=[self.lab["start"]])
        self.assertEqual(d.namer(self.lab["start"] + 2), d.names[self.lab["start"]] + "+2")

    def test_label_validation(self):
        for good in ("main", "_x", "a.b$c"):
            self.assertTrue(disasm.valid_label(good))
        for bad in ("", "1a", "d0", "A3", "sp", "pc", "has space", "x" * 80, "a-b"):
            self.assertFalse(disasm.valid_label(bad), bad)


class Annotations(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "disasm.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_roundtrip_keeps_unknown_keys_and_sorts(self):
        with open(self.path, "w") as f:
            json.dump({"version": 1, "future_key": {"z": 1}, "labels": {}, "comments": {}, "regions": []}, f)
        an = disasm.Annotations(self.path)
        an.set_label(0x1000, "zeta")
        an.set_label(0x20, "alpha")
        an.set_comment(0x1000, "hello")
        an.set_region(0x1000, 0x1010, "word")
        d = jload(self.path)
        self.assertEqual(d["future_key"], {"z": 1})
        self.assertEqual(d["labels"], {"1000": "zeta", "20": "alpha"})
        raw = jraw(self.path)
        self.assertEqual(raw, json.dumps(d, indent=1, sort_keys=True) + "\n")
        an.set_label(0x20, "")
        self.assertNotIn("20", jload(self.path)["labels"])

    def test_atomic_no_leftover_temp_files(self):
        an = disasm.Annotations(self.path)
        for i in range(5):
            an.set_label(0x100 + i, "l%d" % i)
        self.assertEqual(sorted(f for f in os.listdir(self.tmp.name) if f.startswith(".disasm-")), [])

    def test_concurrent_writers_lose_nothing(self):
        def work(k):
            an = disasm.Annotations(self.path)
            for i in range(10):
                an.set_label(0x1000 + k * 100 + i, "n_%d_%d" % (k, i))
        ts = [threading.Thread(target=work, args=(k,)) for k in range(6)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(len(jload(self.path)["labels"]), 60)

    def test_newer_version_is_read_only(self):
        with open(self.path, "w") as f:
            json.dump({"version": 2, "labels": {"10": "x"}}, f)
        an = disasm.Annotations(self.path)
        self.assertTrue(an.read_only())
        with self.assertRaises(disasm.ReadOnly):
            an.set_label(0x20, "y")
        self.assertEqual(jload(self.path)["version"], 2)

    def test_bad_input_is_rejected_before_writing(self):
        an = disasm.Annotations(self.path)
        with self.assertRaises(disasm.AnnotationError):
            an.set_label(0x10, "d0")
        with self.assertRaises(disasm.AnnotationError):
            an.set_region(0x20, 0x10, "code")
        with self.assertRaises(disasm.AnnotationError):
            an.set_region(0x10, 0x20, "bogus")
        self.assertFalse(os.path.exists(self.path))

    def test_changed_image_is_only_a_warning(self):
        an = disasm.Annotations(self.path)
        an.stamp(disasm.sha1(b"one"), 0x1000)
        self.assertIsNone(an.check_image(disasm.sha1(b"one")))
        self.assertIn("another image", an.check_image(disasm.sha1(b"two")))
        d = disasm.Disassembly(b"\x4e\x75", 0x1000, annotations=an, entries=[0x1000])
        self.assertEqual(len(d.insns), 1)

    def test_region_replace(self):
        an = disasm.Annotations(self.path)
        an.set_region(0x1000, 0x1100, "data")
        an.set_region(0x1040, 0x1050, "code")
        regs = jload(self.path)["regions"]
        self.assertEqual([(r["start"], r["end"], r["kind"]) for r in regs],
                         [(0x1040, 0x1050, "code")])
        an.set_region(0x1000, 0x1100, "auto")
        self.assertEqual(jload(self.path)["regions"], [])


class Profile(unittest.TestCase):
    def test_parse_profile_addresses(self):
        text = ("# disassembly with profile data\nmain:\n$00010000 :  4eb9 ... jsr\n"
                "[...]\n0x00e00030:  move.w d0,d1\nnot an address\n")
        self.assertEqual(disasm.parse_profile_addresses(text), {0x10000, 0xE00030})


if __name__ == "__main__":
    unittest.main()
