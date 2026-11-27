# Supply Chain Security

## Dependencies

| Component | Version | Source | How CI obtains it |
|-----------|---------|--------|-------------------|
| Ghidra SDK | 12.0.4 | NSA GitHub releases | Fixed release URL; the download is not checksum-verified |
| Java | 21 | Eclipse Temurin | `actions/setup-java` |
| Gradle | 8.5+ | gradle.org | Provided by the runner image |

## Build Process

1. Source code is hosted on GitHub.
2. CI builds use GitHub Actions. Every action is pinned by commit SHA, with
   its release tag in a comment (for example
   `aquasecurity/trivy-action@ed142fd0673e97e23eac54620cfb913e5ce36c25  # v0.36.0`).
3. The release workflow compiles every `.slaspec`, fails if a language in
   `mali.ldefs` has no `.sla`, and publishes the extension ZIP with a
   CycloneDX SBOM (`sbom.json`) and SHA256SUMS. Releases are not signed or
   attested.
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
git clone https://github.com/xpu-forge/ghidra-mali.git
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
