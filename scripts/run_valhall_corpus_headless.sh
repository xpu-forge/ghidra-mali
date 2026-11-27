#!/usr/bin/env bash
# Validate the compiled Valhall SLEIGH grammar against Mesa's assembler
# corpus using analyzeHeadless (normal JVM launch). Reports
# "PASS <n> TOTAL <m> DECODED <d>".
#
# This is the working validation path in environments where pyghidra's
# jpype-embedded JVM crashes on startup (SIGBUS in CodeHeap::allocate).
#
# The corpus is not shipped with this repository; MESA_DIR must point at a
# local Mesa source checkout.
#
# Usage: GHIDRA_INSTALL_DIR=/path/to/ghidra MESA_DIR=/path/to/mesa \
#            scripts/run_valhall_corpus_headless.sh
set -euo pipefail

if [ -z "${GHIDRA_INSTALL_DIR:-}" ]; then
    echo "error: GHIDRA_INSTALL_DIR is not set" >&2
    exit 2
fi
if [ -z "${MESA_DIR:-}" ]; then
    echo "error: MESA_DIR is not set (point it at a local Mesa source checkout)" >&2
    exit 2
fi
GHIDRA="$GHIDRA_INSTALL_DIR"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
CORPUS=""
for rel in src/panfrost/compiler/bifrost/valhall/test/assembler-cases.txt \
           src/panfrost/valhall/test/assembler-cases.txt; do
    if [ -f "$MESA_DIR/$rel" ]; then
        CORPUS="$MESA_DIR/$rel"
        break
    fi
done
if [ -z "$CORPUS" ]; then
    echo "error: Valhall assembler-cases.txt not found under $MESA_DIR" >&2
    exit 2
fi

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
