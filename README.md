# ghidra-mali

A Ghidra processor module for disassembling ARM Mali GPU shader binaries
(Midgard, Bifrost, Valhall, and 5th-Gen / Immortalis).

**Status: scaffold.** The Mali ISA is proprietary across every shipping
generation. Public knowledge comes almost entirely from the
**Panfrost** and **Panthor** reverse-engineering projects (Mesa /
Linux DRM) and writeups by Alyssa Rosenzweig and the rest of the
Panfrost team. This repository sets up the language module structure
(`.ldefs` / `.pspec` / `.cspec` / per-generation `.slaspec` skeletons)
and build pipeline so instruction tables can be filled in incrementally
as encodings are confirmed against Panfrost/Panthor sources. It does not
yet produce useful disassembly.

| Generation | Example products                          | Variant ID            | Status   |
|------------|-------------------------------------------|-----------------------|----------|
| Midgard    | Mali-T6xx/T7xx/T8xx                       | `Mali:LE:64:Midgard`  | Skeleton |
| Bifrost    | Mali-G31/G51/G52/G71/G72/G76              | `Mali:LE:64:Bifrost`  | Skeleton |
| Valhall    | Mali-G57/G68/G77/G78/G610/G715            | `Mali:LE:64:Valhall`  | Skeleton |
| 5th Gen    | Immortalis-G715/G720/G925 (ARMv9 GPU IP)  | `Mali:LE:64:Gen5`     | Skeleton |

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
│   ├── mali_base.sinc           # shared address spaces, registers, pcodeops
│   ├── mali_midgard.slaspec     # per-gen entry points (currently stubs)
│   ├── mali_bifrost.slaspec
│   ├── mali_valhall.slaspec
│   └── mali_gen5.slaspec
├── src/main/java/mali/
│   ├── MaliAnalyzer.java        # post-disassembly analyzer (skeleton)
│   └── MaliLoader.java          # binary loader (placeholder — raw import)
├── docs/                        # research notes, encoding tables (TBD)
├── scripts/                     # helper scripts (TBD)
├── tests/                       # SLEIGH compile tests (TBD)
└── build.gradle, ghidra.gradle, settings.gradle, extension.properties
```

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

The current skeletons compile to a valid `.sla` but only emit
`unk_bundle` placeholder constructors.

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

- [ghidra-cuda](https://github.com/cwright7101/ghidra-cuda) — NVIDIA SASS
- [ghidra-amdgpu](https://github.com/cwright7101/ghidra-amdgpu) — AMD RDNA/CDNA
- [ghidra-intelgpu](https://github.com/cwright7101/ghidra-intelgpu) — Intel Gen9–Xe2
- [ghidra-applegpu](https://github.com/cwright7101/ghidra-applegpu) — Apple AGX
- [ghidra-tpu](https://github.com/cwright7101/ghidra-tpu) — Google TPU

## License

MIT — see [LICENSE](LICENSE).
