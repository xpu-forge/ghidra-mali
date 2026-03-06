"""Tests for the mali decode-coverage helper and SLEIGH catalog state."""

import csv
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "scripts" / "decode_coverage.py"
CORPUS_DIR = REPO_ROOT / "tests" / "corpus"
LANG_DIR = REPO_ROOT / "data" / "languages"
OPCODES_CSV = REPO_ROOT / "docs" / "opcodes.csv"


def test_decode_coverage_runs(corpus_dir):
    """Script must run without crashing even on an empty corpus."""
    if not corpus_dir.exists():
        corpus_dir.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(corpus_dir)],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, (
        f"decode_coverage.py failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )


def test_opcodes_csv_loads():
    """docs/opcodes.csv must parse and contain at least M1's 9 entries."""
    assert OPCODES_CSV.exists(), f"Missing {OPCODES_CSV}"
    with open(OPCODES_CSV, newline='') as f:
        rows = list(csv.DictReader(f))
    mnemonics = {r["mnemonic"] for r in rows}
    expected = {
        "NOP", "MOV.i32", "IMOV.i32", "ADD.i32", "SUB.i32", "MUL.i32",
        "BRANCH.uncond", "BRANCH.zero", "BRANCH.nzero",
    }
    missing = expected - mnemonics
    assert not missing, f"opcodes.csv missing M1 mnemonics: {missing}"


# ---- M2/M3 expansion checks ---------------------------------------------

def _csv_mnemonics():
    with open(OPCODES_CSV, newline='') as f:
        return {r["mnemonic"] for r in csv.DictReader(f)}


def test_opcodes_csv_has_m2_fma_slot_ops():
    """M2 expanded the Bifrost FMA slot. Spot-check the highest-value ones."""
    mnemonics = _csv_mnemonics()
    fma_subset = {"FADD.f32", "FMUL.f32", "FMA.f32"}
    found = fma_subset & mnemonics
    assert found, (
        f"Expected at least one of {fma_subset} in opcodes.csv after M2 "
        f"Bifrost FMA-slot rollout"
    )


def test_opcodes_csv_has_m3_add_slot_ops():
    """M3 added Bifrost ADD-slot ops (atomic + barrier + branch family)."""
    mnemonics = _csv_mnemonics()
    add_slot_subset = {"BRANCH.uncond", "BRANCH.eq", "ATOM_C", "BARRIER", "BLEND"}
    found = add_slot_subset & mnemonics
    assert found, (
        f"Expected at least one of {add_slot_subset} in opcodes.csv after M3 "
        f"ADD-slot + memory rollout"
    )


def test_opcodes_csv_no_empty_mnemonic():
    """Every CSV row must have a non-empty mnemonic — schema sanity."""
    with open(OPCODES_CSV, newline='') as f:
        for i, r in enumerate(csv.DictReader(f), start=2):  # +2 = 1 for header, 1 for 1-indexing
            assert r.get("mnemonic"), f"Row {i} has empty mnemonic: {r}"


def test_opcodes_csv_has_source_citations():
    """Every row should cite a source so we can audit provenance."""
    with open(OPCODES_CSV, newline='') as f:
        rows = list(csv.DictReader(f))
    unsourced = [r for r in rows if not r.get("source", "").strip()]
    assert not unsourced, (
        f"{len(unsourced)} opcodes.csv rows have no source citation; "
        f"first offenders: {[r['mnemonic'] for r in unsourced[:5]]}"
    )


# ---- SLEIGH structure / variant gating ----------------------------------

def test_all_four_variants_have_slaspec():
    """Mali ships 4 variants: Midgard / Bifrost / Valhall / Gen5."""
    expected = ["mali_midgard.slaspec", "mali_bifrost.slaspec",
                "mali_valhall.slaspec", "mali_gen5.slaspec"]
    for name in expected:
        path = LANG_DIR / name
        assert path.exists(), f"Missing variant slaspec: {path}"


def test_topic_sinc_files_present():
    """M3 introduced a topic-split layout."""
    expected = ["mali_base.sinc", "mali_alu.sinc", "mali_flow.sinc"]
    for name in expected:
        path = LANG_DIR / name
        assert path.exists(), f"Missing topic .sinc: {path}"


def test_pointer_extension_macros_present():
    """M3 redesign committed `LoadGlobal*` / `StoreGlobal*` macros for the
    32-bit-reg / 64-bit-space pointer-width mismatch. The inline-temp idiom (Option A) also works for one-offs but
    the macro variant (Option B) is what shipped."""
    base = (LANG_DIR / "mali_base.sinc").read_text()
    expected_macros = ["LoadGlobal", "StoreGlobal"]
    for m in expected_macros:
        assert m in base, f"mali_base.sinc missing pointer-ext macro: {m}"


def test_ldefs_lists_four_variants():
    """The .ldefs registry must enumerate Midgard / Bifrost / Valhall / Gen5."""
    ldefs = (LANG_DIR / "mali.ldefs").read_text()
    for variant in ["Midgard", "Bifrost", "Valhall", "Gen5"]:
        assert f'variant="{variant}"' in ldefs, (
            f"mali.ldefs missing variant entry: {variant}"
        )


# ---- Phase 6: Valhall + Gen5 expansion checks --------------------------

def test_valhall_sinc_present_and_populated():
    """Phase 6 introduced a dedicated mali_valhall.sinc with real
    constructors lifted from Mesa's Valhall ISA.xml. The file must exist
    and contain at least 100 :VA_* constructors (we ship ~169)."""
    path = LANG_DIR / "mali_valhall.sinc"
    assert path.exists(), f"Missing {path}"
    text = path.read_text()
    ctor_count = sum(1 for line in text.splitlines() if line.startswith(":VA_"))
    assert ctor_count >= 100, (
        f"Expected >= 100 Valhall constructors, found {ctor_count}"
    )


def test_gen5_sinc_present_and_populated():
    """Phase 6 introduced a SPECULATIVE mali_gen5.sinc with RT / tensor /
    VRS / DVS / extended-register intrinsics on top of the inherited
    Valhall mnemonics."""
    path = LANG_DIR / "mali_gen5.sinc"
    assert path.exists(), f"Missing {path}"
    text = path.read_text()
    ctor_count = sum(1 for line in text.splitlines() if line.startswith(":GEN5_"))
    assert ctor_count >= 15, (
        f"Expected >= 15 Gen5 extension constructors, found {ctor_count}"
    )


def test_valhall_slaspec_includes_valhall_sinc():
    """mali_valhall.slaspec must @include the new mali_valhall.sinc."""
    text = (LANG_DIR / "mali_valhall.slaspec").read_text()
    assert '@include "mali_valhall.sinc"' in text, (
        "mali_valhall.slaspec is not @including mali_valhall.sinc"
    )


def test_gen5_slaspec_inherits_valhall_and_gen5():
    """mali_gen5.slaspec must @include both mali_valhall.sinc (inherited
    base) and mali_gen5.sinc (Gen5 extension layer)."""
    text = (LANG_DIR / "mali_gen5.slaspec").read_text()
    assert '@include "mali_valhall.sinc"' in text
    assert '@include "mali_gen5.sinc"' in text


def test_phase6_pcodeops_present():
    """Phase 6 added MaliMatrixOp; MaliRayTrace was already declared."""
    text = (LANG_DIR / "mali_base.sinc").read_text()
    for op in ("MaliRayTrace", "MaliMatrixOp"):
        assert f"define pcodeop {op};" in text, (
            f"mali_base.sinc missing pcodeop: {op}"
        )


def test_opcodes_csv_has_valhall_and_gen5_entries():
    """opcodes.csv was extended in Phase 6 with Valhall + Gen5 rows so
    audit tooling can cite the entire mnemonic surface."""
    mnemonics = _csv_mnemonics()
    valhall_expected = {"VA_FADD.f32", "VA_FMA.f32", "VA_BRANCHZ.eq"}
    gen5_expected = {"GEN5_RT_TRACE", "GEN5_MMA.f16"}
    assert valhall_expected & mnemonics, (
        f"opcodes.csv missing Valhall entries: {valhall_expected}"
    )
    assert gen5_expected & mnemonics, (
        f"opcodes.csv missing Gen5 entries: {gen5_expected}"
    )


# ---- Optional script smoke tests ----------------------------------------

def test_opcode_frequency_runs(corpus_dir):
    """opcode_frequency.py must run cleanly on an empty corpus."""
    if not corpus_dir.exists():
        corpus_dir.mkdir(parents=True, exist_ok=True)
    script = REPO_ROOT / "scripts" / "opcode_frequency.py"
    if not script.exists():
        pytest.skip("opcode_frequency.py not present")
    result = subprocess.run(
        [sys.executable, str(script), str(corpus_dir)],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0
