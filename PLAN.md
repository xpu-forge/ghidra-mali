# ghidra-mali implementation plan

## Status

Phase 2 (template upgrade + M1) complete. Current state:
the four Mali variants (Midgard, Bifrost, Valhall, Gen5) all compile to
runnable `.sla` files. Bifrost has a small set of UNVALIDATED scalar
mnemonics (`NOP`, `MOV.i32`, `IMOV.i32`, `ADD.i32`, `SUB.i32`,
`MUL.i32`, `BRANCH.uncond`, `BRANCH.zero`, `BRANCH.nzero`) sourced
from Mesa's `bi_opcodes.h.in`. The other generations stay at the
`unk_bundle` placeholder.

## Reference oracle

- **Disassembler**: Mesa's `bifrost_disasm` (built from
  `src/panfrost/bifrost`). Building it requires a full Mesa checkout
  with Meson + Python deps — see `DEVELOPMENT.md`. The CI does not run
  it; it is documented only.
- **Encoding source**: <https://gitlab.freedesktop.org/mesa/mesa> →
  `src/panfrost/{midgard,bifrost,valhall}/`
- **Test corpus**: `tests/corpus/` (currently empty — no public Mali
  shader binaries with confirmed encoding ship with the repo).

## Milestones

### M1 — Bifrost scalar slot subset (UNVALIDATED)  COMPLETE

- 9 constructors in `data/languages/mali_alu.sinc` /
  `mali_flow.sinc`.
- Validated against: nothing (real bit layout speculative; mnemonics
  taken from Mesa `bi_opcodes.h.in`).
- Compiles cleanly: `sleigh -a data/languages` reports
  "4 languages successfully compiled".

### M2 — Bifrost clause + tuple bit-stripe decoding

- Estimated constructors: ~40 (real FMA + ADD slot opcodes from
  `bi_opcodes.h.in`).
- Sources: Mesa `src/panfrost/bifrost/disassemble.c`,
  `bi_opcodes.h.in`, `bifrost.h`.
- Test corpus needed: shader binaries captured via `panwrap` /
  `pandecode` against an actual Mali-G7x device, with `bifrost_disasm`
  output as ground truth.
- Blockers: need clause-header context bits in SLEIGH so the decoder
  can flip between "header" and "tuple word" decode states; need a
  bit-stripe unpacking strategy (probably a context register + a
  helper macro that synthesises the 78-bit tuple from clause
  quadwords).

### M3 — Valhall flat scalar warp ISA

- Estimated constructors: ~80 (Valhall has a much larger surface
  area; `va_opcodes.in` is the table).
- Sources: Mesa `src/panfrost/valhall/`, Alyssa Rosenzweig's
  Valhall blog post.
- Test corpus needed: shader binaries from a Mali-G7x / G610 device.
- Blockers: wait-counter / message-slot pairing requires analyzer
  support, not just SLEIGH.

### M4 — Midgard VLIW bundles

- Estimated constructors: ~30 (Midgard's pipes — add / mul / ld-st /
  tex / branch — multiplexed inside a bundle).
- Sources: Mesa `src/panfrost/midgard/`.
- Test corpus needed: shader binaries from a Mali-T7xx / T8xx device.
- Blockers: SLEIGH's one-mnemonic-per-address model maps awkwardly
  onto VLIW; will likely model the whole bundle as one constructor
  with sub-table operands for each pipe.

### M5 — 100% disasm + decompile-correct (stretch goal)

- Estimated total constructors: ~200 across all 4 generations.
- Blockers: 5th-Gen / Immortalis ray-tracing and DVS ops have no
  public RE coverage yet; this milestone depends on Panfrost /
  Panthor catching up.
