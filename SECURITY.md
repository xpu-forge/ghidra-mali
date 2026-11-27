# Security Policy

## Supported Versions

| Version | Supported |
|---------|-----------|
| 0.1.x   | Yes       |

## Reporting a Vulnerability

If you discover a security vulnerability in this project, please report it
responsibly:

1. **Do not** open a public GitHub issue for security vulnerabilities
2. Email the maintainer directly with a description of the vulnerability
3. Include steps to reproduce, impact assessment, and any suggested fixes
4. Allow reasonable time for a fix before public disclosure

## Security Considerations

This is a **reverse engineering tool** — a Ghidra processor module that
disassembles ARM Mali GPU shader binaries. It processes untrusted binary
input and should be used with the same caution as any binary analysis tool.

### Input Handling
- The module ships no loader; shader code is imported with Ghidra's raw-binary
  loader and decoded by SLEIGH, with memory access bounds-checked by Ghidra
- No network access or external service calls during loading/analysis
- All processing is local and sandboxed within Ghidra's JVM

### Supply Chain
- Build depends only on Ghidra SDK (official Ghidra build infrastructure)
- No external Maven/Gradle dependencies beyond the Ghidra framework
- CI builds from source against a pinned Ghidra version

### SBOM
Release artifacts include a CycloneDX SBOM and SHA256SUMS for verification.
