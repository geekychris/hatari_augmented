#!/usr/bin/env python3
"""Hardware inspector decoders from canned register bytes (stdlib only)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hwinspect as hw  # noqa: E402

SIDE_EFFECTS = [0xFF8800, 0xFF8802, 0xFF8604, 0xFF8606, 0xFF860D, 0xFFFC00, 0xFFFC02, 0xFFFC04, 0xFFFC06,
                0xFFFA2F, 0xFF8A3C + 0x100, 0xFF8E21 + 0x100, 0xFFFFC02]


def mem(**kv):
    """Regs from {addr: bytes}."""
    return hw.Regs([(a, b) for a, b in kv.items()])


class Shifter(unittest.TestCase):
    def regs(self, res=0, base=(0x01, 0x23, 0x40), sync=2, pal=None):
        pal = pal or [0x000, 0x777, 0x700, 0x070, 0x007] + [0] * 11
        r = hw.Regs([(0xFF8201, bytes([base[0], 0, base[1], 0, 0, 0, 0, 0, 0, sync, 0, 0, base[2]])),
                     (0xFF8240, b"".join(p.to_bytes(2, "big") for p in pal)), (0xFF8260, bytes([res]))])
        return r

    def test_resolution_base_sync_palette(self):
        d = hw.shifter(self.regs(), ste=False)
        self.assertEqual(d["resolution"], {"code": 0, "name": "low", "width": 320, "height": 200, "colors": 16})
        self.assertEqual(d["video_base"], 0x012300)
        self.assertEqual(d["sync"], "50 Hz (PAL)")
        self.assertEqual(d["palette"][1]["css"], "#ffffff")
        self.assertEqual(d["palette"][2]["css"], "#ff0000")
        self.assertEqual(len(d["palette"]), 16)

    def test_ste_low_byte_and_4bit_palette(self):
        d = hw.shifter(self.regs(sync=0), ste=True)
        self.assertEqual(d["video_base"], 0x012340)
        self.assertEqual(d["sync"], "60 Hz (NTSC)")
        self.assertEqual(hw.rgb(0x8, True)["b"], 17)       # the STE's bit 3 is the least significant bit
        self.assertEqual(hw.rgb(0xF, True)["b"], 255)

    def test_medium_and_high(self):
        self.assertEqual(len(hw.shifter(self.regs(res=1), ste=False)["palette"]), 4)
        d = hw.shifter(self.regs(res=2), ste=False)
        self.assertEqual((d["resolution"]["width"], d["resolution"]["height"], len(d["palette"])), (640, 400, 2))


class Mfp(unittest.TestCase):
    def test_enables_timers_and_vector(self):
        regs = {0xFFFA07: 0x21, 0xFFFA09: 0x40, 0xFFFA13: 0x21, 0xFFFA17: 0x40, 0xFFFA19: 0x04, 0xFFFA1F: 0xC0,
                0xFFFA1B: 0x08, 0xFFFA1D: 0x70, 0xFFFA23: 0xC0, 0xFFFA25: 0x00, 0xFFFA0B: 0x20}
        r = hw.Regs([(a, bytes([v])) for a, v in regs.items()])
        d = hw.mfp(r)
        self.assertEqual(d["vector_base"], 0x40)
        self.assertIn("Timer A", d["enabled"])
        self.assertIn("Timer B", d["enabled"])
        self.assertIn("GPI4 ACIA", d["enabled"])
        self.assertEqual(d["pending"], ["Timer A"])
        self.assertEqual(d["timers"]["A"]["mode"], "delay /50")
        self.assertEqual(d["timers"]["A"]["data"], 0xC0)
        self.assertAlmostEqual(d["timers"]["A"]["rate_hz"], 2457600 / 50 / 192, places=1)
        self.assertEqual(d["timers"]["B"]["mode"], "event count / pulse width")
        self.assertEqual(d["timers"]["C"]["mode"], "delay /200")
        self.assertEqual(d["timers"]["D"]["mode"], "stopped")


class Others(unittest.TestCase):
    def test_blitter(self):
        r = hw.Regs([(0xFF8A20, (2).to_bytes(2, "big") + (0xFFFE).to_bytes(2, "big") + (0x12345678).to_bytes(4, "big")),
                     (0xFF8A36, (20).to_bytes(2, "big") + (8).to_bytes(2, "big") + bytes([2, 3, 0xC0, 5]))])
        d = hw.blitter(r)
        self.assertEqual((d["src"]["xinc"], d["src"]["yinc"], d["src"]["addr"]), (2, -2, 0x12345678))
        self.assertEqual((d["xcount"], d["ycount"], d["hop"], d["op"]), (20, 8, 2, 3))
        self.assertTrue(d["busy"] and d["hog"])
        self.assertEqual(d["line_number"], 0)

    def test_dma_sound(self):
        r = hw.Regs([(0xFF8901, bytes([3])), (0xFF8903, bytes([0x01, 0, 0x02, 0, 0x03])), (0xFF8921, bytes([0x81]))])
        d = hw.dmasound(r)
        self.assertTrue(d["playing"] and d["loop"])
        self.assertEqual((d["start"], d["rate_hz"], d["stereo"]), (0x010203, 12517, False))

    def test_videl(self):
        r = hw.Regs([(0xFF8266, (0x0010).to_bytes(2, "big")), (0xFF8282, (0xC6).to_bytes(2, "big"))])
        d = hw.videl(r)
        self.assertEqual((d["bits_per_pixel"], d["htotal"]), (8, 0xC6))

    def test_ym_registers(self):
        regs = [0x1C, 0x01, 0, 0, 0, 0, 0x10, 0b00111110, 0x0F, 0x10, 0, 0x20, 0x03, 0x0E, 0xFF, 0]
        d = hw.ym_decode(regs)
        a = d["channels"][0]
        self.assertEqual((a["period"], a["tone"], a["noise"], a["volume"]), (0x11C, True, False, 15))
        self.assertAlmostEqual(a["freq_hz"], 2000000 / (16 * 0x11C), places=1)
        self.assertFalse(d["channels"][1]["tone"])
        self.assertTrue(d["channels"][1]["envelope"])
        self.assertEqual((d["noise_period"], d["envelope_period"], d["envelope_shape"]), (16, 0x320, 0xE))
        self.assertIsNone(hw.ym_decode([0] * 5))

    def test_ym_from_info_text(self):
        text = "\n".join("R%d=0x%02x" % (i, i) for i in range(16))
        self.assertEqual(hw.ym_from_info(text), list(range(16)))
        self.assertIsNone(hw.ym_from_info("nothing useful"))

    def test_parse_info(self):
        self.assertEqual(hw.parse_info("Timer A: 0x1f\nFoo = $a0\nnoise"), {"Timer A": 0x1F, "Foo": 0xA0})


class Safety(unittest.TestCase):
    def test_safe_reads_exclude_side_effects(self):
        for a in SIDE_EFFECTS:
            self.assertFalse(hw.safe(a), hex(a))
        self.assertFalse(hw.safe(0xFF8800))
        self.assertFalse(hw.safe(0xFFFA2F))
        self.assertTrue(hw.safe(0xFF8240, 32))
        self.assertTrue(hw.safe(0xFFFA01, 0x2E))

    def test_every_panel_only_reads_safe_ranges(self):
        for name, spec in hw.PANELS.items():
            for start, n in spec["ranges"]:
                self.assertTrue(hw.safe(start, n), "%s reads %x+%d" % (name, start, n))

    def test_inspect_end_to_end(self):
        reads = []

        def read(a, n):
            reads.append((a, n))
            return bytes(n)
        out = hw.inspect("shifter", read, lambda c: "")
        self.assertIn("palette", out["registers"])
        self.assertTrue(all(hw.safe(a, n) for a, n in reads))
        out = hw.inspect("ym", read, lambda c: "R0=0x1c R1=0x01\n" + "\n".join("R%d=0x00" % i for i in range(2, 16)))
        self.assertEqual(out["registers"]["channels"][0]["period"], 0x11C)
        out = hw.inspect("crossbar", read, lambda c: "Gain: $0f")
        self.assertEqual(out["values"], {"Gain": 15})
        with self.assertRaises(KeyError):
            hw.inspect("nope", read, lambda c: "")


if __name__ == "__main__":
    unittest.main()
