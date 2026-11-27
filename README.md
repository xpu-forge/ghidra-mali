<!-- Copyright 2026 Christopher Wright; SPDX-License-Identifier: AGPL-3.0-or-later -->
# ghidra-mali

A Ghidra processor module for disassembling ARM Mali GPU shader binaries
(Midgard, Bifrost, Valhall, and 5th-Gen / Immortalis).

**Status:** Valhall decodes the real 64-bit encoding; Bifrost and Gen5 are
mnemonic-level and UNVALIDATED; Midgard is a scaffold. The Mali ISA is
proprietary across every shipping generation. Public knowledge comes
almost entirely from the **Panfrost** and **Panthor** reverse-engineering
projects (Mesa / Linux DRM) and writeups by Alyssa Rosenzweig and the
rest of the Panfrost team.

- **Valhall** — `mali_valhall.sinc` is a generated grammar (see
  `scripts/gen_valhall_sleigh.py`) of 250 constructors over the real
  64-bit little-endian encoding, including operands, modifiers, staging
  registers and flow-control suffixes. Its p-code is a placeholder
  pcodeop (`MaliVecOp()` or `MaliMessage()`), so there are no data-flow
  semantics and branches do not create flow edges.
  `tests/test_valhall_corpus.py` gates it against Mesa's Valhall
  assembler test corpus (245 cases; base mnemonic and full operand
  string must each match on at least 80%; a run against Ghidra 12.0.4
  and Mesa commit `17f1a2c18459` matched 245/245 on both). Later Mesa
  revisions add cases that have not been run here. The corpus is not
  shipped here; the test needs `MESA_DIR` (see DEVELOPMENT.md).
- **Bifrost** — about 170 constructors (FMA slot, ADD slot, memory,
  branch) with mnemonics from Mesa's `bi_opcodes.h.in`, decoded through
  a synthetic 32-bit token. The bit layout is **not** the on-the-wire
  78-bit tuple stripe, so it will not decode real Bifrost shaders — see
  `docs/ENCODING.md`.
- **Gen5 / Immortalis** — inherits the Valhall grammar and adds 19
  SPECULATIVE extension constructors (ray tracing, matrix
  multiply-accumulate, variable-rate shading, deferred vertex shading,
  extended register file).
- **Midgard** — no Midgard-specific constructors yet.

| Generation | Example products                          | Variant ID            | Status                                   |
|------------|-------------------------------------------|-----------------------|------------------------------------------|
| Midgard    | Mali-T6xx/T7xx/T8xx                       | `Mali:LE:64:Midgard`  | Skeleton                                 |
| Bifrost    | Mali-G31/G51/G52/G71/G72/G76              | `Mali:LE:64:Bifrost`  | Mnemonics only, synthetic layout (UNVALIDATED) |
| Valhall    | Mali-G57/G68/G77/G78/G610/G715            | `Mali:LE:64:Valhall`  | Real 64-bit encoding, corpus-checked     |
| 5th Gen    | Immortalis-G715/G720/G925 (ARMv9 GPU IP)  | `Mali:LE:64:Gen5`     | Valhall + SPECULATIVE extensions         |

Utgard-era parts (Mali-200/300/400/450) are out of scope — they are a
different architectural family and are covered by the **lima** driver
rather than Panfrost. A separate variant could be added later if there
is demand.

## What's here

```
ghidra-mali/
├── data/languages/              # SLEIGH module
│   ├── mali.ldefs               # variant registry
│   ├── mali.pspec               # processor spec
│   ├── mali.cspec               # compiler spec (placeholder ABI)
│   ├── mali_base.sinc           # shared address spaces, registers, pcodeops, macros
│   ├── mali_clause.sinc         # Bifrost clause structure (documentation + pcodeops)
│   ├── mali_alu.sinc            # Bifrost FMA-slot ALU constructors
│   ├── mali_add.sinc            # Bifrost ADD-slot ALU / special / atomic / convert
│   ├── mali_flow.sinc           # Bifrost BRANCH family + JUMP
│   ├── mali_memory.sinc         # LOAD / STORE / tile / varying / attribute
│   ├── mali_valhall.sinc        # Valhall 64-bit grammar (generated)
│   ├── mali_gen5.sinc           # SPECULATIVE Gen5 / Immortalis extensions
│   ├── mali_vector.sinc         # placeholder
│   ├── mali_misc.sinc           # unk_bundle catch-all
│   ├── mali_midgard.slaspec     # per-gen entry points
│   ├── mali_bifrost.slaspec
│   ├── mali_valhall.slaspec
│   └── mali_gen5.slaspec
├── src/main/java/mali/
│   └── MaliAnalyzer.java        # post-disassembly analyzer (skeleton)
├── docs/                        # ENCODING.md, opcodes.csv, GAP_AUDIT.md, RISK_ASSESSMENT.md, ...
├── scripts/                     # gen_valhall_sleigh.py, ValhallCorpusCheck.java, DumpUnknown.java, ...
├── tests/                       # pytest: SLEIGH compile, constructor coverage, Valhall corpus
├── PLAN.md                      # milestone roadmap
└── build.gradle, ghidra.gradle, settings.gradle, extension.properties
```

There is no format-aware loader; import shader code as a raw binary and
pick the `Mali:LE:64:*` language.

## Why this is hard

Mali shader cores are not documented at the ISA level by ARM. Each
generation is a meaningfully different architecture:

- **Midgard** (Mali-T6xx through T8xx) — VLIW-ish shader core with
  add/multiply/load-store/texture pipes per word. RE'd in the
  `panfrost-midgard` compiler under Mesa.
- **Bifrost** (G3x/G5x/G7x) — clause-based scalar architecture; shader
  programs are organized into fixed-format clauses each holding several
  tuples of FMA + ADD operations. RE'd in `src/panfrost/bifrost` (Mesa).
- **Valhall** (G57 / G77 / G78 / G610 / G715) — flat, warp-style scalar
  ISA. ARM dropped the clause structure here. RE'd in
  `src/panfrost/valhall` (Mesa) and is the active focus of Panfrost
  work.
- **5th Gen / Immortalis** (G715/G720/G925) — ARMv9-era GPU IP, ray
  tracing units, deferred vertex shading; appears to evolve Valhall
  rather than start fresh, but the details remain to be confirmed
  against Panthor and any future Panfrost expansion.

There is no public ABI document, no public ELF machine code for Mali
shader objects, and no public assembler reference. Anything in the
SLEIGH specs here that is not directly traceable to Panfrost source
code should be assumed to be a placeholder.

Public information sources we can mine:

- **Panfrost** — Mesa driver and shader compilers for Midgard, Bifrost,
  and Valhall: `src/panfrost/{midgard,bifrost,valhall}` in
  <https://gitlab.freedesktop.org/mesa/mesa>.
- **Panthor** — newer Linux DRM kernel driver for Valhall and 5th-Gen
  Mali (CSF-based command stream frontends).
- Alyssa Rosenzweig's writeups on Panfrost (e.g. the Bifrost and
  Valhall ISA blog posts) — by far the most thorough public material on
  Mali shader encoding.
- ARM public product briefs — architectural-level (warp width, FP
  formats supported, ray tracing acceleration claims) but not ISA.
- The **lima** project (Utgard) — out of scope here, but the same
  reverse-engineering methodology.

## Building

Requires Java 21+ and Gradle 8.5+.

```bash
export GHIDRA_INSTALL_DIR=/path/to/ghidra_12.0.4_PUBLIC
gradle buildExtension
```

This produces `dist/ghidra_<version>_ghidra-mali.zip`. Install via
**File → Install Extensions** in Ghidra.

### Verify SLEIGH compilation

```bash
$GHIDRA_INSTALL_DIR/support/sleigh -a data/languages
```

This should report "4 languages successfully compiled".

### Iteration playbook

```
1. Find unknown bytes: run the reference disassembler on the same bytes
   (Mesa `bifrost_disasm` for Bifrost; `pandecode` / `panwrap` for
   shader-binary extraction).
2. Match encoding from docs/opcodes.csv and docs/ENCODING.md.
3. Add a constructor to the appropriate topic .sinc file.
4. Update docs/opcodes.csv (and demote the source key away from
   UNVALIDATED- once bit layout is confirmed).
5. Recompile: $GHIDRA_INSTALL_DIR/support/sleigh -a data/languages
6. Run DumpUnknown.java headless to confirm the UNKNOWN count dropped.
7. Add a regression test for the binary under tests/.
```

## How to contribute a generation

1. Recover encoding evidence from Panfrost / Panthor source (the
   compiler backends are the most direct ISA reference) and from
   captured shader binaries.
2. Extend `mali_base.sinc` with shared opcodes/operands you observe
   (texture sampling, blend, varying interpolation, etc.).
3. Replace the `unk_bundle` placeholder in the relevant per-generation
   `mali_*.slaspec` with real instruction constructors. Bifrost is
   clause-organized; Midgard is bundle-organized; Valhall is flat
   scalar — they will diverge significantly.
4. Update `MaliAnalyzer.java` to add annotation passes (clause
   boundaries on Bifrost, message/wait pairings on Valhall, texture
   descriptor parsing, etc.).
5. Add SLEIGH-compile tests under `tests/`.

## Related repositories

- [ghidra-cuda](https://github.com/xpu-forge/ghidra-cuda) — NVIDIA SASS
- [ghidra-amdgpu](https://github.com/xpu-forge/ghidra-amdgpu) — AMD RDNA/CDNA
- [ghidra-intelgpu](https://github.com/xpu-forge/ghidra-intelgpu) — Intel Gen9–Xe2
- [ghidra-applegpu](https://github.com/xpu-forge/ghidra-applegpu) — Apple AGX
- [ghidra-tpu](https://github.com/xpu-forge/ghidra-tpu) — Google TPU

## Licence

AGPL-3.0-or-later. Copyright (c) 2026 Christopher Wright.

Free for academic, personal, and open-source use: use it, modify it, and
redistribute it, provided you release your changes under the same licence.
This includes running it as a network service — the AGPL's section 13 applies.

If you cannot or do not wish to comply with the AGPL — for example, to use
this module inside a proprietary product — a separate commercial licence is
available. Contact the copyright holder at cwright7101@gmail.com or via
https://github.com/cwright7101.

Contributions are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). Note that
contributors are asked to grant an additional licensing right so that the
commercial option above can continue to be offered.
