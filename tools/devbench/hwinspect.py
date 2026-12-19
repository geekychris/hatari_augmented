#!/usr/bin/env python3
"""Hardware inspectors for the Atari ST family: Shifter/video, MFP 68901, YM2149,
Blitter, STE DMA sound, Falcon Videl/Crossbar, IKBD/ACIA.

Registers are read through the agent API only from ``SAFE_READS`` (ranges where a read
has no side effect; reading e.g. the MFP data register or the ACIA data register would
change state), and text panels use Hatari's own ``info <topic>`` output, which is
side-effect free.  Decoders are pure functions of register bytes so they are testable
without an emulator.  Stdlib only.
"""
import re

# (start, end exclusive): reads here do not change hardware state.
SAFE_READS = [
    (0xFF8201, 0xFF8210),      # Shifter: video base / counter / sync
    (0xFF8240, 0xFF8262),      # Shifter: palette, resolution
    (0xFF8266, 0xFF8268),      # Falcon shift mode
    (0xFF8282, 0xFF82C4),      # Falcon Videl timing registers
    (0xFF8900, 0xFF8926),      # STE DMA sound
    (0xFF8A00, 0xFF8A3E),      # Blitter (not its control register's busy side effect: reading is safe)
    (0xFF9800, 0xFF9C00),      # Falcon palette
    (0xFFFA01, 0xFFFA2F),      # MFP up to, not including, the data register UDR
]

PANELS = {}


def safe(addr, n=1):
    return any(s <= addr and addr + n <= e for s, e in SAFE_READS)


def u16(b, a):
    return b[a] << 8 | b[a + 1]


def u32(b, a):
    return b[a] << 24 | b[a + 1] << 16 | b[a + 2] << 8 | b[a + 3]


class Regs:
    """Address -> byte view over a few read ranges."""

    def __init__(self, ranges):
        self.m = {}
        for start, data in ranges:
            for i, x in enumerate(data):
                self.m[start + i] = x

    def b(self, a):
        return self.m.get(a, 0)

    def w(self, a):
        return self.b(a) << 8 | self.b(a + 1)

    def l(self, a):
        return self.w(a) << 16 | self.w(a + 2)


def panel(name, ranges):
    def deco(fn):
        PANELS[name] = {"ranges": ranges, "decode": fn}
        return fn
    return deco


def rgb(v, ste):
    """Palette word -> (r, g, b, '#rrggbb'); ST has 3 bits per gun, STE 4 (bit 3 is the LSB)."""
    def gun(n):
        if ste:
            n = (n & 7) << 1 | (n >> 3 & 1)
            return n * 17
        return (n & 7) * 255 // 7
    r, g, b = gun(v >> 8 & 15), gun(v >> 4 & 15), gun(v & 15)
    return {"r": r, "g": g, "b": b, "css": "#%02x%02x%02x" % (r, g, b)}


@panel("shifter", [(0xFF8201, 15), (0xFF8240, 34)])
def shifter(r, ste=True, **_):
    res = r.b(0xFF8260) & 3
    mode = {0: ("low", 320, 200, 16), 1: ("medium", 640, 200, 4), 2: ("high", 640, 400, 2)}.get(res, ("invalid", 0, 0, 0))
    base = r.b(0xFF8201) << 16 | r.b(0xFF8203) << 8 | (r.b(0xFF820D) if ste else 0)
    counter = r.b(0xFF8205) << 16 | r.b(0xFF8207) << 8 | r.b(0xFF8209)
    pal = [dict(index=i, value=r.w(0xFF8240 + 2 * i) & 0xFFF, **rgb(r.w(0xFF8240 + 2 * i), ste)) for i in range(16)]
    return {"resolution": {"code": res, "name": mode[0], "width": mode[1], "height": mode[2], "colors": mode[3]},
            "video_base": base, "video_counter": counter, "sync": "50 Hz (PAL)" if r.b(0xFF820A) & 2 else "60 Hz (NTSC)",
            "palette": pal[:mode[3]] if mode[3] else pal, "ste_palette_bits": ste}


MFP_A = ["GPI7 mono detect", "GPI6 RI", "Timer A", "RX buffer full", "RX error", "TX buffer empty", "TX error", "Timer B"]
MFP_B = ["GPI5 FDC/HDC", "GPI4 ACIA", "Timer C", "Timer D", "GPI3 blitter", "GPI2 RI", "GPI1 DCD", "GPI0 busy"]
MFP_DIV = [None, 4, 10, 16, 50, 64, 100, 200]


def _names(byte_a, byte_b):
    out = [MFP_A[i] for i in range(8) if byte_a >> (7 - i) & 1]
    out += [MFP_B[i] for i in range(8) if byte_b >> (7 - i) & 1]
    return out


@panel("mfp", [(0xFFFA01, 0x2E)])
def mfp(r, **_):
    def timer(ctrl, data_reg, div_index_bits):
        d = MFP_DIV[div_index_bits] if div_index_bits < 8 else None
        data = r.b(data_reg) or 256
        mode = "stopped" if div_index_bits == 0 else "delay /%d" % d if d else "event count / pulse width"
        hz = 2457600 / d / data if d and div_index_bits else None
        return {"control": ctrl, "mode": mode, "data": r.b(data_reg), "rate_hz": round(hz, 2) if hz else None}
    tcdcr = r.b(0xFFFA1D)
    return {"vector_base": r.b(0xFFFA17) & 0xF0, "auto_end_of_interrupt": not r.b(0xFFFA17) & 8,
            "gpip": r.b(0xFFFA01), "aer": r.b(0xFFFA03), "ddr": r.b(0xFFFA05),
            "enabled": _names(r.b(0xFFFA07), r.b(0xFFFA09)), "pending": _names(r.b(0xFFFA0B), r.b(0xFFFA0D)),
            "in_service": _names(r.b(0xFFFA0F), r.b(0xFFFA11)), "masked_in": _names(r.b(0xFFFA13), r.b(0xFFFA15)),
            "timers": {"A": timer(r.b(0xFFFA19), 0xFFFA1F, r.b(0xFFFA19) & 7 if not r.b(0xFFFA19) & 8 else 8),
                       "B": timer(r.b(0xFFFA1B), 0xFFFA21, r.b(0xFFFA1B) & 7 if not r.b(0xFFFA1B) & 8 else 8),
                       "C": timer(tcdcr, 0xFFFA23, tcdcr >> 4 & 7), "D": timer(tcdcr, 0xFFFA25, tcdcr & 7)}}


@panel("blitter", [(0xFF8A00, 0x3E)])
def blitter(r, **_):
    ctrl = r.b(0xFF8A3C)
    return {"halftone": [r.w(0xFF8A00 + 2 * i) for i in range(16)],
            "src": {"xinc": r.w(0xFF8A20) - (0x10000 if r.w(0xFF8A20) & 0x8000 else 0),
                    "yinc": r.w(0xFF8A22) - (0x10000 if r.w(0xFF8A22) & 0x8000 else 0), "addr": r.l(0xFF8A24)},
            "dst": {"xinc": r.w(0xFF8A2E) - (0x10000 if r.w(0xFF8A2E) & 0x8000 else 0),
                    "yinc": r.w(0xFF8A30) - (0x10000 if r.w(0xFF8A30) & 0x8000 else 0), "addr": r.l(0xFF8A32)},
            "endmasks": [r.w(0xFF8A28), r.w(0xFF8A2A), r.w(0xFF8A2C)], "xcount": r.w(0xFF8A36), "ycount": r.w(0xFF8A38),
            "hop": r.b(0xFF8A3A) & 3, "op": r.b(0xFF8A3B) & 15,
            "busy": bool(ctrl & 0x80), "hog": bool(ctrl & 0x40), "smudge": bool(ctrl & 0x20), "line_number": ctrl & 15,
            "skew": r.b(0xFF8A3D)}


@panel("dmasound", [(0xFF8900, 0x26)])
def dmasound(r, **_):
    rates = [6258, 12517, 25033, 50066]
    mode = r.b(0xFF8921)
    a = lambda base: r.b(base) << 16 | r.b(base + 2) << 8 | r.b(base + 4)
    return {"playing": bool(r.b(0xFF8901) & 1), "loop": bool(r.b(0xFF8901) & 2), "start": a(0xFF8903),
            "counter": a(0xFF8909), "end": a(0xFF890F), "rate_hz": rates[mode & 3], "stereo": not mode & 0x80}


@panel("videl", [(0xFF8260, 2), (0xFF8266, 2), (0xFF8282, 0x42)])
def videl(r, **_):
    shift = r.w(0xFF8266)
    bpp = {0x000: 4, 0x010: 8, 0x100: 1, 0x400: 16}
    return {"st_shift": r.b(0xFF8260) & 3, "falcon_shift": shift,
            "bits_per_pixel": bpp.get(shift & 0x510, bpp.get(shift & 0x400, None)),
            "htotal": r.w(0xFF8282), "hdb": r.w(0xFF8284), "vtotal": r.w(0xFF82A2), "vco": r.w(0xFF82C0), "vmode": r.w(0xFF82C2)}


# panels backed by Hatari's own "info" text (no register addresses are safe to read for them)
INFO_PANELS = {"ym": "ym", "crossbar": "crossbar", "ikbd": "ikbd", "acia": "acia", "video": "video"}
PANELS_ALL = list(PANELS) + [p for p in INFO_PANELS if p not in PANELS]


def parse_info(text):
    """Best-effort name/value pairs out of an ``info`` text: 'NAME: 0x1f', 'NAME = $1f', 'R3=0x0f'."""
    out = {}
    for m in re.finditer(r"([A-Za-z][\w /.\-]{0,30}?)\s*[:=]\s*(?:0x|\$)([0-9a-fA-F]+)\b", text):
        out.setdefault(m.group(1).strip(), int(m.group(2), 16))
    return out


def ym_decode(regs):
    """Decode the 16 YM2149 registers (list of ints)."""
    if len(regs) < 14:
        return None
    clock = 2000000
    chans = []
    for i in range(3):
        period = (regs[2 * i + 1] & 15) << 8 | regs[2 * i]
        mixer = regs[7]
        chans.append({"channel": "ABC"[i], "period": period, "freq_hz": round(clock / (16 * period), 1) if period else None,
                      "tone": not mixer >> i & 1, "noise": not mixer >> (i + 3) & 1,
                      "volume": regs[8 + i] & 15, "envelope": bool(regs[8 + i] & 16)})
    env = regs[11] | regs[12] << 8
    return {"channels": chans, "noise_period": regs[6] & 31, "envelope_period": env, "envelope_shape": regs[13] & 15,
            "port_a": regs[14] if len(regs) > 14 else None}


def ym_from_info(text):
    """YM registers from info text, when it prints them as R0..R15 values."""
    vals = {}
    for m in re.finditer(r"\bR(?:eg)?\s*(\d{1,2})\s*[:=]?\s*(?:0x|\$)?([0-9a-fA-F]{2})\b", text):
        vals.setdefault(int(m.group(1)), int(m.group(2), 16))
    return [vals.get(i, 0) for i in range(16)] if len(vals) >= 14 else None


def inspect(name, read, cmd, ste=True):
    """One panel.  read(addr, n) -> bytes (agent /mem); cmd(text) -> str (debugger command)."""
    out = {"panel": name}
    if name in PANELS:
        spec = PANELS[name]
        ranges = []
        for start, n in spec["ranges"]:
            if not safe(start, n):
                raise ValueError("refusing to read %x+%d: not in SAFE_READS" % (start, n))
            ranges.append((start, read(start, n)))
        out["registers"] = spec["decode"](Regs(ranges), ste=ste)
    if name in INFO_PANELS or name in ("mfp", "blitter", "dmasound", "videl"):
        topic = INFO_PANELS.get(name, name)
        text = cmd("info " + topic)
        out["info"] = text
        if name not in PANELS:
            out["values"] = parse_info(text)
        if name == "ym":
            regs = ym_from_info(text)
            if regs:
                out["registers"] = ym_decode(regs)
    if name not in PANELS and name not in INFO_PANELS:
        raise KeyError(name)
    return out
