<!-- Copyright 2026 Christopher Wright; SPDX-License-Identifier: AGPL-3.0-or-later -->
# Provenance

This module is AGPL-3.0-or-later; see LICENSE.

## Validation status

This module is **not** fully validated against a reference disassembler.

- **Valhall** (`mali_valhall.sinc`, also inherited by Gen5) is checked by
  `tests/test_valhall_corpus.py` against Mesa's Valhall assembler test
  corpus, which is not shipped here; the test skips unless `MESA_DIR`
  points at a local Mesa checkout (see DEVELOPMENT.md).
- **Bifrost** constructors use canonical mnemonics on a synthetic 32-bit
  token, not the on-the-wire bit layout.
- **Gen5 / Immortalis** extension constructors are SPECULATIVE.
- **Midgard** has no Midgard-specific constructors yet; it includes only
  the shared synthetic memory family and the `unk_bundle` catch-all.

Encodings marked UNVALIDATED or SPECULATIVE in the README and in
`docs/opcodes.csv` are best-effort interpretations and should be treated as
such.

## Contributing

Anyone adding or correcting an encoding must say how they established it —
see CONTRIBUTING.md. Contributions derived from differently-licensed projects
may require an attribution notice, and in some cases cannot be accepted.
