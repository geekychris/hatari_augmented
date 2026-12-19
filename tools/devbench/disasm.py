#!/usr/bin/env python3
"""Whole-image disassembly model for the ST DevBench.

    d = Disassembly(mem, base, symbols={addr: name}, annotations=Annotations, trace={pc, ...},
                    entries=[addr, ...])
    d.rows(start, count) / d.xrefs(addr) / d.export_asm()

Code/data classification, strongest first: manual region > execution trace >
static recursive descent from the entry points and from every flow target found
in code > data.  Names, strongest first: annotation > program symbol > built-in
ST hardware/system-variable name > ``L_xxxxxx`` (only for addresses that are
referenced).  ``export_asm`` re-encodes every instruction with ``m68k_asm`` and
emits ``dc.w`` for any that does not come back byte-identical, so assembling the
export always reproduces the image.  Stdlib only.
"""
import bisect
import hashlib
import json
import os
import re
import tempfile
import threading

import m68k_asm
import m68k_dis

VERSION = 1
KINDS = ("code", "data", "byte", "word", "long", "string")
RESERVED = re.compile(r"(?:[dDaA][0-7]|sp|SP|sr|SR|pc|PC|ccr|CCR|usp|USP)$")
LABEL_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_.$]{0,63}$")

# Built-in names: system variables, vectors, ST/STE/Falcon hardware registers.
BUILTIN = {
    0x008: "vec_bus_error", 0x00C: "vec_address_error", 0x010: "vec_illegal", 0x014: "vec_div_zero",
    0x020: "vec_privilege", 0x024: "vec_trace", 0x068: "vec_hbl", 0x070: "vec_vbl",
    0x400: "etv_timer", 0x404: "etv_critic", 0x408: "etv_term", 0x42E: "phystop", 0x432: "_membot",
    0x436: "_memtop", 0x43A: "memval", 0x44E: "_v_bas_ad", 0x454: "vblqueue", 0x45A: "colorptr",
    0x462: "_vbclock", 0x466: "_frclock", 0x4A6: "_nflops", 0x4BA: "_hz_200", 0x4C2: "_drvbits",
    0x4C6: "_dskbufp", 0x4F2: "_sysbase", 0x4F6: "_shell_p", 0x4FA: "_end_os", 0x4FE: "_exec_os",
    0x502: "scr_dump", 0x506: "prv_lsto", 0x50A: "prv_lst", 0x51A: "_cmdload", 0x5A0: "_p_cookies",
    0xFF8001: "memconf", 0xFF8201: "vbase_hi", 0xFF8203: "vbase_mid", 0xFF8205: "vcount_hi",
    0xFF8207: "vcount_mid", 0xFF8209: "vcount_lo", 0xFF820A: "sync_mode", 0xFF820D: "vbase_lo",
    0xFF8260: "shifter_res", 0xFF8604: "fdc_access", 0xFF8606: "dma_mode", 0xFF8609: "dma_hi",
    0xFF860B: "dma_mid", 0xFF860D: "dma_lo", 0xFF8800: "psg_select", 0xFF8802: "psg_write",
    0xFF8A00: "blit_halftone0", 0xFF8A20: "blit_src_xinc", 0xFF8A22: "blit_src_yinc",
    0xFF8A24: "blit_src_addr", 0xFF8A28: "blit_endmask1", 0xFF8A2E: "blit_dst_xinc",
    0xFF8A30: "blit_dst_yinc", 0xFF8A32: "blit_dst_addr", 0xFF8A36: "blit_xcount",
    0xFF8A38: "blit_ycount", 0xFF8A3A: "blit_hop", 0xFF8A3B: "blit_op", 0xFF8A3C: "blit_ctrl",
    0xFF8900: "dma_snd_ctrl", 0xFF8903: "dma_snd_start_hi", 0xFF8921: "dma_snd_mode",
    0xFF8E21: "scu_gp1", 0xFF9200: "joy_fire", 0xFF9202: "joy_dir",
    0xFFFA01: "mfp_gpip", 0xFFFA03: "mfp_aer", 0xFFFA05: "mfp_ddr", 0xFFFA07: "mfp_iera",
    0xFFFA09: "mfp_ierb", 0xFFFA0B: "mfp_ipra", 0xFFFA0D: "mfp_iprb", 0xFFFA0F: "mfp_isra",
    0xFFFA11: "mfp_isrb", 0xFFFA13: "mfp_imra", 0xFFFA15: "mfp_imrb", 0xFFFA17: "mfp_vr",
    0xFFFA19: "mfp_tacr", 0xFFFA1B: "mfp_tbcr", 0xFFFA1D: "mfp_tcdcr", 0xFFFA1F: "mfp_tadr",
    0xFFFA21: "mfp_tbdr", 0xFFFA23: "mfp_tcdr", 0xFFFA25: "mfp_tddr", 0xFFFA27: "mfp_scr",
    0xFFFA29: "mfp_ucr", 0xFFFA2B: "mfp_rsr", 0xFFFA2D: "mfp_tsr", 0xFFFA2F: "mfp_udr",
    0xFFFC00: "ikbd_ctrl", 0xFFFC02: "ikbd_data", 0xFFFC04: "midi_ctrl", 0xFFFC06: "midi_data",
}
for _i in range(16):
    BUILTIN[0xFF8240 + 2 * _i] = "palette%d" % _i
for _i in range(256):
    BUILTIN.setdefault(0xFF9800 + 4 * _i, "falcon_pal%d" % _i)


class AnnotationError(Exception):
    pass


class ReadOnly(AnnotationError):
    pass


def valid_label(name):
    return bool(LABEL_RE.match(name)) and not RESERVED.match(name)


class Annotations:
    """disasm.json v1: {"version", "image_sha1", "base", "labels", "comments", "regions", ...}.

    Unknown keys are preserved, keys are written sorted, writes are atomic
    (temp file + os.replace) and serialised across threads and processes by a
    lock file, so concurrent writers never lose each other's updates."""

    _tlock = threading.Lock()

    def __init__(self, path=None):
        self.path = path

    def load(self):
        if not self.path or not os.path.exists(self.path):
            return {"version": VERSION, "labels": {}, "comments": {}, "regions": []}
        with open(self.path, encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict):
            raise AnnotationError("annotation file is not a JSON object")
        d.setdefault("labels", {})
        d.setdefault("comments", {})
        d.setdefault("regions", [])
        return d

    def read_only(self):
        return self.load().get("version", VERSION) > VERSION

    def update(self, fn):
        """Read-modify-write under a lock; fn(dict) mutates and returns None."""
        if not self.path:
            raise AnnotationError("no annotation file configured")
        with Annotations._tlock, _FileLock(self.path + ".lock"):
            d = self.load()
            if d.get("version", VERSION) > VERSION:
                raise ReadOnly("annotation file is version %s, newer than this tool (%d): read only"
                               % (d["version"], VERSION))
            d["version"] = VERSION
            fn(d)
            _validate(d)
            out = json.dumps(d, indent=1, sort_keys=True) + "\n"
            fd, tmp = tempfile.mkstemp(prefix=".disasm-", dir=os.path.dirname(os.path.abspath(self.path)))
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.write(out)
                os.replace(tmp, self.path)
            except BaseException:
                if os.path.exists(tmp):
                    os.unlink(tmp)
                raise
            return d

    def set_label(self, addr, name):
        def f(d):
            if name:
                d["labels"]["%x" % addr] = name
            else:
                d["labels"].pop("%x" % addr, None)
        if name and not valid_label(name):
            raise AnnotationError("bad label %r: letters, digits, _ . $, not a register name" % name)
        return self.update(f)

    def set_comment(self, addr, text):
        def f(d):
            if text:
                d["comments"]["%x" % addr] = text
            else:
                d["comments"].pop("%x" % addr, None)
        return self.update(f)

    def set_region(self, start, end, kind):
        if kind not in KINDS and kind != "auto":
            raise AnnotationError("kind: one of %s or auto" % ", ".join(KINDS))
        if end <= start:
            raise AnnotationError("region end must be above start")

        def f(d):
            keep = [r for r in d["regions"] if r["end"] <= start or r["start"] >= end]
            if kind != "auto":
                keep.append({"start": start, "end": end, "kind": kind})
            d["regions"] = sorted(keep, key=lambda r: r["start"])
        return self.update(f)

    def check_image(self, sha1):
        """Warning text when the annotations were made for another image."""
        d = self.load()
        if d.get("image_sha1") and d["image_sha1"] != sha1:
            return "annotations were saved for another image (sha1 %s...)" % d["image_sha1"][:8]
        return None

    def stamp(self, sha1, base):
        return self.update(lambda d: d.update(image_sha1=sha1, base=base))


def _validate(d):
    for k, v in d["labels"].items():
        int(k, 16)
        if not valid_label(v):
            raise AnnotationError("bad label %r" % v)
    for k in d["comments"]:
        int(k, 16)
    for r in d["regions"]:
        if r.get("kind") not in KINDS or not isinstance(r.get("start"), int) or not isinstance(r.get("end"), int):
            raise AnnotationError("bad region %r" % (r,))


class _FileLock:
    def __init__(self, path):
        self.path = path
        self.fd = None

    def __enter__(self):
        try:
            import fcntl
        except ImportError:
            return self
        self.fd = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o644)
        fcntl.flock(self.fd, fcntl.LOCK_EX)
        return self

    def __exit__(self, *a):
        if self.fd is not None:
            os.close(self.fd)


def sha1(data):
    return hashlib.sha1(data).hexdigest()


def parse_profile_addresses(text):
    """Executed instruction addresses from Hatari's ``profile addresses`` listing."""
    out = set()
    for line in text.splitlines():
        m = re.match(r"\s*(?:\$|0x)?([0-9a-fA-F]{6,8})\s*:", line)
        if m:
            out.add(int(m.group(1), 16))
    return out


class Item:
    __slots__ = ("addr", "size", "kind", "insn", "why")

    def __init__(self, addr, size, kind, insn=None, why=""):
        self.addr, self.size, self.kind, self.insn, self.why = addr, size, kind, insn, why


class Disassembly:
    def __init__(self, mem, base, symbols=None, annotations=None, trace=(), entries=()):
        self.mem, self.base, self.end = bytes(mem), base, base + len(mem)
        self.symbols = dict(symbols or {})
        self.ann = annotations.load() if isinstance(annotations, Annotations) else (annotations or
                                                                                  {"labels": {}, "comments": {}, "regions": []})
        self.trace = set(trace)
        self.entries = [e for e in entries if self.base <= e < self.end]
        self._build()

    # -- classification ---------------------------------------------------
    def _decode(self, a):
        return m68k_dis.decode(self.mem, a - self.base, a)

    def _build(self):
        n = len(self.mem)
        owner = bytearray(n)        # 0 free, 1 manual, 2 trace, 3 static
        insns = {}
        regions = sorted(self.ann.get("regions", []), key=lambda r: r["start"])
        kinds = {}
        for r in regions:
            lo, hi = max(r["start"], self.base), min(r["end"], self.end)
            for a in range(lo, hi):
                owner[a - self.base] = 1
            if r["kind"] != "code":
                for a in range(lo, hi):
                    kinds[a] = r["kind"]
        self.region_kinds = kinds

        def place(a, level):
            off = a - self.base
            if not 0 <= off < n or a & 1 or a in insns:
                return None
            ins = self._decode(a)
            if ins is None or not ins.valid:
                return None
            if any(owner[off + i] and not (level == 1 and kinds.get(a + i) is None and owner[off + i] == 1)
                   for i in range(ins.size)):
                return None
            if level == 1 and any((a + i) in kinds for i in range(ins.size)):
                return None
            for i in range(ins.size):
                owner[off + i] = level
            insns[a] = ins
            return ins

        for r in regions:
            if r["kind"] == "code":
                a = r["start"]
                while a < min(r["end"], self.end):
                    ins = place(a, 1)
                    a += ins.size if ins else 2
        for a in sorted(self.trace):
            place(a, 2)
        queue = list(self.entries) + [t for i in insns.values() for t in self._targets(i)]
        seen = set()
        while queue:
            a = queue.pop()
            while a not in seen and self.base <= a < self.end:
                seen.add(a)
                ins = insns.get(a) or place(a, 3)
                if ins is None:
                    break
                queue.extend(t for t in self._targets(ins) if t not in seen)
                if ins.flow in ("bra", "jmp", "rts", "rte") or ins.mnem in ("illegal", "stop"):
                    break
                a = ins.end
        self.insns = insns
        # items: instructions and data runs, split where a region kind changes
        starts = sorted(insns)
        items, a = [], self.base
        split_at = {int(k, 16) for k in self.ann.get("labels", {})} | set(self.symbols) | set(self.entries)
        while a < self.end:
            if a in insns:
                ins = insns[a]
                items.append(Item(a, ins.size, "code", ins, {1: "manual", 2: "trace", 3: "static"}[owner[a - self.base]]))
                a = ins.end
                continue
            nxt = starts[bisect.bisect_right(starts, a)] if bisect.bisect_right(starts, a) < len(starts) else self.end
            kind = kinds.get(a, "data")
            step = {"word": 2, "long": 4}.get(kind, 1)
            e = a
            while e + step <= nxt and e - a < 16 and kinds.get(e, "data") == kind and (e == a or e not in split_at):
                e += step
            if e == a:                  # odd leftover for a word/long run
                kind, e = "byte", a + 1
            items.append(Item(a, e - a, kind, None, "manual" if a in kinds else "data"))
            a = e
        self.items = items
        self._item_addrs = [it.addr for it in items]
        self._labels()
        self._xrefs()

    def _targets(self, ins):
        t = []
        if ins.flow in ("bra", "bsr", "bcc", "dbcc", "jsr", "jmp") and ins.target is not None:
            t.append(ins.target)
        return t

    # -- names ---------------------------------------------------------------
    def _xrefs(self):
        self.refs = {}              # target -> [(from, kind)]
        self.dyn = []               # from addresses of register-indirect jumps
        for it in self.items:
            ins = it.insn
            if not ins:
                continue
            if ins.flow in ("jsr", "bsr") and ins.target is not None:
                self.refs.setdefault(ins.target, []).append((ins.addr, "jsr"))
            elif ins.flow in ("jmp",) and ins.target is not None:
                self.refs.setdefault(ins.target, []).append((ins.addr, "jmp"))
            elif ins.flow in ("bra", "bcc", "dbcc") and ins.target is not None:
                self.refs.setdefault(ins.target, []).append((ins.addr, "branch"))
            elif ins.flow in ("jsr", "jmp"):
                self.dyn.append(ins.addr)
            for kind, addr, size in ins.refs:
                if addr is not None:
                    if addr >= 0xFFFF0000:
                        addr &= 0xFFFFFF
                    self.refs.setdefault(addr, []).append((ins.addr, kind))
        for lst in self.refs.values():
            lst.sort()
        self._labels_final()

    def _labels(self):
        self.labels = {}
        for k, v in self.ann.get("labels", {}).items():
            self.labels[int(k, 16)] = v

    def _labels_final(self):
        names = dict(self.labels)
        for a, n in self.symbols.items():
            names.setdefault(a, n)
        for a in self.entries:
            names.setdefault(a, "L_%06x" % a)
        used = set(names.values())
        for t, lst in sorted(self.refs.items()):
            if self.base <= t < self.end:
                it = self.item_at(t)
                if it is not None and it.addr != t:
                    continue            # mid-item targets use NAME+offset
                if t not in names:
                    nm = "L_%06x" % t
                    names[t] = nm
        # first symbol/annotation wins on duplicate names: disambiguate others
        seen = {}
        for a in sorted(names):
            n = names[a]
            if n in seen and seen[n] != a:
                names[a] = "%s_%06x" % (n, a)
            seen[names[a]] = a
        starts = set(self._item_addrs)
        self.names = {a: n for a, n in names.items() if a in starts}
        self.external = {}      # referenced addresses outside the image with a builtin name
        for t in self.refs:
            if not self.base <= t < self.end and (t in BUILTIN):
                self.external[t] = BUILTIN[t]
        self.name_to_addr = {n: a for a, n in self.names.items()}
        self.name_to_addr.update({n: a for a, n in self.external.items()})
        self._name_addrs = sorted(self.names)

    def item_at(self, addr):
        i = bisect.bisect_right(self._item_addrs, addr) - 1
        if i < 0:
            return None
        it = self.items[i]
        return it if it.addr <= addr < it.addr + it.size else None

    def namer(self, addr):
        a = addr
        if a >= 0xFFFF0000:
            a &= 0xFFFFFF
        if a in self.names:
            return self.names[a]
        if self.base <= a < self.end:
            it = self.item_at(a)
            if it is not None and it.addr in self.names:
                return "%s+%d" % (self.names[it.addr], a - it.addr)
            return None
        return self.external.get(a) or BUILTIN.get(a)

    def name_of(self, addr):
        return self.names.get(addr) or BUILTIN.get(addr)

    # -- queries ---------------------------------------------------------------
    def row(self, it):
        a = it.addr
        raw = self.mem[a - self.base:a - self.base + it.size]
        if it.insn:
            text = it.insn.render(self.namer)
        else:
            text = self._data_text(it, raw)
        r = {"addr": a, "size": it.size, "bytes": raw.hex(), "kind": "code" if it.insn else it.kind,
             "source": it.why, "text": text, "label": self.names.get(a), "comment": self.ann["comments"].get("%x" % a)}
        if it.insn:
            r["flow"] = it.insn.flow
            r["target"] = it.insn.target
        r["xrefs"] = len(self._xrefs_to(it))
        return r

    def _data_text(self, it, raw):
        if it.kind == "word" and len(raw) % 2 == 0:
            return "dc.w " + ",".join("$%04x" % int.from_bytes(raw[i:i + 2], "big") for i in range(0, len(raw), 2))
        if it.kind == "long" and len(raw) % 4 == 0:
            return "dc.l " + ",".join("$%08x" % int.from_bytes(raw[i:i + 4], "big") for i in range(0, len(raw), 4))
        return "dc.b " + ",".join("$%02x" % b for b in raw)

    def rows(self, start, count):
        i = max(bisect.bisect_right(self._item_addrs, start) - 1, 0)
        return [self.row(it) for it in self.items[i:i + count]]

    def _xrefs_to(self, it):
        out = []
        lo = bisect.bisect_left(self._ref_keys(), it.addr)
        keys = self._ref_keys()
        while lo < len(keys) and keys[lo] < it.addr + it.size:
            t = keys[lo]
            out += [dict(frm=f, kind=k, offset=t - it.addr, target=t) for f, k in self.refs[t]]
            lo += 1
        return out

    def _ref_keys(self):
        if getattr(self, "_rk", None) is None:
            self._rk = sorted(self.refs)
        return self._rk

    def xrefs(self, addr):
        """Cross-references to the item containing addr: kind is jsr jmp
        branch read write rmw ref; ``offset`` is non-zero when the target is
        inside an instruction/data item rather than at its start."""
        it = self.item_at(addr)
        if it is None:
            return {"addr": addr, "xrefs": [], "dyn": []}
        xs = self._xrefs_to(it)
        return {"addr": it.addr, "xrefs": [{"from": x["frm"], "kind": x["kind"], "offset": x["offset"]} for x in xs]}

    def dynamic_sites(self):
        """Addresses of jsr/jmp through a register or memory: targets unknown statically."""
        return list(self.dyn)

    def coverage(self):
        code = sum(it.size for it in self.items if it.insn)
        return {"size": len(self.mem), "code_bytes": code, "data_bytes": len(self.mem) - code,
                "instructions": len(self.insns), "trace_addresses": len(self.trace),
                "by_source": {s: sum(it.size for it in self.items if it.insn and it.why == s)
                              for s in ("manual", "trace", "static")}}

    # -- export ----------------------------------------------------------------
    def export_asm(self, stats=None):
        """Assembler source that reassembles (m68k_asm, ``org``) to exactly the image."""
        labels = {n: a for n, a in self.name_to_addr.items()}
        out = ["; ST DevBench disassembly export: assemble with m68k_asm (org + label syntax)",
               "; base $%08x, %d bytes, sha1 %s" % (self.base, len(self.mem), sha1(self.mem)),
               ]
        for a, n in sorted(self.external.items()):
            out.append("%s = $%08x" % (n, a))
        out.append("        org $%08x" % self.base)
        exact = fallback = 0
        for it in self.items:
            a = it.addr
            if a in self.names:
                out.append("%s:" % self.names[a])
            raw = self.mem[a - self.base:a - self.base + it.size]
            cm = self.ann["comments"].get("%x" % a)
            tail = "    ; " + cm.replace("\n", " ") if cm else ""
            if it.insn:
                text = it.insn.render(self.namer)
                ok = False
                try:
                    ok = m68k_asm.encode_insn(text, a, labels) == raw
                except m68k_asm.AsmError:
                    pass
                if ok:
                    exact += 1
                    out.append("        %s%s" % (text, tail))
                else:
                    fallback += 1
                    out.append("        dc.w %s    ; %s%s" % (
                        ",".join("$%04x" % int.from_bytes(raw[i:i + 2], "big") for i in range(0, len(raw), 2)), text, tail))
            else:
                out.append("        %s%s" % (self._data_text(it, raw), tail))
        if stats is not None:
            stats.update(exact=exact, fallback=fallback)
        return "\n".join(out) + "\n"


def roundtrip(disassembly):
    """Export, assemble, compare: returns (ok, exported text)."""
    text = disassembly.export_asm()
    img, _ = m68k_asm.assemble(text)
    return img == disassembly.mem, text
