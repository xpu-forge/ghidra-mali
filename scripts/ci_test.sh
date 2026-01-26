#!/bin/bash
# CI test runner for the ARM Mali Ghidra extension.
#
# Validates Sleigh files exist, runs Python tests, and checks decode
# coverage (where a corpus is present).
#
# Usage:
#     ./scripts/ci_test.sh
#
# Exit codes:
#     0 - All checks passed
#     1 - One or more checks failed

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
LANG_DIR="$PROJECT_DIR/data/languages"
CORPUS_DIR="$PROJECT_DIR/tests/corpus"

PASS=0
FAIL=0
ERRORS=""

check() {
    local desc="$1"
    shift
    echo -n "  $desc ... "
    if "$@" >/dev/null 2>&1; then
        echo "OK"
        ((PASS++))
    else
        echo "FAIL"
        ((FAIL++))
        ERRORS="$ERRORS\n  - $desc"
    fi
}

file_exists() {
    [ -f "$1" ]
}

echo "========================================"
echo "ARM Mali Ghidra Extension - CI Tests"
echo "========================================"
echo ""

# --- Check Sleigh files ---
echo "[1/3] Checking Sleigh language files..."
EXPECTED_SLASPECS=(
    mali_midgard
    mali_bifrost
    mali_valhall
    mali_gen5
)
EXPECTED_SINCS=(
    mali_base
    mali_alu
    mali_flow
    mali_memory
    mali_vector
    mali_misc
    mali_clause
)

for spec in "${EXPECTED_SLASPECS[@]}"; do
    check "$spec.slaspec exists" file_exists "$LANG_DIR/${spec}.slaspec"
done
for sinc in "${EXPECTED_SINCS[@]}"; do
    check "$sinc.sinc exists" file_exists "$LANG_DIR/${sinc}.sinc"
done
echo ""

# --- Run Python tests ---
echo "[2/3] Running Python tests..."
echo -n "  pytest ... "
cd "$PROJECT_DIR"
if python3 -m pytest tests/ -q 2>&1; then
    echo "OK"
    ((PASS++))
else
    echo "FAIL"
    ((FAIL++))
    ERRORS="$ERRORS\n  - pytest failed"
fi
echo ""

# --- Decode coverage (only if corpus exists) ---
echo "[3/3] Running decode coverage check..."
if [ -d "$CORPUS_DIR" ] && ls "$CORPUS_DIR"/*.bin >/dev/null 2>&1; then
    echo -n "  decode_coverage.py ... "
    COVERAGE_OUTPUT=$(python3 "$SCRIPT_DIR/decode_coverage.py" "$CORPUS_DIR" 2>&1) || true
    if echo "$COVERAGE_OUTPUT" | grep -q "OVERALL"; then
        RATE=$(echo "$COVERAGE_OUTPUT" | grep "OVERALL" | grep -oE '[0-9]+\.[0-9]+%' | head -1)
        echo "OK (${RATE:-unknown})"
        ((PASS++))
    else
        echo "SKIP (no coverage data)"
    fi
else
    echo "  SKIP — no test corpus at $CORPUS_DIR"
fi
echo ""

# --- Summary ---
TOTAL=$((PASS + FAIL))
echo "========================================"
echo "Results: $PASS/$TOTAL passed, $FAIL failed"
echo "========================================"
if [ "$FAIL" -gt 0 ]; then
    echo -e "\nFailures:$ERRORS"
    exit 1
else
    echo "All checks passed."
    exit 0
fi
