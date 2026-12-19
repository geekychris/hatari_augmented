#!/usr/bin/env python3
"""Atari TOS executable (.PRG) parser: header, segments, DRI/GST symbol table
(including GST long names) and the relocation table.  Stdlib only.

    prg = parse(bytes)         # raises PrgError on malformed input
    prg.text, prg.data, prg.bss_size, prg.symbols, prg.relocs
"""
import struct


class PrgError(ValueError):
    pass


T_TEXT, T_DATA, T_BSS = 0x0200, 0x0400, 0x0100
T_GLOBAL, T_DEFINED, T_EQU, T_LONGNAME, T_FILE = 0x2000, 0x8000, 0x4000, 0x0048, 0x0080
MAX_SYMBOLS = 1 << 20


class Symbol:
    __slots__ = ("name", "type", "value")

    def __init__(self, name, type_, value):
        self.name, self.type, self.value = name, type_, value

    @property
    def segment(self):
        return {T_TEXT: "text", T_DATA: "data", T_BSS: "bss"}.get(self.type & 0x0700)

    def __repr__(self):
        return "Symbol(%r, %s, $%x)" % (self.name, self.segment, self.value)


class Prg:
    def __init__(self):
        self.text = self.data = b""
        self.bss_size = 0
        self.symbols = []
        self.relocs = []          # offsets (into text+data) of relocated longs
        self.flags = 0
        self.absflag = 0

    @property
    def image(self):
        return self.text + self.data

    def segment_base(self, seg, load):
        """Address of a segment when text is loaded at ``load``."""
        if seg == "text":
            return load
        if seg == "data":
            return load + len(self.text)
        return load + len(self.text) + len(self.data)

    def symbol_address(self, sym, load):
        """Load address of a symbol (DRI values are relative to their own
        segment, as in Hatari's symbols.c); None for absolute/external ones."""
        seg = sym.segment
        return None if seg is None else self.segment_base(seg, load) + sym.value

    def is_relocated_long(self, off):
        return off in self._reloc_set

    _reloc_set = frozenset()


def parse(buf):
    buf = bytes(buf)
    if len(buf) < 28:
        raise PrgError("file shorter than the 28-byte PRG header")
    magic, tsize, dsize, bsize, ssize, _res, flags, absflag = struct.unpack(">HLLLLLLH", buf[:28])
    if magic != 0x601A:
        raise PrgError("bad magic $%04x (not a PRG: expected $601a)" % magic)
    if 28 + tsize + dsize > len(buf):
        raise PrgError("text+data (%d bytes) exceed the file" % (tsize + dsize))
    if 28 + tsize + dsize + ssize > len(buf):
        raise PrgError("symbol table (%d bytes) exceeds the file" % ssize)
    if ssize // 14 > MAX_SYMBOLS:
        raise PrgError("absurd symbol count")
    p = Prg()
    p.flags, p.absflag, p.bss_size = flags, absflag, bsize
    p.text = buf[28:28 + tsize]
    p.data = buf[28 + tsize:28 + tsize + dsize]
    p.symbols = _symbols(buf[28 + tsize + dsize:28 + tsize + dsize + ssize])
    p.relocs = _relocs(buf[28 + tsize + dsize + ssize:], tsize + dsize) if absflag == 0 else []
    p._reloc_set = frozenset(p.relocs)
    return p


def _symbols(tab):
    out = []
    n = len(tab) // 14
    i = 0
    while i < n:
        raw, typ, val = struct.unpack(">8sHL", tab[i * 14:i * 14 + 14])
        name = raw
        i += 1
        if typ & T_LONGNAME == T_LONGNAME:
            if i >= n:
                raise PrgError("long symbol name runs past the symbol table")
            name += tab[i * 14:i * 14 + 14]
            i += 1
        out.append(Symbol(name.split(b"\0")[0].decode("latin-1"), typ, val))
    return out


def _relocs(tab, size):
    if len(tab) < 4:
        return []
    first = struct.unpack(">L", tab[:4])[0]
    if first == 0:
        return []
    out, off, i = [], first, 4
    while True:
        if off + 4 > size:
            raise PrgError("relocation at $%x lies outside the image" % off)
        out.append(off)
        while True:
            if i >= len(tab):
                raise PrgError("relocation table is not terminated")
            b = tab[i]
            i += 1
            if b == 0:
                return out
            if b == 1:
                off += 254
                continue
            if b & 1:
                raise PrgError("odd relocation step %d" % b)
            off += b
            break
        if len(out) > size // 2 + 1:
            raise PrgError("relocation table longer than the image")
