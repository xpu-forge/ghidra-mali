# ghidra-mali implementation plan

## Status

This section records the state at the end of Phase 5. Since then the
Valhall grammar has been replaced by a generated grammar over the real
64-bit encoding and Gen5 extensions have been added; see README.md for
the current state.

Phase 5 M3 complete ("Phase 5 M3 (redesign): Bifrost
ADD slot + memory with pointer-extension idiom"). All four Mali
variants — Midgard, Bifrost, Valhall, Gen5 (Immortalis / 5th-Gen) —
compile cleanly: `sleigh -a data/languages` reports
"4 languages successfully compiled" with zero errors. The pytest
harness (`python3 -m pytest tests/ -q`) reports 3/3 passing.

Bifrost now exposes ≈170 constructors split across:
  - `mali_alu.sinc` (~70 FMA-slot, M2)
  - `mali_add.sinc` (~59 ADD-slot ALU + special + atomic + convert, M3)
  - `mali_memory.sinc` (~21 LOAD/STORE/tile/varying/attr, M3)
  - `mali_flow.sinc` (~17 BRANCH family + JUMP, M1 + M3 extensions)

M3 adopted the **SLEIGH-macro pointer-extension idiom** (Option B, rather
than an inline temp in every constructor). The `global` address space is 8 bytes wide; Mali GPRs
are 4 bytes; the macros in `mali_base.sinc` (`LoadGlobal{1,2,4,8}` /
`StoreGlobal{1,2,4,8}` / `LoadTile4` / `StoreTile4` /
`AtomicCmpXchg4` / `AtomicAdd4`) materialise an 8-byte temp via
`zext(base)` before each dereference, satisfying SLEIGH's pointer-size
check without polluting every constructor body with the same boilerplate.

The synthetic 32-bit `instr32_alu` token (hoisted from `mali_alu.sinc`
into `mali_base.sinc` during M3 so that placeholder variants can
include `mali_memory.sinc` independently) is *still not* the
on-the-wire 78-bit Bifrost tuple — real bit-stripe unpacking with a
clause-state context register is M4 / M5 work, gated on a captured
shader corpus. Midgard, Valhall, and Gen5 remain at `unk_bundle`
placeholders.

## Production target

Full **Bifrost** opcode coverage as published in Mesa's Panfrost
compiler tree. Mesa relocated the Panfrost compiler sources during the
recent monorepo cleanup; the canonical paths are now:

- `src/panfrost/compiler/bifrost/` — Bifrost compiler + ISA tables
- `src/panfrost/compiler/midgard/` — Midgard compiler
- `src/panfrost/compiler/valhall/` — Valhall compiler

Earlier revisions of this PLAN and the inline `.sinc` comments
referenced the legacy `src/panfrost/{bifrost,midgard,valhall}/` paths.
All new citations in this PLAN use the corrected
`src/panfrost/compiler/...` layout. Stale `.sinc` headers will be
updated opportunistically during M3 edits — they are commentary only
and do not affect compilation.

"Production" for Bifrost means every opcode row in
`src/panfrost/compiler/bifrost/ISA.xml` with `unit="FMA"`, `unit="ADD"`,
or `unit="*"` (both-slot) is mapped to a SLEIGH constructor with
semantics, plus the clause / tuple / message-passing scaffold modelled
in SLEIGH context registers.

**Midgard, Valhall, and Gen5 / Immortalis** stay best-effort RE
scaffolds — `.slaspec` files compile, BRANCH-equivalents are stubbed,
but full opcode coverage is gated on public RE catching up (M4 / M5).

## Production criteria

Each Bifrost milestone's constructors must satisfy ALL of the following
before the milestone is marked complete:

1. **Encoding citation**: every constructor block carries an inline
   comment naming the Mesa source — either
   `src/panfrost/compiler/bifrost/ISA.xml:<opname>` for opcode rows or
   `src/panfrost/compiler/bifrost/disassemble.c:<func>` for slot-decode
   logic.
2. **SLEIGH compile**: `sleigh -a data/languages` emits
   `4 languages successfully compiled` with zero errors. Warnings on
   unused sub-tables and placeholder constructors are tolerated until
   M3 wires up the real bit-stripe.
3. **CSV synchronization**: every new mnemonic appears in
   `docs/opcodes.csv` with `opcode_hex,opcode_dec,mnemonic,category,
   operands,description,source` populated and an
   `UNVALIDATED-MesaBifrost-<source>` tag in the `source` column until
   the M3 ground-truth pass clears it.
4. **Test coverage**: `python3 -m pytest tests/ -v` passes once a test
   suite lands (no harness yet; first tests arrive with M3 alongside
   the corpus).
5. **Semantics**: integer / shift / float arithmetic uses real SLEIGH
   operators (`+`, `-`, `*`, `<<`, `>>`, `s>>`, `&`, `|`, `^`, `f+`,
   `f*`, `f==`). Operations that need bit-stripe state (predicate
   modifiers, abs/neg, lane-scale, funnel-shift second source) are
   stubbed with a `TODO(M3)` comment and an identity-copy semantic.
6. **Slot gating**: FMA-unit-only opcodes stay in `mali_alu.sinc` with
   the `0x00..0x7F` synthetic prefix; ADD-unit / memory opcodes land in
   M3's `mali_add.sinc` under `0x80..0xFF` so the two slots do not
   collide in the synthetic token space.

## Reference oracle

- **Primary disassembler**: Mesa's `bifrost_disasm` standalone, built
  from `src/panfrost/compiler/bifrost/` after a full Mesa configure
  (`meson setup build -Dgallium-drivers=panfrost`). The build pulls in
  most of Mesa's NIR / util layers and is heavy; documented here for
  RE work but **not** required for CI or for a local checkout to
  produce a valid `.sla`.
- **Encoding source-of-truth**:
  - `src/panfrost/compiler/bifrost/ISA.xml` — opcode + operand schema
  - `src/panfrost/compiler/bifrost/disassemble.c` — slot + clause decode
  - `src/panfrost/compiler/bifrost/bi_opcodes.h.py` — generated enum
  - `src/panfrost/compiler/bifrost/bifrost.h` — clause / tuple structs
- **Background prose**: Alyssa Rosenzweig, "The Bifrost shader
  architecture" — explains the clause / tuple / message-passing model
  that the bit-stripe decoder must reproduce.
- **Test corpus location**: `tests/corpus/` — currently empty.
  Populate from shader binaries captured via `panwrap` / `pandecode`
  against a real Mali-G7x / G610 device, with `bifrost_disasm` output
  as ground truth (M3 deliverable).

## Milestones

### M1 — Bifrost clause + scalar slot subset (UNVALIDATED)  COMPLETE

- **Family**: 9 scalar constructors (NOP, MOV/IMOV i32, ADD/SUB/MUL
  i32, BRANCH uncond/zero/nzero) in `mali_alu.sinc` and
  `mali_flow.sinc`.
- **Sources**: `src/panfrost/compiler/bifrost/bi_opcodes.h.py`,
  `ISA.xml`.
- **Validated against**: nothing — real 78-bit tuple bit layout is
  speculative, mnemonics are faithful to Mesa.
- **Acceptance**: 4 languages compile clean. Held.

### M2 — Bifrost FMA slot expanded coverage  COMPLETE

- **Family**: ≈70 FMA-unit constructors covering MOV/IMOV/FABSNEG,
  full integer arithmetic (IADD/ISUB/IMUL/IADDC/ISUBB/IMULD/IDP.v4i8
  in i32, v2i16, v4i8), float arithmetic
  (FADD/FMUL/FMA with `_LSCALE` / `_RSCALE` / `_SLICE` / `_CSLICE`
  variants in f32 and v2f16), compound shift+logical
  (LSHIFT/RSHIFT × AND/OR/XOR), shifts and rotates
  (ARSHIFT, LSHIFT/RSHIFT/ARSHIFT_DOUBLE, LROT/RROT_DOUBLE,
  FLSHIFT/FRSHIFT_DOUBLE), bit ops (BITREV, CLZ in u32/v2u16/v4u8,
  POPCOUNT), float compares + selects + clamps
  (FCMP / FCMP_AND / FCMP_OR, CSEL in 6 type variants, FCLAMP, FROUND),
  and width conversions (F16↔F32, S8/S16→S32, U8/U16→U32, FREXPE,
  FREXPM, QUIET).
- **Sources**: `src/panfrost/compiler/bifrost/ISA.xml` (FMA mnemonics),
  `src/panfrost/compiler/bifrost/disassemble.c` (slot layout),
  `src/panfrost/compiler/bifrost/bi_opcodes.h.py` (enum).
- **Encoding pattern**: opcode space partitioned into 8 groups of 16
  in the synthetic 32-bit `instr32_alu` token
  (0x00 NOP, 0x10 move, 0x20 int, 0x30 float, 0x40 compound,
  0x50 shift, 0x60 cmp/sel, 0x70 convert; 0x80+ reserved for M3 ADD).
- **Validated against**: nothing — bit layout still synthetic.
- **Acceptance**: 4 languages compile clean; CSV synchronized
  (81 rows).

### M3 — Bifrost ADD slot + memory ops  COMPLETE

- **Family** (97 new constructors total):
  - ADD-slot ALU: FADD/FMUL ADD-slot duals, FADD_RSCALE, FMAX/FMIN
    (f32, v2f16), FCMP, FROUND, math-unit ops (FRCP, FRSQ, FEXP,
    FLOGD, FLOG_TABLE, FPCLASS), CLPER / CLPER_OLD / CUBEFACE2.
  - Specials: NOP_ADD, BARRIER, ATEST, DISCARD.f32, DOORBELL,
    EUREKA, BLEND, BRANCH_DIVERG, BRANCH_NO_DIVERG.
  - Atomic family: ACMPXCHG / ACMPSTORE / AXCHG (i32, i64),
    ATOM_CX, ATOM_C{,1,_RETURN,1_RETURN} (i32, i64),
    ATOM_POST (i32, i64), ATOM_PRE.i64.
  - Conversions (ADD-slot): F16_TO_F32, V2F32_TO_V2F16,
    F16_TO_S32/U32, F32_TO_S32/U32, CUBE_SSEL/TSEL.
  - Memory: LOAD/STORE in i8/i16/i32/i64/i96/i128/i24/i48 widths
    against `global`; LD_TILE / ST_TILE against `tile_local`;
    LD_VAR / LD_VAR_FLAT / LD_ATTR varying + attribute fetches.
  - Flow: BRANCH.{eq,ne,lt,le,gt,ge,ult,uge,feq,fne,flt,fle},
    JUMP, JUMP_EX.
- **Design choice**: Option B (SLEIGH macros). Pointer-extension
  macros in `mali_base.sinc` keep the `zext(base)` boilerplate out
  of every constructor body; the same idiom expands cleanly to
  atomic compare-exchange and atomic add helpers.
- **Sources** (Mesa, corrected paths):
  - `src/panfrost/compiler/bifrost/bifrost/ISA.xml` — ADD-unit rows
    (`unit="add"` and `unit="*"`)
  - `src/panfrost/compiler/bifrost/bifrost/disassemble.c:bi_disasm_add`
- **Acceptance**: 4/4 languages compile clean; 3/3 pytests pass;
  CSV synchronized (174 rows total).
- **Deferred to M4 / M5**: real bit-stripe unpacking (clause-state
  context register), GPR-pair modelling for i64/i96/i128 staging,
  cmpf-modifier extraction for FCMP family, atomic op real
  compare-and-swap semantics.

### M4 — Valhall flat scalar warp ISA  (post-Bifrost)

- **Family**: Valhall is a flat scalar ISA — no clauses, no tuples —
  with a much larger opcode surface than Bifrost (~80 mnemonic
  families). Wait-counter / message-slot pairing is the main
  architectural twist.
- **Estimated constructors**: ~120 across `mali_valhall.slaspec`'s
  ALU / memory / flow / message-passing fragments.
- **Sources** (Mesa, corrected paths):
  - `src/panfrost/compiler/valhall/valhall.xml` — opcode + operand
    schema (Valhall's analogue of Bifrost's `ISA.xml`)
  - `src/panfrost/compiler/valhall/disassemble.py` — reference
    disassembler (Python; trivially portable to a Ghidra analyzer if
    needed for M5 diff)
  - `src/panfrost/compiler/valhall/va_compiler.h` — wait-counter
    + message-slot definitions
- **Test corpus needed**: shader binaries from a Mali-G7x / G610 /
  Immortalis-G715 device.
- **Acceptance criteria**: 4 languages still compile clean;
  `mali_valhall.slaspec` disassembles a captured shader to within 95%
  mnemonic agreement with `valhall_disasm.py`.
- **Blockers**: hardware access; wait-counter modeling needs analyzer
  support, not just SLEIGH (defer the dataflow part to M5).

### M5 — Midgard + Gen5 + decompile-correct  (stretch)

- **Family**: Midgard VLIW bundles (~30 constructors across the
  add / mul / ld-st / tex / branch pipes) and the small public surface
  of 5th-Gen / Immortalis ray-tracing + DVS opcodes.
- **Sources** (Mesa, corrected paths):
  - `src/panfrost/compiler/midgard/` — Midgard compiler + ISA
  - `src/panfrost/compiler/midgard/disassemble.c`
  - For Gen5 / Immortalis: whatever Panfrost / Panthor upstream
    exposes by the time M5 starts; today there is no public RE
    coverage of the ray-tracing units beyond the Valhall superset.
- **Estimated total constructors across all 4 generations**: ~290.
- **Acceptance criteria**: Midgard `.slaspec` disassembles a captured
  T7xx / T8xx shader; Gen5 `.slaspec` accepts known Valhall-superset
  encodings without rejecting any. Decompile-correct semantics
  (clean SSA, no dropped lanes) on Bifrost FMA + ADD.
- **Blockers**: SLEIGH's one-mnemonic-per-address model maps awkwardly
  onto Midgard VLIW (likely modeled as one constructor per bundle
  with sub-table operands per pipe); Gen5 RT/DVS opcodes have no
  public RE today and the milestone depends on Panfrost / Panthor
  catching up.

## Notes

- **Mesa path migration**: as of the recent Panfrost monorepo
  reshuffle, all compiler sources live under
  `src/panfrost/compiler/<gen>/` rather than the legacy
  `src/panfrost/<gen>/` paths. References elsewhere in the repo
  (inline `.sinc` headers, `docs/REFERENCES.md`) will be updated
  opportunistically during M3 edits.
- SLEIGH content follows the Mesa ISA tables.
- **Variants compile target**: 4/4 (Midgard, Bifrost, Valhall, Gen5).
  Bifrost is the only generation with non-placeholder opcode coverage
  through M5; the other three stay as RE scaffolds.
