# Mali Coverage Gap Audit

Snapshot taken at the close of Phase 6 (Valhall + Gen5 constructor
rollout). This document tracks how much of each Mali generation's
publicly-known instruction surface is currently exposed by SLEIGH
constructors in `data/languages/`, and what the highest-value
remaining gaps are.

## Constructor counts (per variant)

| Variant   | .sinc files                                            | Constructor count |
|-----------|--------------------------------------------------------|-------------------|
| Midgard   | base + memory + vector + misc                          | 0 real + unk_bundle (catch-all) |
| Bifrost   | base + clause + alu + flow + add + memory + vector + misc | ~110 (FMA + ADD + memory) |
| Valhall   | base + memory + valhall + vector + misc                | 169 (Phase 6)     |
| Gen5      | base + memory + valhall + gen5 + vector + misc         | 169 inherited + 22 Gen5 extensions = 191 |

Counts are `grep -c '^:[A-Z]'` of the relevant .sinc files; the misc
`unk_bundle` catch-all is not counted.

## Per-variant gap notes

### Midgard

- **Status**: scaffold only. M1 deliberately deferred Midgard because
  the Bifrost / Valhall RE pipeline gives broader near-term coverage
  per shipping silicon volume.
- **Top gap**: ~150 mnemonics across the add / mul / ld-st / branch
  / tex pipes (see Mesa `src/panfrost/compiler/midgard/midgard.h` and
  `disassemble.c`). Bundle-level decoding (~128-bit VLIW-ish bundles
  with parallel pipes) needs a per-pipe token rather than the
  single-token approach used for Bifrost / Valhall.

### Bifrost

- **Status**: M3 — FMA slot, ADD slot, memory family, branch family.
- **Top gaps**:
  - Real 78-bit tuple stripe unpacking (M4 / M5 work, gated on a
    captured shader corpus + clause-state context register).
  - Texture-unit message family (`TEXC`, `TEXC_DUAL`, etc. — Mesa
    `BI_OPCODE_TEXC*` rows). Currently absent.
  - FAU (Fast Access Uniform) constant-slot accesses. Currently
    inlined as plain registers.
  - Per-lane f16 vector semantics (currently coarse scalar approx).

### Valhall (Phase 6)

- **Status**: 169 canonical Mesa mnemonics decoded through the shared
  synthetic 32-bit `instr32_alu` token. Coverage spans MOV, IADD/ISUB
  (signed/unsigned + 64-bit), IMUL, IABS, HADD, FADD/FMUL/FMA, FMAX/
  FMIN, LDEXP, ICMP_*, CSEL, MUX, shifts + bitwise, math-unit table
  ops, every type conversion in Mesa ISA.xml, BRANCHZ + BRANCHZI,
  varying / attribute / texture (LD_VAR*, LD_ATTR*, LD_TILE, LD_TEX*,
  TEX_*, VAR_TEX_*), special / control (BARRIER, ATEST, BLEND,
  DISCARD, ZS_EMIT, WMASK, ST_CVT, CUBE_*, LEA_*, SEG_ADD, SHADDX),
  atomics, and divergence helpers (CLPER, IDPADD).
- **Top gaps**:
  - **Real 64-bit on-the-wire format**: Valhall instructions are
    64 bits on the wire, not 32. M7 will introduce a `instr64_va`
    token with action/staging-reg/source/swizzle fields.
  - **Wait counters / message slots**: the `Flow` enum from Mesa
    ISA.xml (wait0..wait012, reconverge, discard, end) is not yet
    modelled; analysts cannot see dependency edges.
  - **Staging-register pairs**: 64-bit loads / stores / atomics land in
    `(Rd, Rd+1)` pairs on the wire; the M6 model collapses to the low
    half only.
  - **cmpf modifier on BRANCHZ**: real cmpf bits select eq/ne/lt/le/
    gt/ge; Phase 6 ships distinct constructors per cmpf, but the
    actual encoding is one constructor with a sub-table.
  - **LD_PKA family** (8 variants: i8/i16/i24/i32/i48/i64/i96/i128):
    not yet added — these are PKA-region addressed scratch loads.

### Gen5 / Immortalis (Phase 6)

- **Status**: inherits the full 169-constructor Valhall set and adds
  22 SPECULATIVE Gen5 extension constructors covering ray-tracing
  intrinsics, matrix-multiply-accumulate (Immortalis tensor), variable-
  rate shading helpers, deferred vertex shading emit, and extended
  register file access.
- **Top gaps**:
  - **None of the Gen5 extensions are confirmed**. As of the Mesa
    snapshot used for Phase 6, `src/panfrost/compiler/
    bifrost/valhall` does not contain compiler-side deltas between
    v10 (G715) and v12+ (G720). Every `GEN5_*` constructor is tagged
    UNVALIDATED in its description.
  - **Register file widening (96 -> 128)**: v12+ exposes 32 additional
    architectural GPRs; `mali_base.sinc` still defines only r0..r63.
    Phase 7 should add a second attach table for r64..r127 and an
    `EXT_REG_*` sub-table that switches between them.
  - **Ray-tracing BVH layout**: the `acceleration_structure` memory
    object layout is undocumented; Phase 6 ships only the call-site
    recognisers.
  - **CSF (command stream frontend)**: the v12+ command-stream
    interface is on the kernel side (Panthor / `decode_csf.c`) and is
    out of scope for the SLEIGH module entirely.

## Cross-variant gaps

- **Real on-the-wire bit unpacking** for Bifrost (78-bit tuples) and
  Valhall (64-bit flat) is the single highest-value follow-up — it
  unlocks accurate disassembly of shipping shaders.
- **Texture sampler descriptor decoding** is shared by all four
  variants and currently relies on the `MaliTextureSample` pcodeop
  as a placeholder.

## Process notes

- Constructors marked `# UNVALIDATED:` in the .sinc files are
  semantics whose Mesa source is either ambiguous or absent. Phase 6
  flagged every Gen5 extension and several Valhall ops that lack
  observable shader corpus (LDEXP, FATAN_ASSIST, MKVEC).
- Every SLEIGH compile is gated by `tests/test_sleigh_compile.py`
  (must report `4 languages successfully compiled`).
- Constructor-count regressions are caught by the per-variant smoke
  tests in `tests/test_decode_coverage.py`.
