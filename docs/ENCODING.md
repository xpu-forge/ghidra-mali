# ARM Mali GPU Instruction Encoding Reference

**STATUS: UNVALIDATED — every bit position below is speculation. See
`docs/opcodes.csv` for citation keys.**

The ARM Mali shader ISA is proprietary across every shipping generation
(Midgard, Bifrost, Valhall, 5th-Gen / Immortalis). Public knowledge of
the encoding comes almost entirely from the Panfrost / Panthor
reverse-engineering effort (Mesa + Linux DRM) and Alyssa Rosenzweig's
writeups. Nothing in this document is endorsed by ARM and nothing here
should be treated as a vendor reference.

## Per-generation summary

| Generation | Width / shape                  | Public RE status            |
|------------|--------------------------------|-----------------------------|
| Midgard    | ~128-bit VLIW-ish bundles      | Mesa `src/panfrost/midgard` |
| Bifrost    | 128-byte clauses; 78-bit tuples | Mesa `src/panfrost/bifrost` |
| Valhall    | 64/128-bit flat scalar warp    | Mesa `src/panfrost/valhall` |
| Gen5       | Valhall + RT / DVS extensions   | partial (Panthor DRM only)  |

M1 focuses on **Bifrost**: clause-based execution, FMA + ADD slot per
tuple, 4-thread warps. The other generations stay at the
`unk_bundle` placeholder level until M2+.

## Instruction width (Bifrost, M1 model)

In M1 we model the Bifrost FMA slot as a standalone 32-bit
little-endian instruction word. **This is not the on-the-wire format**
— Bifrost tuples are 78 bits packed across 16-byte quadwords inside a
128-byte clause. Real decoding requires per-bit stripe unpacking (see
Mesa `src/panfrost/bifrost/disassemble.c`, `bi_disasm_fma`). For M1 the
goal is recognisable mnemonics in the Ghidra listing, not bit-accurate
fidelity.

## Token layout (Bifrost FMA slot, M1, UNVALIDATED)

```
 31 30 29 28 27 26 25 24 23 22 21 20 19 18 17 16 15 14 13 12 11 10  9  8  7  6  5  4  3  2  1  0
├──────────────────────┬───────────┬───────────────────┬───────────────┬───────────────┬───────┤
│       alu_op         │  alu_sub  │      alu_rd       │    alu_rs     │    alu_rt     │ (free)│
│       [31:24]        │  [23:20]  │     [19:14]       │    [13:8]     │     [7:2]     │ [1:0] │
└──────────────────────┴───────────┴───────────────────┴───────────────┴───────────────┴───────┘
```

The full 26-bit signed field `alu_imm26 = (0,25)` is reused by
ADD-slot BRANCH constructors as a branch-target offset.

### Token `instr32_alu` fields (UNVALIDATED)

| Bits | Field | Description |
|------|-------|-------------|
| [31:24] | `alu_op` | Primary opcode group |
| [23:20] | `alu_sub` | Sub-opcode / modifier |
| [19:14] | `alu_rd` | Destination GPR index (0..63) |
| [13:8]  | `alu_rs` | Source-0 GPR index (0..63) |
| [7:2]   | `alu_rt` | Source-1 GPR index (0..63) |
| [25:0]  | `alu_imm26` | Signed branch offset (BRANCH only) |

## Register file (matches mali_base.sinc)

### General registers

* `r0`..`r63` — 32-bit scalar GPRs (Bifrost exposes ~64; Valhall
  exposes 64 architectural GPRs visible to the shader).
* `v0`..`v63` — 16-byte vector slots used for varying / texture / blend
  results in the M2+ decoders.

### Special / control registers

* `pc`  — program counter (8-byte)
* `lr`  — link register (8-byte)
* `sp`  — stack pointer (8-byte)
* `sr`  — status register (8-byte)

### Predicate / mask registers

* `p0`..`p7` — 1-byte predicate / lane-mask registers (Bifrost has
  explicit lane predicates; Valhall folds these into the flat scalar
  model).

### Staging registers (Bifrost intra-clause latches)

* `stg0`..`stg7` — 4-byte staging slots used inside a Bifrost clause
  to forward results between FMA and ADD slots.

## Operand encoding (M1 model)

* Source registers — plain 6-bit GPR index.
* Destination — plain 6-bit GPR index.
* Immediate forms — only the 26-bit signed branch offset, used by
  `BRANCH.uncond` / `BRANCH.zero` / `BRANCH.nzero`. Branch target is
  computed as `inst_next + (alu_imm26 << 2)`.

## Data type encoding (M1)

M1 covers integer types only (`i32`). Float and packed (FP16x2, etc.)
forms are M2+.

## Address space encoding

| Space | Size | Default | Description |
|-------|------|---------|-------------|
| `global`     | 8 bytes | yes | shader code + general data (AArch64 page tables Mali shares with the host) |
| `tile_local` | 4 bytes | no  | per-tile / per-workgroup local memory |
| `register`   | 4 bytes | no  | architectural register file |

## Bundle / clause structure (Bifrost, documentation only in M1)

A Bifrost clause is 128 bytes long (8 quadwords of 16 bytes each) and
consists of:

```
[QW0]    clause header (64-bit; flow_control / instruction_count /
                        constant_count / scoreboard / next_clause)
[QW1..]  instruction tuples — 78-bit tuples packed in bit-stripes
         across the quadwords; each tuple holds:
            - one FMA-slot operation (~32-bit subfield)
            - one ADD-slot operation (~24-bit subfield)
            - optional FAU (Fast Access Uniform) constant reference
[QWn..]  trailing FAU constants (32-bit each)
```

The `flow_control` field of the clause header determines whether
execution falls through to the next clause, ends the program, waits on
a slot, etc. Mesa's `bi_flow_control_name` lists the named values:

| flow_control | Mnemonic | Meaning |
|--------------|----------|---------|
| 0 | nbtb     | next-but-terminate-buffer |
| 1 | end      | program end |
| 2 | wait     | wait then end |
| 3 | discard  | discard fragment |
| ... | ...    | (rest TODO against Mesa disassemble.c) |

M1 does not decode this header in SLEIGH; see `mali_clause.sinc` for
the M2 plan.

## Example encodings (M1, UNVALIDATED)

```
00 00 00 00       NOP                    ; FMA NOP
00 00 00 10       MOV.i32 r0, r0          ; identity move
00 00 04 10       MOV.i32 r0, r1
00 00 05 20       ADD.i32 r0, r1, r0      ; r0 = r1 + r0
00 04 05 20       ADD.i32 r0, r1, r1      ; r0 = r1 + r1
04 00 00 80       BRANCH.uncond +0x10     ; +(0x04 << 2) bytes
```

(Hex bytes are little-endian; left-to-right is byte0..byte3.)

## References

See `docs/REFERENCES.md` for the full citation list. The primary public
sources are:

* Mesa Panfrost: <https://gitlab.freedesktop.org/mesa/mesa> →
  `src/panfrost/{midgard,bifrost,valhall}/`
* Alyssa Rosenzweig's blog: <https://rosenzweig.io/>
* Panfrost wiki: <https://docs.mesa3d.org/drivers/panfrost.html>
