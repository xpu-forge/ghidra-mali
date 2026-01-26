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
  for Mali shader objects, so the loader treats input as a raw stream
  of instruction words. No structured parsing happens at the loader
  level; everything is bounds-checked by Ghidra's `Memory` API.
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

1. SLEIGH constructors that match only on validated bit patterns;
   anything unmatched falls through to `unk_bundle` and never crashes.
2. Java memory safety eliminates buffer overflows in the loader and
   analyzer.
3. Per-generation slaspecs are isolated — a malformed Bifrost-targeted
   binary cannot affect the Valhall decoder.
4. Ghidra's JVM sandbox provides memory safety guarantees.
5. The M1 Bifrost constructors are explicitly labelled UNVALIDATED so
   downstream consumers know not to make safety-critical decisions on
   the disassembly until the bit layout is confirmed against Mesa.

## Known limitations

* Bifrost tuple bit-stripe decoding is not implemented in M1; clause
  boundaries are not recovered automatically.
* No reference disassembler oracle is wired up locally — building
  `bifrost_disasm` from Mesa is documented in `DEVELOPMENT.md` but is
  out of scope for the in-repo CI.
