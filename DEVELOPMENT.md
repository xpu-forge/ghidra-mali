# Development guide — ghidra-mali

## Prerequisites

- Ghidra 12.0.4+ unpacked locally; set `GHIDRA_INSTALL_DIR` before
  building or running `sleigh`.
- JDK 21 (Temurin recommended).
- Gradle 8.5+ (Ghidra's `buildExtension.gradle` brings its own toolchain
  configuration, but a top-level Gradle install is convenient).
- Python 3.12+ for scripts/tests.

## Layout

The Sleigh module lives in `data/languages/` and is split into a base
file plus topic files, with each per-generation slaspec `@include`-ing
the right set:

```
data/languages/
  mali.ldefs                 # variant registry
  mali.pspec                 # processor spec
  mali.cspec                 # compiler spec
  mali_base.sinc             # shared: address spaces, registers, pcodeops, instr32 token
  mali_alu.sinc              # FMA-slot scalar ALU constructors (M1 Bifrost)
  mali_flow.sinc             # ADD-slot BRANCH constructors  (M1 Bifrost)
  mali_memory.sinc           # placeholder for M2 LOAD/STORE
  mali_vector.sinc           # placeholder for M2 vector / SIMD
  mali_misc.sinc             # unk_bundle catch-all
  mali_clause.sinc           # Bifrost clause structure (doc + pcodeops only in M1)
  mali_midgard.slaspec       # @include base + memory/vector/misc
  mali_bifrost.slaspec       # @include base + clause + alu + flow + memory + vector + misc
  mali_valhall.slaspec       # @include base + memory/vector/misc (M3 target)
  mali_gen5.slaspec          # @include base + memory/vector/misc (M5 stretch)
```

## Canonical iteration playbook

```
1. Find unknown bytes: run the reference disassembler on the same bytes
   (Mesa `bifrost_disasm` for Bifrost; `pandecode` / `panwrap` for
   shader-binary extraction).
2. Match encoding from docs/opcodes.csv and docs/ENCODING.md.
3. Add constructor to the appropriate topic .sinc file.
4. Update docs/opcodes.csv with the new entry (and bump its source
   citation key away from UNVALIDATED- once bit layout is confirmed).
5. Recompile: $GHIDRA_INSTALL_DIR/support/sleigh -a data/languages
6. Run DumpUnknown.java headless to confirm the UNKNOWN count dropped.
7. Add the binary to tests/corpus/ for regression.
```

`$GHIDRA_INSTALL_DIR=/path/to/ghidra_12.0.4_PUBLIC`

## Building the Mesa reference disassembler (documentation only)

ghidra-mali does not bundle or build Mesa. To use `bifrost_disasm` as
an oracle locally, follow Mesa's standard build instructions:

```bash
git clone https://gitlab.freedesktop.org/mesa/mesa.git
cd mesa
# Mesa needs Meson, Python 3, and a handful of system packages
# (libdrm, etc.). Full prerequisites are listed at
# https://docs.mesa3d.org/install.html — skip the parts that pull in
# the GL stack if you only want bifrost_disasm.
meson setup build -Dgallium-drivers=panfrost -Dvulkan-drivers=panfrost \
  -Dtools=panfrost
ninja -C build
# bifrost_disasm ends up at build/src/panfrost/bifrost/bifrost_disasm
```

This is documented here only — it is not invoked by CI and there is no
in-repo wrapper for it.

## Common Gradle tasks

```bash
gradle buildExtension       # produces dist/*.zip for Ghidra install
gradle clean                # remove build/ and dist/
gradle test                 # JUnit tests (none yet)
```

## SLEIGH iteration loop

```bash
# Compile a single variant in place to see syntax errors quickly:
$GHIDRA_INSTALL_DIR/support/sleigh data/languages/mali_bifrost.slaspec

# Compile all variants:
$GHIDRA_INSTALL_DIR/support/sleigh -a data/languages

# After edits, rebuild the extension and reinstall via Ghidra UI:
gradle buildExtension
```

## Architectural caveats per generation

Each Mali generation is structurally different enough that the slaspecs
will not converge cleanly:

1. **Midgard** — ~128-bit bundles with add/mul/ld-st/tex/branch pipes
   per bundle. Closer to a VLIW model than later gens; one bundle
   roughly equals one Ghidra "instruction".
2. **Bifrost** — clause-organized. Each clause holds several FMA+ADD
   tuples plus message slots; staging registers latch results inside
   the clause. SLEIGH's one-mnemonic-per-address model fights this;
   M1 cheats by treating each 32-bit slot as a standalone instruction
   and leaving clause headers to the analyzer.
3. **Valhall** — flat scalar warp ISA. ARM dropped clauses; explicit
   wait counters and message slots replace the inline message-passing
   of Bifrost. Closest in spirit to AMD GFX or Intel Gen ISAs.
4. **5th-Gen / Immortalis** — appears to evolve Valhall; ray tracing
   unit and deferred vertex shading add new message types. Treat as a
   superset of Valhall for now and adjust as Panfrost / Panthor
   disclose more.

## Recovering encodings

Useful artifacts to mine:

- **Mesa Panfrost source** — `src/panfrost/midgard`, `src/panfrost/bifrost`,
  `src/panfrost/valhall` in <https://gitlab.freedesktop.org/mesa/mesa>.
  The compiler backends and `disassemble.c` files are the most direct
  ISA reference available.
- **Panthor kernel driver** (Linux DRM) — describes the CSF command
  stream frontend used by Valhall and 5th-Gen parts.
- **Alyssa Rosenzweig's blog posts** on Panfrost Bifrost and Valhall
  reverse engineering (<https://rosenzweig.io/>).
- Captured shader binaries from GLES / Vulkan submissions via Panfrost
  tooling (`pandecode`, `panwrap`, etc.).
- ARM public product briefs for warp width, supported FP formats,
  ray tracing acceleration claims (architectural, not ISA-level).

## CI

`.github/workflows/ci.yml` runs on push/PR:

- Python lint (black/flake8/isort) — currently lenient (`|| true`).
- Java build via `gradle buildExtension`.
- `sleigh -a data/languages` to validate the SLEIGH module.
- Pytest for `tests/`.
- Trivy filesystem scan.

`.github/workflows/release.yml` runs on `v*` tags and creates a GitHub
release with the extension ZIP and SHA256SUMS.
