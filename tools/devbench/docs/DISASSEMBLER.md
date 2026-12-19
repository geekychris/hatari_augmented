# The DevBench disassembler

`/disasm` (and `/api/disasm/*`, and the `disasm_*` MCP tools) show a program
or any memory range as a 68000 listing: labels, a code/data split, cross
references, your own names and comments, and an **export to assembler source
that assembles back to byte-identical bytes**.

It ports the c64_dev design (code/data split from an execution trace, saved
annotations, byte-exact export) to the 68000. Everything is host side, stdlib
Python; Hatari is only asked for memory and the profiler's executed addresses
through the [agent API](../../../doc/agent-api.md).

## Using it

* **Source.** `src=prg` is the PRG of the game started from the DevBench (or one
  uploaded with the page's file chooser / `POST /api/disasm/upload?name=X`, loaded
  at `$10000` when Hatari isn't asked for its TEXT address). `src=mem&base=…&len=…`
  reads live memory (even base, at most 4 MB, and never across `$ff0000`: I/O
  reads have side effects).
* **Listing.** One row per instruction or data run: address, bytes, label,
  text, comment, xref count. Branch/call targets are links. Click a row for its
  cross references: `jsr`, `jmp`, `branch` (bra/bcc/dbcc), `read`, `write`,
  `rmw`, `ref` (lea/pea/pc-relative); a reference into the middle of an
  instruction is shown on that instruction with its `offset`. Register-indirect
  jumps are counted as `dynamic_sites`.
* **Annotations.** *Label…* and *Comment…* on the selected row; *Mark region…*
  forces a range to `code`, `data`, `byte`, `word`, `long` or `string` (or back
  to `auto`).
* **Coverage.** *Capture coverage* runs Hatari's `profile addresses` and treats
  every executed address as code. Play the game first (`profile on` is sent by
  `action: start`), so jump-table targets and self-modified code are found.
* **Export.** *Export .s* downloads the listing as source. Names for ST
  hardware and system variables used by the code are declared as equates at the top.

## How code and data are told apart

Strongest first: **manual** region > **trace** (executed addresses) > **static**
(recursive descent from the program start, every text symbol and every
flow target found in code; stops at `rts`/`rte`/`bra`/`jmp`/`illegal`/`stop` and
at anything that does not decode) > **data**. Instructions never overlap.

Names, strongest first: your **annotation** > the PRG's **symbol** > built-in
**ST name** (`palette0`, `mfp_iera`, `_hz_200`, `_v_bas_ad`…) > `L_xxxxxx` for
addresses that are referenced.

## Instruction coverage

The 68000 integer instruction set, plus a first slice of the 68020/030/060
integer set for display (Falcon code): scaled index registers (`0(a0,d1.w*4)`),
full-format indexed EAs with base/outer displacement, memory indirect and
suppressed base/index (`([$40008,a0])`, `($100008,a0,d2.l*4)`), `bra/bsr/bcc.l`,
`link.l`, `extb.l` and `rtd`. These are flagged `Insn.v020`, take part in code
tracing and cross references, but the in-tree assembler does not encode them, so
**export emits them as `dc.w` with the instruction as a comment** (the
round trip stays byte-exact). Bitfields, `cas`, `pack`, 32-bit `mul/div`,
`movec`, FPU, MMU, line-A, line-F and illegal opcodes, and anything cut off at
the end of the buffer, are still shown as `dc.w` (or `dc.b`) data and never
crash the walk. Not verified against a real 68030/060 binary or the GNU
assembler's syntax for these forms (no toolchain in the development
environment).

Syntax is Motorola with explicit forms, so that sizes never depend on label
values: `bra.s`/`bra.w`, `$1234.w`/`$00001234.l`, `d16(pc)`, `d8(a0,d1.w)`,
`movem.l d0-d3/a0,-(a7)`, `lsl.w #2,d0`, `lsl.w (a0)`, `moveq #-1,d0`.
Branch targets and absolute addresses print as labels (`L_001010`,
`count+2`) when named.

## Byte-exact export

`export_asm` re-encodes **every instruction** with the in-tree assembler
(`m68k_asm.py`) when it exports, and emits `dc.w` (with the instruction as a
comment) for any that does not come back identical. The result therefore
always reassembles to the original image; `test_m68k_roundtrip.py` checks that
on a fixture program and on random images with everything traced, and sweeps
**all 65 536 opcodes** against two sets of extension words (68020-only
forms are counted separately; a ratchet,
`RATCHET_EXACT`, keeps the exact-instruction count from ever dropping). The
decoder declines (data) encodings the assembler would write differently, e.g. a
byte immediate with a non-zero high byte.

`m68k_asm.assemble(text)` supports `org`, `label:`, `name = expr`,
`dc.b/w/l` and exactly the instruction syntax above. Spike result: the
cross toolchain (`m68k-atari-mintelf-as`) could not be fetched in the
environment this was written in, so **the export's compatibility with the GNU
assembler's Motorola mode is not verified here**: operand forms were chosen to
be what gas accepts (`d16(an)`, `(an)+`, `$hex`, `.w`/`.l` suffixes, `bra.s`),
but treat a failure of `as` on an export as a bug in this document's claim, and
use `m68k_asm` (always consistent with the export) for round trips.

## Annotation file

`disasm.json` v1, one per image, in `$DEVBENCH_STATE` (default `~/.st-devbench`,
named `<program>.disasm.json`):

```json
{"version": 1, "image_sha1": "…", "base": 65536,
 "labels": {"10a40": "update_sprites"}, "comments": {"10a40": "per frame"},
 "regions": [{"start": 70000, "end": 70040, "kind": "string"}]}
```

Keys are written sorted; unknown keys are kept; writes are atomic (temp file
+ `os.replace`) and serialised with a lock file across threads and processes. A
file with `version` > 1 is read only (HTTP 409 on write). A changed
`image_sha1` (you rebuilt the program) only produces a warning in the listing.
Label names: letters, digits, `_ . $`, not a register name (`d0`, `a3`, `sp`,
`pc`, `sr`…).

## REST

| | |
|---|---|
| `GET /api/disasm/range?addr=&count=` | `{rows: [{addr,size,bytes,kind,source,text,label,comment,flow,target,xrefs}], base, end, warning, read_only, sha1}` |
| `GET /api/disasm/xrefs?addr=` | `{addr, name, xrefs: [{from, kind, offset}]}` |
| `POST /api/disasm/annotate` | `{addr, label?, comment?}` or `{region: {start, end, kind}}` |
| `GET /api/disasm/export` | assembler source (text/plain) |
| `POST /api/disasm/coverage` | `{action: start\|capture\|clear\|status}` |
| `POST /api/disasm/upload?name=X` | raw PRG bytes |

All take `src=prg|mem` (+ `base`, `len` for `mem`). Errors: 400 bad input, 404
nothing to show, 409 read-only annotations, 502 Hatari not answering.
