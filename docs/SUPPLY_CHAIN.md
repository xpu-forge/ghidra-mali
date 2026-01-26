# Supply Chain Security

## Dependencies

| Component | Version | Source | Verification |
|-----------|---------|--------|-------------|
| Ghidra SDK | 12.0.4 | NSA GitHub releases | SHA256 checksum |
| Java | 21+ | Eclipse Temurin | GPG signed |
| Gradle | 8.5+ | gradle.org | SHA256 checksum |

## Build Process

1. Source code is hosted on GitHub with branch protection.
2. CI builds use GitHub Actions with pinned action versions.
3. Release artifacts include SHA256SUMS and a CycloneDX SBOM.
4. No external Maven/Gradle dependencies beyond the Ghidra framework.

## Verification

To verify a release:

```bash
# Download release ZIP and SHA256SUMS
sha256sum -c SHA256SUMS

# Verify SBOM
cat sbom.json | python3 -m json.tool
```

## Reproducibility

Builds can be reproduced from source:

```bash
git clone https://github.com/cwright7101/ghidra-mali.git
cd ghidra-mali
export GHIDRA_INSTALL_DIR=/path/to/ghidra_12.0.4_PUBLIC
gradle buildExtension
sha256sum dist/*.zip
```

## Reverse-engineering provenance

The Mali ISA is proprietary; every constructor in `data/languages/*.sinc`
is annotated with a citation that traces back to one of the public RE
sources listed in `docs/REFERENCES.md`. Any constructor whose source
column in `docs/opcodes.csv` starts with `UNVALIDATED-` is using a
mnemonic from Mesa but has a speculative bit layout — downstream
consumers should not treat these as ground truth.
