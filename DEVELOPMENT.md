# Development guide — ghidra-mali

## Prerequisites

- Ghidra 12.0.4+ unpacked locally; set `GHIDRA_INSTALL_DIR` before building.
- JDK 21 (Temurin recommended).
- Gradle 8.5+ (Ghidra's `buildExtension.gradle` brings its own toolchain
  configuration, but a top-level Gradle install is convenient).
- Python 3.12+ for scripts/tests.

## Layout reminders

The Sleigh module follows Ghidra's standard `Ghidra/Processors/<Name>/`
convention, flattened into this repo's `data/languages/`. Per-generation
slaspecs `@include` the shared `mali_base.sinc`.

When adding a new generation:

1. Add a `<language>` entry to `data/languages/mali.ldefs`.
2. Add a new `mali_<gen>.slaspec` that `@include`s `mali_base.sinc`.
3. Re-run `sleigh -a data/languages` to confirm the spec compiles.
4. Update `README.md` table and `MaliAnalyzer.canAnalyze` if needed.

## Common Gradle tasks

```bash
gradle buildExtension       # produces dist/*.zip for Ghidra install
gradle clean                # remove build/ and dist/
gradle test                 # JUnit tests (none yet)
```

## SLEIGH iteration loop

```bash
# Compile in place to see syntax errors quickly:
$GHIDRA_INSTALL_DIR/support/sleigh data/languages/mali_valhall.slaspec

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
   options are bundle-as-instruction (per tuple) plus
   `MaliBundleStart` / `MaliBundleEnd` pcodeops at clause boundaries.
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
  The compiler backends are the most direct ISA reference available.
- **Panthor kernel driver** (Linux DRM) — describes the CSF command
  stream frontend used by Valhall and 5th-Gen parts.
- **Alyssa Rosenzweig's blog posts** on Panfrost Bifrost and Valhall
  reverse engineering.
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
