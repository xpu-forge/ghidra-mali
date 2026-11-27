# Risk Assessment

## Overview

ghidra-mali is a Ghidra processor module that adds ARM Mali GPU
(Midgard / Bifrost / Valhall / 5th-Gen) disassembly support. It
processes untrusted binary input (Mali shader code blobs extracted
from Vulkan / GLES pipeline objects, Panfrost captures, etc.) within
Ghidra's sandboxed JVM environment.

## Risk Categories

### Input Processing (Low Risk)

- **Raw binary import**: There is no public, stable container format
  for Mali shader objects, so the module ships no loader and input is
  imported with Ghidra's raw-binary loader. No structured parsing
  happens at load time; everything is bounds-checked by Ghidra's `Memory` API.
- **Instruction decoding**: SLEIGH-based decoding is sandboxed within
  Ghidra's framework. Unknown / unrecognised opcodes produce
  `unk_bundle` or `UNKNOWN` placeholders.

### Supply Chain (Low Risk)

- **No external dependencies**: Build depends only on the Ghidra SDK.
- **No network access**: The module operates entirely offline.
- **Reproducible builds**: CI builds from source against a pinned
  Ghidra version (12.0.4).
- **SBOM provided**: A CycloneDX SBOM and SHA256SUMS are included in
  release artifacts.

### Information Disclosure (Low Risk)

- **No telemetry or data collection**: The module does not phone home.
- **Local processing only**: All analysis runs on the local machine.
- **No credential handling**: The module does not manage any secrets.

## Mitigations

1. SLEIGH constructors match fixed bit patterns; bytes that nothing
   matches fall through to `unk_bundle` (or stay undecoded on Valhall)
   rather than crashing.
2. Java memory safety eliminates buffer overflows in the analyzer.
3. Per-generation slaspecs are isolated — a malformed Bifrost-targeted
   binary cannot affect the Valhall decoder.
4. Ghidra's JVM sandbox provides memory safety guarantees.
5. The M1 Bifrost constructors are explicitly labelled UNVALIDATED so
   downstream consumers know not to make safety-critical decisions on
   the disassembly until the bit layout is confirmed against Mesa.
6. **Phase 6 Valhall** constructors are decoded through the shared
   synthetic 32-bit `instr32_alu` token — the bit layout is NOT the
   real 64-bit on-the-wire Valhall encoding. Mnemonics and operand
   counts are faithful to Mesa `src/panfrost/compiler/bifrost/valhall/
   ISA.xml`; bit patterns are placeholders. Use the Phase 6 disassembly
   for mnemonic recognition and control-flow recovery, not for byte-
   accurate patching or shader fuzzing.
7. **Phase 6 Gen5 / Immortalis** constructors (RT_*, MMA.*, VRS_*,
   DVS_EMIT, EXT_REG_*) are SPECULATIVE. As of the Mesa snapshot used
   for Phase 6, no compiler-side delta exists between
   Valhall v10 (G715) and Immortalis v12+ (G720) in upstream Mesa.
   Every Gen5 extension constructor is intended as a recogniser for
   downstream analysis scripts and is marked UNVALIDATED in its
   description. Do not rely on Gen5 mnemonic semantics being accurate.

## Known limitations

* Bifrost tuple bit-stripe decoding is not implemented in M1; clause
  boundaries are not recovered automatically.
* No reference disassembler oracle is wired up locally — building
  `bifrost_disasm` from Mesa is documented in `DEVELOPMENT.md` but is
  out of scope for the in-repo CI.
* Valhall: 64-bit on-the-wire bit unpacking is M7 work; the Phase 6
  synthetic-token decode is analysis-grade only.
* Gen5: all extension mnemonics are speculative and may be renamed or
  removed when ARM / Panfrost publish authoritative ISA documentation.
* Per-variant gap notes live in `docs/GAP_AUDIT.md`.
