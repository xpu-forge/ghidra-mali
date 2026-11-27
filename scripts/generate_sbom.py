#!/usr/bin/env python3
"""Generate a CycloneDX SBOM for ghidra-mali.

Produces a minimal SBOM listing the project and its Ghidra SDK dependency.

The project version comes from the release tag: ``GITHUB_REF_NAME`` when
run from the release workflow, otherwise ``git describe --tags``. The
Ghidra version is read from ``$GHIDRA_INSTALL_DIR/Ghidra/application.properties``
when ``GHIDRA_INSTALL_DIR`` is set.

Usage:
    python3 generate_sbom.py > dist/sbom.json
"""

import json
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
NAME = "ghidra-mali"
# Ghidra version the CI and release workflows build against; used only when
# GHIDRA_INSTALL_DIR does not point at an install that states its version.
DEFAULT_GHIDRA_VERSION = "12.0.4"


def project_version():
    ref = os.environ.get("GITHUB_REF_NAME", "")
    if os.environ.get("GITHUB_REF_TYPE", "tag") == "tag" and ref.startswith("v"):
        return ref[1:]
    try:
        out = subprocess.run(
            ["git", "describe", "--tags", "--always", "--dirty"],
            cwd=REPO_ROOT, capture_output=True, text=True, check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        sys.exit("error: cannot determine version (no GITHUB_REF_NAME tag and git describe failed)")
    return out[1:] if out.startswith("v") else out


def ghidra_version():
    install = os.environ.get("GHIDRA_INSTALL_DIR")
    if install:
        props = Path(install) / "Ghidra" / "application.properties"
        if props.is_file():
            for line in props.read_text().splitlines():
                if line.startswith("application.version="):
                    return line.split("=", 1)[1].strip()
    return DEFAULT_GHIDRA_VERSION


def generate_sbom():
    version = project_version()
    gver = ghidra_version()
    sbom = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.4",
        "version": 1,
        "metadata": {
            "component": {
                "type": "application",
                "name": NAME,
                "version": version,
                "description": "ARM Mali GPU (Midgard/Bifrost/Valhall/Gen5) Processor Module for Ghidra",
                "licenses": [{"license": {"id": "AGPL-3.0-or-later"}}],
                "purl": f"pkg:github/xpu-forge/{NAME}@{version}",
            }
        },
        "components": [
            {
                "type": "framework",
                "name": "Ghidra",
                "version": gver,
                "description": "NSA Ghidra Software Reverse Engineering Framework",
                "licenses": [{"license": {"id": "Apache-2.0"}}],
                "purl": f"pkg:github/NationalSecurityAgency/ghidra@{gver}",
            }
        ],
    }
    return sbom


if __name__ == "__main__":
    json.dump(generate_sbom(), sys.stdout, indent=2)
    print()
