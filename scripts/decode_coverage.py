#!/usr/bin/env python3
"""Track decode coverage of instructions in ARM Mali GPU shader binaries.

There is no public, stable container format for Mali shader binaries —
Panfrost / ARM's proprietary stack embeds them in Vulkan / GLES
pipeline objects. For now this script treats every .bin file as a raw
stream of 32-bit instruction words (the SLEIGH module's working
alignment) and looks up the high byte against docs/opcodes.csv.

This is correct for the M1 UNVALIDATED Bifrost scalar-slot model
defined in mali_alu.sinc / mali_flow.sinc, where each constructor is
keyed on `alu_op = (24,31)`. As M2 work fills in real Bifrost
tuple-stripe decoding the script will need to be replaced with a
generation-aware walker.

Usage:
    python3 decode_coverage.py [tests/corpus/]
    python3 decode_coverage.py --csv-output
"""

import argparse
import csv
import os
import struct
import sys


def load_opcode_table(csv_path):
    """Load known opcodes from docs/opcodes.csv (high-byte / opcode_hex)."""
    opcodes = {}
    if not os.path.exists(csv_path):
        return opcodes
    with open(csv_path, newline='') as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                opc = int(row['opcode_hex'], 16)
                opcodes[opc] = row['mnemonic']
            except (ValueError, KeyError):
                continue
    return opcodes


def walk_instructions(data):
    """Yield (offset, high_byte) for each 32-bit little-endian word."""
    pos = 0
    while pos + 4 <= len(data):
        word = struct.unpack_from('<I', data, pos)[0]
        high = (word >> 24) & 0xFF
        yield (pos, high)
        pos += 4


def analyze_file(filepath, opcode_table):
    try:
        with open(filepath, 'rb') as f:
            data = f.read()
    except OSError:
        return None
    total = 0
    decoded = 0
    unknown_opcodes = set()
    for _pos, opc in walk_instructions(data):
        total += 1
        if opc in opcode_table:
            decoded += 1
        else:
            unknown_opcodes.add(opc)
    return (os.path.basename(filepath), total, decoded, unknown_opcodes)


def main():
    parser = argparse.ArgumentParser(
        description='Track decode coverage of ARM Mali shader binaries.')
    parser.add_argument('directory', nargs='?', default='tests/corpus',
                        help='Directory containing .bin files (default: tests/corpus)')
    parser.add_argument('--csv-output', action='store_true',
                        help='Output results as CSV')
    parser.add_argument('--opcodes', default=None,
                        help='Path to opcodes.csv (default: docs/opcodes.csv)')
    args = parser.parse_args()

    script_dir = os.path.dirname(os.path.abspath(__file__))
    project_dir = os.path.dirname(script_dir)

    opcodes_path = args.opcodes or os.path.join(project_dir, 'docs', 'opcodes.csv')
    opcode_table = load_opcode_table(opcodes_path)
    if not opcode_table:
        print(f"Warning: No opcodes loaded from {opcodes_path}", file=sys.stderr)

    search_dir = args.directory
    if not os.path.isabs(search_dir):
        search_dir = os.path.join(project_dir, search_dir)

    if not os.path.isdir(search_dir):
        print(f"Error: directory not found: {search_dir}", file=sys.stderr)
        sys.exit(1)

    bin_files = sorted(f for f in os.listdir(search_dir) if f.endswith('.bin'))
    if not bin_files:
        print(f"No .bin files found in {search_dir}", file=sys.stderr)
        sys.exit(0)

    grand_total = 0
    grand_decoded = 0
    results = []

    for fname in bin_files:
        result = analyze_file(os.path.join(search_dir, fname), opcode_table)
        if result is None:
            continue
        name, total, decoded, unknown = result
        if total == 0:
            continue
        rate = 100.0 * decoded / total
        results.append((name, total, decoded, rate, unknown))
        grand_total += total
        grand_decoded += decoded

    if args.csv_output:
        writer = csv.writer(sys.stdout)
        writer.writerow(['file', 'total_instructions', 'decoded', 'unknown', 'decode_rate_pct'])
        for name, total, decoded, rate, _unknown in results:
            writer.writerow([name, total, decoded, total - decoded, f'{rate:.1f}'])
        if grand_total > 0:
            writer.writerow(['TOTAL', grand_total, grand_decoded,
                             grand_total - grand_decoded,
                             f'{100.0 * grand_decoded / grand_total:.1f}'])
    else:
        print(f"Decode Coverage Report")
        print(f"Opcodes table: {len(opcode_table)} known opcodes from {opcodes_path}")
        print(f"{'=' * 72}")
        print(f"{'File':<40s} {'Total':>6s} {'Known':>6s} {'Unk':>5s} {'Rate':>7s}")
        print(f"{'-' * 72}")
        for name, total, decoded, rate, _unknown in results:
            unk = total - decoded
            print(f"{name:<40s} {total:>6d} {decoded:>6d} {unk:>5d} {rate:>6.1f}%")
        print(f"{'=' * 72}")
        if grand_total > 0:
            grand_rate = 100.0 * grand_decoded / grand_total
            grand_unk = grand_total - grand_decoded
            print(f"{'OVERALL':<40s} {grand_total:>6d} {grand_decoded:>6d} "
                  f"{grand_unk:>5d} {grand_rate:>6.1f}%")
        else:
            print("No instructions found in any Mali shader files.")

        all_unknown = set()
        for _, _, _, _, unknown in results:
            all_unknown |= unknown
        if all_unknown:
            print(f"\nUnknown opcode bytes encountered: "
                  f"{', '.join(f'0x{o:02X}' for o in sorted(all_unknown))}")


if __name__ == '__main__':
    main()
