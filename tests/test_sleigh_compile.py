"""Smoke test: every Mali slaspec compiles cleanly under `sleigh -a`."""

import subprocess


def test_sleigh_compiles_cleanly(ghidra_install_dir, sleigh_languages_dir):
    result = subprocess.run(
        [str(ghidra_install_dir / "support" / "sleigh"),
         "-a", str(sleigh_languages_dir)],
        capture_output=True, text=True, timeout=180,
    )
    assert result.returncode == 0, (
        f"sleigh -a failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}"
    )
    # Confirm all four Mali variants were produced.
    assert "4 languages successfully compiled" in result.stdout, (
        f"Expected '4 languages successfully compiled' in stdout. "
        f"Got:\n{result.stdout}"
    )
