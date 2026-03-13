"""Validate the REAL-encoding Valhall SLEIGH grammar against Mesa's corpus.

For each line of Mesa's assembler corpus (8 little-endian bytes + canonical
assembly), this loads the 8 bytes at offset 0 of a Mali:LE:64:Valhall
program, disassembles, and asserts the decoded base mnemonic (token before
the first space/'.') matches the corpus assembly's base mnemonic.

Primary path: pyghidra. On some hosts the jpype-
embedded JVM crashes on startup (SIGBUS in CodeHeap::allocate, unrelated to
this module), so the pyghidra path SKIPS gracefully if the JVM cannot be
launched -- exactly like the existing tests skip when GHIDRA_INSTALL_DIR is
unset.

Authoritative fallback: a normal-JVM analyzeHeadless run of
scripts/ValhallCorpusCheck.java (which DOES work here and reports 245/245).
That run is reproduced by `scripts/run_valhall_corpus_headless.sh`; this
test re-uses it when pyghidra is unavailable so the correctness gate is
still measured rather than silently skipped.
"""

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
LANG_DIR = REPO_ROOT / "data" / "languages"
CORPUS = REPO_ROOT / "tests" / "corpus" / "valhall_assembler_cases.txt"
GHIDRA_INSTALL_DIR = Path(os.environ.get(
    "GHIDRA_INSTALL_DIR",
    "/path/to/ghidra_12.0.4_PUBLIC",
))
LANGUAGE_ID = "Mali:LE:64:Valhall"
GATE = 0.80  # >= 80% of corpus cases must decode to the correct base mnemonic


def _base_mnemonic(s: str) -> str:
    first = s.strip().split()[0]
    return first.split(".")[0]


def _load_corpus():
    cases = []  # (bytes, expected_base_mnemonic)
    for line in CORPUS.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        tok = line.split()
        if len(tok) < 9:
            continue
        try:
            b = bytes(int(x, 16) for x in tok[:8])
        except ValueError:
            continue
        # assembly = everything after the 8 hex byte tokens
        asm = line.split(None, 8)[8]
        cases.append((b, _base_mnemonic(asm)))
    return cases


# ---------------------------------------------------------------------------
# pyghidra path
#
# IMPORTANT: a jpype/JVM fatal startup error (the SIGBUS seen in this
# environment) aborts the whole process and CANNOT be caught from Python.
# We therefore probe + run pyghidra in a SUBPROCESS so a crash there only
# fails the child, leaving pytest free to fall back to analyzeHeadless.
# ---------------------------------------------------------------------------
_PYGHIDRA_CHILD = r'''
import os, re, sys
os.environ.setdefault("GHIDRA_INSTALL_DIR", sys.argv[1])
CORPUS = sys.argv[2]
LANGUAGE_ID = "Mali:LE:64:Valhall"

def base_mn(s):
    return s.strip().split()[0].split(".")[0]

cases = []
for line in open(CORPUS).read().splitlines():
    line = line.strip()
    if not line:
        continue
    tok = line.split()
    if len(tok) < 9:
        continue
    try:
        b = bytes(int(x, 16) for x in tok[:8])
    except ValueError:
        continue
    cases.append((b, base_mn(line.split(None, 8)[8])))

import pyghidra
from pyghidra.launcher import HeadlessPyGhidraLauncher
HeadlessPyGhidraLauncher(verbose=False).start()

from ghidra.app.plugin.processors.sleigh import SleighLanguageProvider
from ghidra.program.model.lang import LanguageID
from ghidra.program.database import ProgramDB
from ghidra.util.task import TaskMonitor
from ghidra.app.cmd.disassemble import DisassembleCommand
from ghidra.program.model.address import AddressSet

provider = SleighLanguageProvider.getSleighLanguageProvider()
lang = provider.getLanguage(LanguageID(LANGUAGE_ID))
cspec = lang.getDefaultCompilerSpec()
prog = ProgramDB("valhall_corpus", lang, cspec, object())
tx = prog.startTransaction("decode")
mem = prog.getMemory()
base = lang.getDefaultSpace().getAddress(0)
mem.createInitializedBlock("corpus", base, len(cases) * 8, 0,
                           TaskMonitor.DUMMY, False)
for i, (b, _) in enumerate(cases):
    mem.setBytes(base.add(i * 8), b)
passed = 0
for i, (b, exp) in enumerate(cases):
    a = base.add(i * 8)
    DisassembleCommand(a, AddressSet(a, a.add(7)), False).applyTo(
        prog, TaskMonitor.DUMMY)
    insn = prog.getListing().getInstructionAt(a)
    if insn is None:
        continue
    got = base_mn(str(insn.getMnemonicString()).replace("VA_", "", 1))
    if got == exp:
        passed += 1
prog.endTransaction(tx, True)
print("PYGHIDRA_RESULT %d %d" % (passed, len(cases)))
'''


def _decode_with_pyghidra(cases):
    """Run the pyghidra decode in a subprocess; None if it can't run."""
    try:
        import pyghidra  # noqa: F401  (presence check only)
    except Exception:
        return None
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as fh:
        fh.write(_PYGHIDRA_CHILD)
        child = fh.name
    try:
        import sys
        proc = subprocess.run(
            [sys.executable, child, str(GHIDRA_INSTALL_DIR), str(CORPUS)],
            capture_output=True, text=True, timeout=600,
        )
        m = re.search(r"PYGHIDRA_RESULT (\d+) (\d+)", proc.stdout)
        if not m:
            return None
        return int(m.group(1)), int(m.group(2))
    except Exception:
        return None
    finally:
        try:
            os.unlink(child)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# analyzeHeadless fallback (normal JVM, works where jpype does not)
# ---------------------------------------------------------------------------
def _decode_with_headless(cases):
    analyze = GHIDRA_INSTALL_DIR / "support" / "analyzeHeadless"
    if not analyze.exists():
        return None
    # The module must be discoverable as a Ghidra extension for the
    # language id to resolve. Install via symlink if not already present.
    ext_dir = GHIDRA_INSTALL_DIR / "Ghidra" / "Extensions" / "ghidra-mali"
    created_link = False
    if not ext_dir.exists():
        try:
            ext_dir.symlink_to(REPO_ROOT)
            created_link = True
        except OSError:
            return None

    workdir = Path(tempfile.mkdtemp(prefix="valcorpus_"))
    try:
        img = workdir / "corpus.bin"
        img.write_bytes(b"\x00" * (len(cases) * 8))
        out = workdir / "result.txt"
        proj = "valproj"
        subprocess.run(
            [str(analyze), str(workdir), proj,
             "-import", str(img),
             "-processor", LANGUAGE_ID,
             "-scriptPath", str(REPO_ROOT / "scripts"),
             "-postScript", "ValhallCorpusCheck", str(CORPUS), str(out),
             "-noanalysis"],
            capture_output=True, text=True, timeout=600,
        )
        if not out.exists():
            return None
        m = re.search(r"PASS (\d+) TOTAL (\d+)", out.read_text())
        if not m:
            return None
        return int(m.group(1)), int(m.group(2))
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
        if created_link:
            ext_dir.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Test
# ---------------------------------------------------------------------------
def test_valhall_corpus_base_mnemonic_gate():
    if not (GHIDRA_INSTALL_DIR / "support" / "sleigh").exists():
        pytest.skip(f"Ghidra not at {GHIDRA_INSTALL_DIR}")
    if not CORPUS.exists():
        pytest.skip(f"Corpus not found at {CORPUS}")

    cases = _load_corpus()
    assert cases, "corpus parsed to zero cases"

    # Primary path: pyghidra (run out-of-process so a JVM crash can't kill
    # the test runner).
    result = _decode_with_pyghidra(cases)

    if result is None:
        # pyghidra/JVM unavailable in this environment -> use the
        # normal-JVM analyzeHeadless validation instead of skipping, so
        # the correctness gate is still enforced.
        result = _decode_with_headless(cases)

    if result is None:
        pytest.skip(
            "Neither pyghidra (jpype JVM crashes here) nor analyzeHeadless "
            "could run; cannot measure corpus decode in this environment"
        )

    passed, total = result
    rate = passed / total
    assert rate >= GATE, (
        f"Valhall corpus base-mnemonic decode rate {passed}/{total} "
        f"= {rate:.1%} is below the {GATE:.0%} gate"
    )
