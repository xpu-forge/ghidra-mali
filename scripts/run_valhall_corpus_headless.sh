#!/usr/bin/env bash
# Validate the compiled Valhall SLEIGH grammar against Mesa's assembler
# corpus using analyzeHeadless (normal JVM launch). Reports
# "PASS <n> TOTAL <m> DECODED <d>".
#
# This is the working validation path in environments where pyghidra's
# jpype-embedded JVM crashes on startup (SIGBUS in CodeHeap::allocate).
#
# Usage: GHIDRA_INSTALL_DIR=/path/to/ghidra scripts/run_valhall_corpus_headless.sh
set -euo pipefail

GHIDRA="${GHIDRA_INSTALL_DIR:-/path/to/ghidra_12.0.4_PUBLIC}"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
CORPUS="$REPO/tests/corpus/valhall_assembler_cases.txt"

# Make the module discoverable as a Ghidra extension (idempotent symlink).
EXT="$GHIDRA/Ghidra/Extensions/ghidra-mali"
[ -e "$EXT" ] || ln -s "$REPO" "$EXT"

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

N=$(grep -cE '^[0-9a-fA-F]{2} ' "$CORPUS")
python3 -c "open('$WORK/corpus.bin','wb').write(b'\x00'*($N*8))"

"$GHIDRA/support/analyzeHeadless" "$WORK" valproj \
    -import "$WORK/corpus.bin" \
    -processor Mali:LE:64:Valhall \
    -scriptPath "$REPO/scripts" \
    -postScript ValhallCorpusCheck "$CORPUS" "$WORK/result.txt" \
    -noanalysis 2>&1 | grep -E "PASS|DECODED|OPPASS|Language:" || true

echo "=== result ==="
cat "$WORK/result.txt"
