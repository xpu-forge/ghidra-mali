#!/usr/bin/env python3
"""Analyze opcode frequency distribution across ARM Mali shader binaries.

For each .bin file in a directory, walk it as a stream of 32-bit
little-endian words and report the frequency of the high byte
(`alu_op` in mali_alu.sinc). Mnemonic names come from docs/opcodes.csv.

Usage:
    python3 opcode_frequency.py [tests/corpus/]
    python3 opcode_frequency.py --csv
    python3 opcode_frequency.py --top 30
"""

import argparse
import csv
import os
import struct
import sys
from collections import Counter


def load_opcode_names(project_dir):
    names = {}
    csv_path = os.path.join(project_dir, 'docs', 'opcodes.csv')
    if not os.path.exists(csv_path):
        return names
    with open(csv_path, newline='') as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                opc = int(row['opcode_hex'], 16)
                names[opc] = row['mnemonic']
            except (ValueError, KeyError):
                continue
    return names


def extract_opcodes(data):
    """Walk data as 32-bit little-endian words, yield high-byte opcodes."""
    opcodes = []
    pos = 0
    while pos + 4 <= len(data):
        word = struct.unpack_from('<I', data, pos)[0]
        opcodes.append((word >> 24) & 0xFF)
        pos += 4
    return opcodes


def main():
    parser = argparse.ArgumentParser(
        description='Analyze opcode frequency in ARM Mali shader binaries.')
    parser.add_argument('directory', nargs='?', default='tests/corpus',
                        help='Directory containing .bin files (default: tests/corpus)')
    parser.add_argument('--csv', action='store_true', help='Output as CSV')
    parser.add_argument('--top', type=int, default=20,
                        help='Show top N most common opcodes (default: 20)')
    args = parser.parse_args()

    script_dir = os.path.dirname(os.path.abspath(__file__))
    project_dir = os.path.dirname(script_dir)

    opcode_names = load_opcode_names(project_dir)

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

    overall = Counter()
    file_count = 0

    for fname in bin_files:
        filepath = os.path.join(search_dir, fname)
        try:
            with open(filepath, 'rb') as f:
                data = f.read()
        except OSError:
            continue
        ops = extract_opcodes(data)
        if not ops:
            continue
        file_count += 1
        overall.update(ops)

    if args.csv:
        writer = csv.writer(sys.stdout)
        writer.writerow(['opcode_hex', 'mnemonic', 'count', 'percentage'])
        total = sum(overall.values())
        for opc, count in overall.most_common():
            name = opcode_names.get(opc, '???')
            pct = 100.0 * count / total if total else 0
            writer.writerow([f'0x{opc:02X}', name, count, f'{pct:.2f}'])
        return

    total = sum(overall.values())
    print(f"Opcode Frequency Report")
    print(f"  Files analyzed: {file_count} Mali shader binaries")
    print(f"  Total 32-bit words: {total}")
    print(f"  Unique high-byte opcodes: {len(overall)}")
    print()

    print(f"Top {args.top} opcodes (overall):")
    print(f"  {'Opcode':<8s} {'Mnemonic':<14s} {'Count':>8s} {'Pct':>7s}")
    print(f"  {'-' * 40}")
    for opc, count in overall.most_common(args.top):
        name = opcode_names.get(opc, '???')
        pct = 100.0 * count / total if total else 0
        print(f"  0x{opc:02X}     {name:<14s} {count:>8d} {pct:>6.1f}%")


if __name__ == '__main__':
    main()
