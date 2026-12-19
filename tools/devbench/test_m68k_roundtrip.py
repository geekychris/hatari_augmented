#!/usr/bin/env python3
"""Encode/decode round trips: the 64K-opcode sweep with a ratchet, and whole-image exports."""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import disasm  # noqa: E402
import m68k_asm  # noqa: E402
import m68k_dis  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
# The exact-instruction count of the sweep below must never drop under this
# (it only ever goes up as the disassembler learns more of the instruction set).
RATCHET_EXACT = 83000
EXTS = ((0x1234, 0x5678, 0x9ABC, 0xDEF0), (0x0000, 0x7FFF, 0x0008, 0xFFFF))


def fixture():
    with open(os.path.join(HERE, "testdata", "fixture.s")) as f:
        return m68k_asm.assemble(f.read())


class Sweep(unittest.TestCase):
    def test_every_opcode_roundtrips_or_is_data(self):
        exact = mismatch = n020 = 0
        bad = []
        for op in range(0x10000):
            for ext in EXTS:
                buf = op.to_bytes(2, "big") + b"".join(e.to_bytes(2, "big") for e in ext)
                i = m68k_dis.decode(buf, 0, 0x1000)
                if not i.valid:
                    continue
                if i.v020:              # decoded for display; export keeps it as dc.w
                    n020 += 1
                    continue
                try:
                    ok = m68k_asm.encode_insn(i.render(), 0x1000, {}) == i.data
                except m68k_asm.AsmError:
                    ok = False
                if ok:
                    exact += 1
                else:
                    mismatch += 1
                    bad.append("%04x %s" % (op, i.render()))
        # a decoded instruction the assembler cannot reproduce must not exist:
        # the decoder declines (dc.w) instead
        self.assertEqual(bad[:10], [])
        self.assertGreaterEqual(exact, RATCHET_EXACT)
        self.assertGreater(n020, 0)


class Image(unittest.TestCase):
    def test_fixture_export_is_byte_identical(self):
        img, labels = fixture()
        d = disasm.Disassembly(img, 0x10000, entries=[labels["start"]])
        stats = {}
        text = d.export_asm(stats)
        out, _ = m68k_asm.assemble(text)
        self.assertEqual(out, img)
        self.assertGreater(stats["exact"], 20)
        self.assertEqual(stats["fallback"], 0)

    def test_fixture_with_symbols_and_annotations(self):
        img, labels = fixture()
        syms = {labels[n]: n for n in ("start", "init", "table_call", "fn0", "fn1", "fn2", "msg", "table", "count")}
        ann = {"labels": {"%x" % labels["loop"]: "scan_loop"}, "comments": {"%x" % labels["done"]: "length in d0"},
               "regions": [{"start": labels["msg"], "end": labels["table"], "kind": "string"},
                           {"start": labels["table"], "end": labels["count"], "kind": "long"}]}
        d = disasm.Disassembly(img, 0x10000, symbols=syms, annotations=ann, entries=[labels["start"]])
        ok, text = disasm.roundtrip(d)
        self.assertTrue(ok)
        self.assertIn("scan_loop:", text)
        self.assertIn("; length in d0", text)
        self.assertIn("dc.l $", text)

    def test_random_images_roundtrip_even_with_everything_traced(self):
        rnd = random.Random(14)
        for n in range(6):
            img = bytes(rnd.randrange(256) for _ in range(2048))
            d = disasm.Disassembly(img, 0x20000, trace=range(0x20000, 0x20000 + 2048, 2), entries=[0x20000])
            ok, _ = disasm.roundtrip(d)
            self.assertTrue(ok, "seed %d" % n)

    def test_unsupported_forms_become_dc_w_in_export(self):
        img = bytes.fromhex("a000f2004e7560fe")
        d = disasm.Disassembly(img, 0x1000, trace=[0x1000, 0x1002, 0x1004, 0x1006])
        ok, text = disasm.roundtrip(d)
        self.assertTrue(ok)
        self.assertIn("rts", text)


if __name__ == "__main__":
    unittest.main()
