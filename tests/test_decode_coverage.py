"""Test the decode_coverage.py helper against a (possibly empty) corpus."""

import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "scripts" / "decode_coverage.py"
CORPUS_DIR = REPO_ROOT / "tests" / "corpus"


def test_decode_coverage_runs(corpus_dir):
    """Script must run without crashing even on an empty corpus."""
    if not corpus_dir.exists():
        corpus_dir.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(corpus_dir)],
        capture_output=True, text=True, timeout=30,
    )
    # Empty corpus -> exit 0 (we print a "No .bin files" message but
    # don't fail). Non-empty corpus -> also exit 0.
    assert result.returncode == 0, (
        f"decode_coverage.py failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )


def test_opcodes_csv_loads():
    """docs/opcodes.csv must parse and contain at least M1's 9 entries."""
    import csv
    csv_path = REPO_ROOT / "docs" / "opcodes.csv"
    assert csv_path.exists(), f"Missing {csv_path}"
    with open(csv_path, newline='') as f:
        rows = list(csv.DictReader(f))
    mnemonics = {r["mnemonic"] for r in rows}
    expected = {
        "NOP", "MOV.i32", "IMOV.i32", "ADD.i32", "SUB.i32", "MUL.i32",
        "BRANCH.uncond", "BRANCH.zero", "BRANCH.nzero",
    }
    missing = expected - mnemonics
    assert not missing, f"opcodes.csv missing M1 mnemonics: {missing}"
