# References

The ARM Mali shader ISA is not documented by ARM. Every claim made by
this Ghidra module about a Mali instruction encoding can be traced to
one of the public sources below — or it is explicitly UNVALIDATED.

## Primary sources

### Mesa Panfrost / Panthor

The Panfrost driver in Mesa3D contains the most thorough public
reverse-engineered model of the Mali shader ISA, broken down per
generation:

* **Midgard backend** — Mesa `src/panfrost/midgard/`
  * `midgard.h`, `midgard_compile.c`, `disassemble.c`
* **Bifrost backend** — Mesa `src/panfrost/bifrost/`
  * `bi_opcodes.h.in` — opcode mnemonic table (machine-readable input
    to a code generator that produces `bi_opcodes.h`)
  * `disassemble.c` — reference disassembler (`bi_disasm_fma`,
    `bi_disasm_add`, `bi_flow_control_name`, `unpack_header`, etc.)
  * `bifrost.h` — clause/tuple layout constants
  * `bi_pack.c` — encoder side of the same tables
* **Valhall backend** — Mesa `src/panfrost/valhall/`
  * `va_compiler.h`, `va_opcodes.in`, `disassemble.c`

Source tree: <https://gitlab.freedesktop.org/mesa/mesa>

### Panthor (Linux DRM)

The Panthor kernel driver covers the CSF (command stream frontend)
side of Valhall and 5th-Gen Mali. The CSF tells us where shader code
lives in memory but does not document instruction encoding.

* Linux source tree, `drivers/gpu/drm/panthor/`

### Alyssa Rosenzweig's writeups

Alyssa drove most of the Panfrost reverse-engineering effort and her
blog is the most readable public reference on Mali ISA structure:

* <https://rosenzweig.io/> — "The Bifrost shader architecture",
  "Valhall: ARM's new shader ISA", etc.

### Panfrost wiki

<https://docs.mesa3d.org/drivers/panfrost.html> — high-level overview
of the Panfrost project, supported generations, and links into the
Mesa source tree.

### ARM public product briefs

ARM publishes architectural-level briefs (warp width, supported FP
formats, ray tracing acceleration claims) for each Mali / Immortalis
generation. These are useful for sanity-checking SLEIGH register
counts and supported data types but do not describe instruction
encoding.

## Citation key convention used in `docs/opcodes.csv`

Each row of `opcodes.csv` has a `source` column with a citation key:

* `UNVALIDATED-MesaBifrost-bi_opcodes.h.in` — mnemonic taken from
  Mesa's `bi_opcodes.h.in` but bit layout in our SLEIGH spec is
  speculative.
* `UNVALIDATED-MesaBifrost-BI_OPCODE_<NAME>` — refers to a specific
  enum entry in `bi_opcodes.h.in`.

As real bit layouts are recovered (e.g. by cross-checking against
captured shader binaries with Mesa's `bifrost_disasm` tool), the
citation key should change to one that does NOT start with
`UNVALIDATED-` and should include a direct file:line reference.

## Out of scope

* **Utgard** (Mali-200/300/400/450) — different architectural family
  covered by the **lima** driver, not Panfrost.
* **Mali display controllers** — `DP500` / `DP650` / `D71`, etc., are
  fixed-function 2D composition blocks with no shader ISA.
