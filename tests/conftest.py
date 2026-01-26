"""Pytest fixtures for ghidra-mali tests."""

import os
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
GHIDRA_INSTALL_DIR = Path(os.environ.get(
    "GHIDRA_INSTALL_DIR",
    "/path/to/ghidra_12.0.4_PUBLIC",
))
CORPUS_DIR = REPO_ROOT / "tests" / "corpus"


@pytest.fixture(scope="session")
def ghidra_install_dir():
    if not (GHIDRA_INSTALL_DIR / "support" / "sleigh").exists():
        pytest.skip(f"Ghidra not at {GHIDRA_INSTALL_DIR}")
    return GHIDRA_INSTALL_DIR


@pytest.fixture(scope="session")
def sleigh_languages_dir():
    return REPO_ROOT / "data" / "languages"


@pytest.fixture
def corpus_dir():
    """Path to the test corpus directory (may not contain any binaries)."""
    return CORPUS_DIR
