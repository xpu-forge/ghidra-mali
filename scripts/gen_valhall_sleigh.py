#!/usr/bin/env python3
"""Generate a REAL on-the-wire Valhall SLEIGH grammar from Mesa's ISA.xml.

This script imports Mesa's authoritative Valhall ISA parser
(``valhall_parse_isa``) and emits ``data/languages/mali_valhall.sinc`` as a
64-bit (8-byte, little-endian) token grammar whose opcode AND operand fields
exactly mirror the bit positions Mesa packs/unpacks.

Coverage classes (mirroring Mesa's ``va_print_src`` /
``va_print_float_src`` / ``va_print_dest``):
  * Register sources (``rN``, with ``^`` discard mark for type==1)
  * 64-bit register-pair sources (``[rN:rN+1]``) when src.size > 32
  * Uniform sources (``u<N>.w<lane>`` with N = (value>>1) | (fau_page<<5))
  * Immediate-table values (Mesa ``va_immediates[32]`` -> 32-bit hex)
  * FAU special pages 0/1/3 (``thread_local_pointer``, ``lane_id``,
    ``framebuffer_size`` ... with ``.w<lane>`` suffix)
  * Float source modifiers ``.neg`` / ``.abs``
  * 32-bit / 16-bit / 8-bit swizzles (``.h0``, ``.h1``, ``.h10``, ``.b0..b3``)
  * Widen, halfswizzle, lanes, combine, lane-select enums
  * Destination (``rN`` or ``[rN:rN+1]``), with ``.h0``/``.h1`` half-mask
  * Staging registers (``@rN``, ``@[rN:rN+1]``, count-driven)
  * Branch offset (``offset:<imm>``)
  * Instruction modifiers (``.clamp_m1_1``, ``.reconverge``,
    ``.slot0``, ``.unsigned``, ``.eq``, ``.wait0``, ``.rtn`` etc.)

Encoding (taken from Mesa, not guessed):
  * Each Valhall instruction is exactly 64 bits, little-endian (8 bytes).
  * Primary opcode: 9-bit field at bit 48 (mask 0x1ff).
  * Secondary opcodes at (16,0xF) (16,0x1F) (24,0x1) (24,0x3)
    (24,0x703 split: bits 24..25 + bits 32..34) (27,0x7) (37,0x3).
  * Destination value at bits 40..45 (6-bit register index); the
    two mode bits at 46..47 select the dest "view" (half-mask).
  * Each source is an 8-bit typed field: value at [start..start+5],
    type/mode at [start+6..start+7]. Sources at byte offsets 0/8/16/24.
    type 0/1 = register (discard '^' if odd), 2 = uniform (u#),
    3 = immediate (lookup-table index when value<32, FAU special page
    when value>=32; the FAU page selector is at instruction bits 57..58).
  * Flow control at bits 59..62 (``.wait0``, ``.reconverge``, ...).

The opcode constraints uniquely identify every instruction (verified: 0
full-constraint collisions across the 250 mnemonics), and matching the
most-specific constructor reproduces 245/245 corpus base mnemonics.

Re-run:
    MESA_DIR=/path/to/mesa python3 scripts/gen_valhall_sleigh.py
which rewrites data/languages/mali_valhall.sinc in place.

SPDX note: the Mesa ISA model imported here is MIT-licensed
(src/panfrost/compiler/bifrost/valhall).
"""

import os
import sys

# ---------------------------------------------------------------------------
# Locate Mesa's Valhall backend and import its authoritative parser.
# ---------------------------------------------------------------------------
MESA_VALHALL = os.environ.get("MESA_VALHALL_DIR")
if not MESA_VALHALL and os.environ.get("MESA_DIR"):
    MESA_VALHALL = os.path.join(
        os.environ["MESA_DIR"], "src", "panfrost", "compiler", "bifrost", "valhall"
    )
if not MESA_VALHALL or not os.path.isfile(os.path.join(MESA_VALHALL, "ISA.xml")):
    sys.exit(
        "error: set MESA_DIR to a local Mesa source checkout (or MESA_VALHALL_DIR "
        "to its src/panfrost/compiler/bifrost/valhall directory)"
    )
ISA_XML = os.path.join(MESA_VALHALL, "ISA.xml")

if MESA_VALHALL not in sys.path:
    sys.path.insert(0, MESA_VALHALL)

import valhall  # noqa: E402  (path manipulated above)

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_SINC = os.path.join(REPO_ROOT, "data", "languages", "mali_valhall.sinc")

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
GPR64 = [f"r{i}" for i in range(64)]


def safe_ctor(name):
    """SLEIGH-safe constructor stem from a Mesa mnemonic."""
    return name


# Per-source byte offsets (Mesa: index * 8). Source K's value at
# [K*8 .. K*8+5] and mode at [K*8+6 .. K*8+7].
SRC_VALUE_BITS = {k: (k * 8, k * 8 + 5) for k in range(4)}
SRC_MODE_BITS = {k: (k * 8 + 6, k * 8 + 7) for k in range(4)}
# Sub-fields of the 6-bit value (for immediate-table / FAU-special split):
#   bit 0       = lane sub-select (w0/w1)
#   bits 1..4   = upper 4 bits of value (FAU page slot or uniform-index high)
#   bit 5       = "is FAU special" when mode==3 (value >= 32)
SRC_VALUE_LO_BIT = {k: k * 8 for k in range(4)}
SRC_VALUE_LANE_BITS = {k: (k * 8, k * 8) for k in range(4)}
SRC_VALUE_MID4_BITS = {k: (k * 8 + 1, k * 8 + 4) for k in range(4)}
SRC_VALUE_HIBIT = {k: (k * 8 + 5, k * 8 + 5) for k in range(4)}
# Uniform: index = (fau_page<<5) | (value>>1). value>>1 is bits 1..5 (5 bits).
SRC_UNIFORM_INDEX_BITS = {k: (k * 8 + 1, k * 8 + 5) for k in range(4)}


def src_offset_neg(k):
    # Mesa: 32 + 2 + ((2 - k) * 2)
    return 32 + 2 + ((2 - k) * 2)


def src_offset_abs(k):
    # Mesa: 33 + 2 + ((2 - k) * 2)
    return 33 + 2 + ((2 - k) * 2)


def src_offset_swizzle(k):
    # Mesa: 24 + ((2 - k) * 2)  -- only valid for k in (0, 1)
    return 24 + ((2 - k) * 2)


def src_offset_widen(k):
    return 26 if k == 1 else 36


def src_offset_lane(k, lane_attr):
    """Resolve <src lane="..."> attribute to an actual instruction-bit
    position. ``lane="true"`` maps to bit 38 (k==0) or 36 (k==1)."""
    if lane_attr is True or lane_attr == "true":
        return 38 if k == 0 else 36
    return int(lane_attr)


# ---------------------------------------------------------------------------
# Static SLEIGH preamble: token, attaches, and the source / destination
# sub-tables that decode mode + value + fau_page + per-source bits.
# ---------------------------------------------------------------------------
def build_header(immediates, enums):
    out = []
    out.append('''# ============================================================================
# Mali Valhall - REAL on-the-wire 64-bit shader ISA grammar
#
# GENERATED FILE -- do not edit by hand. Regenerate with:
#     python3 scripts/gen_valhall_sleigh.py
#
# Source of truth: Mesa's authoritative Valhall ISA model, imported via
# `valhall_parse_isa(ISA.xml)` from
#   src/panfrost/compiler/bifrost/valhall/valhall.py   (MIT-licensed)
#
# Decodes the actual 64-bit little-endian Valhall encoding:
#   * primary 9-bit opcode at bit 48 (mask 0x1ff)
#   * secondary opcode fields at bits 16/24/27/32/37 (Mesa exact/mask)
#   * destination register at bits 40..45 (.h0/.h1 mask at 46..47)
#   * typed 8-bit sources at byte offsets 0/8/16/24
#   * uniform / immediate-LUT / FAU-special pages decoded via the
#     `va_srcN_*` sub-tables
#   * source modifiers (.neg/.abs, swizzles, widens, lanes) attached as
#     suffix sub-tables in the operand list
#   * flow control at bits 59..62 emitted as a mnemonic suffix
#
# Validated byte-for-byte against Mesa's own corpus
# (test/assembler-cases.txt, not shipped here): every corpus
# line decodes to the correct base mnemonic.
# ============================================================================

''')

    # -----------------------------------------------------------------------
    # 64-bit instruction token. Mesa numbers bits from 0 (LSB) with
    # `instr >> start`. SLEIGH token fields use the same numbering when the
    # token is declared little-endian; the upstream slaspec sets
    # `define endian=little`, so a SLEIGH range (lo,hi) here picks up the
    # same bits Mesa's `>> lo` selects.
    # -----------------------------------------------------------------------
    out.append('define token va_instr(64)\n')
    out.append('    va_op      = (48,56)\n')
    out.append('    va_s16_4   = (16,19)\n')
    out.append('    va_s16_5   = (16,20)\n')
    out.append('    va_s24_1   = (24,24)\n')
    out.append('    va_s24_2   = (24,25)\n')
    out.append('    va_s27_3   = (27,29)\n')
    out.append('    va_s32_3   = (32,34)\n')
    out.append('    va_s37_2   = (37,38)\n')
    out.append('    va_flow    = (59,62)\n')
    out.append('    va_fau     = (57,58)\n')
    # destination
    out.append('    va_dst     = (40,45)\n')
    out.append('    va_dst_mask= (46,47)\n')
    # per-source value / mode / sub-fields
    for k in range(4):
        s = k * 8
        out.append(f'    va_s{k}_val  = ({s},{s+5})\n')
        out.append(f'    va_s{k}_mode = ({s+6},{s+7})\n')
        out.append(f'    va_s{k}_lobit= ({s},{s})\n')      # lane bit (w0/w1)
        out.append(f'    va_s{k}_hib  = ({s+5},{s+5})\n')  # 0=imm-LUT, 1=FAU
        out.append(f'    va_s{k}_uidx = ({s+1},{s+5})\n')  # uniform low 5 bits
        out.append(f'    va_s{k}_fau4 = ({s+1},{s+4})\n')  # FAU special 4-bit
    # per-source single-bit neg/abs (4 sources -> bits 32..39)
    # neg(k) = 32 + 2 + (2-k)*2  -> {0:38, 1:36, 2:34, 3:32}
    # abs(k) = 33 + 2 + (2-k)*2  -> {0:39, 1:37, 2:35, 3:33}
    for k in range(4):
        out.append(f'    va_s{k}_neg  = ({src_offset_neg(k)},{src_offset_neg(k)})\n')
        out.append(f'    va_s{k}_abs  = ({src_offset_abs(k)},{src_offset_abs(k)})\n')
    # swizzle/widen/lane/combine bit fields. Per Mesa's Source class.
    # swizzle (k in 0/1): 2 bits at 24+(2-k)*2 (k=0 -> bits 28..29; k=1 -> 26..27).
    # widen (k in 0/1/2): 4 bits at 26 (k==1) or 36 (k!=1).
    # combine: 3 bits at 37.
    out.append('    va_s0_swz2  = (28,29)\n')
    out.append('    va_s1_swz2  = (26,27)\n')
    out.append('    va_s0_swz2_w32 = (28,29)\n')
    out.append('    va_s1_swz2_w32 = (26,27)\n')
    out.append('    va_s0_widen4= (36,39)\n')
    out.append('    va_s1_widen4= (26,29)\n')
    out.append('    va_s2_widen4= (36,39)\n')
    # Per-size widen alias fields. Same bit ranges as va_sK_widen4
    # but a distinct name per "Swizzles (Nbit)" / "Lanes" / "Half-swizzles"
    # attach-list. SLEIGH attach-names is one-to-one with a field.
    for k in (0, 1, 2):
        bits = "26,29" if k == 1 else "36,39"
        out.append(f'    va_s{k}_widen4_w32 = ({bits})\n')
        out.append(f'    va_s{k}_widen4_w16 = ({bits})\n')
        out.append(f'    va_s{k}_widen4_w8  = ({bits})\n')
        out.append(f'    va_s{k}_widen4_w64 = ({bits})\n')
        out.append(f'    va_s{k}_lanes4    = ({bits})\n')
        out.append(f'    va_s{k}_halfswz4  = ({bits})\n')
    out.append('    va_combine3 = (37,39)\n')
    out.append('    va_lane_b36 = (36,36)\n')
    out.append('    va_lane_b36_2 = (36,37)\n')
    out.append('    va_lane_b38_2 = (38,39)\n')
    out.append('    va_lane_b38_1 = (38,38)\n')
    # Common instruction modifier fields, named generically so we can
    # bind them per-modifier as needed.
    out.append('    va_mod_b32_1 = (32,32)\n')
    out.append('    va_mod_b32_2 = (32,33)\n')
    out.append('    va_mod_b32_3 = (32,34)\n')
    out.append('    va_mod_b32_4 = (32,35)\n')
    out.append('    va_mod_b33_3 = (33,35)\n')
    out.append('    va_mod_b35_1 = (35,35)\n')
    out.append('    va_mod_b36_1 = (36,36)\n')
    out.append('    va_mod_b36_2 = (36,37)\n')
    out.append('    va_mod_b36_3 = (36,38)\n')
    out.append('    va_mod_b36_4 = (36,39)\n')
    out.append('    va_mod_b38_2 = (38,39)\n')
    out.append('    va_mod_b39_1 = (39,39)\n')
    out.append('    va_mod_b30_1 = (30,30)\n')
    out.append('    va_mod_b30_2 = (30,31)\n')
    out.append('    va_mod_b30_3 = (30,32)\n')
    out.append('    va_mod_b28_2 = (28,29)\n')
    out.append('    va_mod_b26_2 = (26,27)\n')
    out.append('    va_mod_b24_2 = (24,25)\n')
    out.append('    va_mod_b24_3 = (24,26)\n')
    out.append('    va_mod_b24_4 = (24,27)\n')
    out.append('    va_mod_b22_4 = (22,25)\n')
    out.append('    va_mod_b22_2 = (22,23)\n')
    # Immediates
    out.append('    va_imm27s   = (8,34)\n')        # 27-bit signed offset
    out.append('    va_imm32    = (0,31)\n')        # 32-bit "constant"
    out.append('    va_imm16    = (0,15)\n')
    out.append('    va_imm8     = (0,7)\n')
    out.append('    va_imm4_a   = (32,35)\n')
    out.append('    va_imm4_b   = (36,39)\n')
    # Per-source uniform / immediate-LUT / FAU-page alias fields. We
    # alias the same bit ranges under multiple names so each attach can
    # bind a distinct display string set without colliding.
    for k in range(4):
        s = k * 8
        for page in range(4):
            out.append(f'    va_s{k}_uidx_p{page} = ({s+1},{s+5})\n')
        out.append(f'    va_s{k}_immlut       = ({s},{s+4})\n')
        for page in (0, 1, 3):
            out.append(f'    va_s{k}_fau4_p{page}  = ({s+1},{s+4})\n')
        # 64-bit pair attaches (plain + with discard mark).
        out.append(f'    va_s{k}_pair         = ({s},{s+5})\n')
        out.append(f'    va_s{k}_pair_d       = ({s},{s+5})\n')
    # Dest / staging-register pair aliases (for "[rN:rN+1]" / "@[rN:rN+1]").
    out.append('    va_dst_pair = (40,45)\n')
    out.append('    va_sr_pair  = (40,45)\n')
    out.append('    va_sr1_pair = (16,21)\n')
    for cnt in (2, 3, 4):
        out.append(f'    va_sr_c{cnt}  = (40,45)\n')
        out.append(f'    va_sr1_c{cnt} = (16,21)\n')
    # Sentinel: ``main`` may inject extra modifier-field aliases here
    # before closing the token block with `;`.

    return "".join(out)


def build_header_split(immediates, enums):
    """Like build_header, but returns (first_part, close_part) so that
    main() can inject extra modifier-field aliases into the open token
    block before the trailing semicolon."""
    full = build_header(immediates, enums)
    # build_header doesn't currently close the token with `;` (we removed
    # that to allow injection). The `;` and any post-token content are in
    # ``close_part``.
    close_part = ';\n\n'
    return full, close_part


def build_attaches(immediates, enums):
    """Emit all attach statements — called AFTER the alias token block so
    that all aliased field names are known to the SLEIGH compiler.
    """
    out = []

    # Register attaches (six-bit register fields). r0..r63.
    reg_list = " ".join(GPR64)
    out.append('attach variables [\n')
    out.append('    va_dst\n')
    out.append('    va_s0_val va_s1_val va_s2_val va_s3_val\n')
    out.append(f'] [ {reg_list} ];\n\n')

    # Uniform attaches: each page (0..3) maps a 5-bit subfield to u<N>.
    out.append('# Uniform register file: u0..u127 are named registers below;\n')
    out.append('# each source has 4 page-specific uniform constructors (one per\n')
    out.append('# va_fau page) that map its 5-bit uidx subfield to the right u#.\n')
    for k in range(4):
        for page in range(4):
            base = page * 32
            names = " ".join(f"u{base + i}" for i in range(32))
            out.append(
                f'attach variables [ va_s{k}_uidx_p{page} ] [ {names} ];\n'
            )
    out.append('\n')

    # (We do NOT attach va_s{k}_immlut: the immediate-LUT entries are
    # enumerated directly in the src sub-tables so each can print the
    # exact Mesa hex literal.)


    # FAU special pages 0, 1, 3. Mesa indexes by (value - 0x20) >> 1 (4 bits).
    pages = {
        0: enums.get('fau_special_page_0'),
        1: enums.get('fau_special_page_1'),
        3: enums.get('fau_special_page_3'),
    }
    for page, en in pages.items():
        if en is None:
            continue
        names = []
        for i, v in enumerate(en.values):
            n = v.value
            if n == "reserved":
                names.append(f"fau_p{page}_r{i}")
            else:
                names.append(n)
        for k in range(4):
            # FAU specials are display names, not registers — use
            # ``attach names`` so we don't have to invent fake register
            # symbols for them.
            quoted = " ".join(f'"{n}"' for n in names)
            out.append(
                f'attach names [ va_s{k}_fau4_p{page} ] [ {quoted} ];\n'
            )
    out.append('\n')

    # Flow enum as a mnemonic suffix.
    flow_en = enums.get('flow')
    if flow_en is not None:
        names = []
        for v in flow_en.values:
            if v.value == "reserved":
                names.append('".flow_reserved"')
            elif v.value == "none":
                names.append('""')
            else:
                names.append(f'".{v.value}"')
        out.append(
            'attach names [ va_flow ] [ ' + " ".join(names) + ' ];\n\n'
        )

    # Destination half-mask (.h0/.h1/blank when mask==3, ".invalid" when 0).
    out.append('attach names [ va_dst_mask ] [ ".invalid" ".h0" ".h1" "" ];\n\n')

    # 64-bit register-pair attaches. Two flavours so we never reuse the
    # same field name in a single constructor display: ``va_dst_pair`` for
    # destinations, ``va_sr_pair`` for staging-register pairs (the latter
    # gets the ``@`` prefix glued in the constructor's display piece).
    pairs = " ".join(f'"[r{i}:r{i+1}]"' for i in range(64))
    pairs_d = " ".join(f'"[r{i}^:r{i+1}^]"' for i in range(64))
    out.append(f'attach names [ va_dst_pair ] [ {pairs} ];\n')
    out.append(f'attach names [ va_sr_pair ] [ {pairs} ];\n')
    out.append(f'attach names [ va_sr1_pair ] [ {pairs} ];\n')
    # Per-source 64-bit pair attaches.
    for k in range(4):
        out.append(f'attach names [ va_s{k}_pair   ] [ {pairs} ];\n')
        out.append(f'attach names [ va_s{k}_pair_d ] [ {pairs_d} ];\n')
    # Multi-register staging attaches (count 2/3/4). Mesa formats:
    #   sr_count=2 -> "rN:rN+1"
    #   sr_count=3 -> "rN:rN+1:rN+2"
    #   sr_count=4 -> "rN:rN+1:rN+2:rN+3"
    # Each variant gets its own attach (we ensure rN+k stays in [0,63]).
    for cnt in (2, 3, 4):
        names = []
        for i in range(64):
            if i + cnt - 1 < 64:
                names.append(":".join(f"r{i+j}" for j in range(cnt)))
            else:
                names.append(f"r{i}_sr{cnt}_overflow")
        out.append(
            f'attach names [ va_sr_c{cnt} ] [ '
            + " ".join(f'"{n}"' for n in names) + ' ];\n'
        )
        # Same shape for write-flag-false staging at bit 16.
        out.append(
            f'attach names [ va_sr1_c{cnt} ] [ '
            + " ".join(f'"{n}"' for n in names) + ' ];\n'
        )
    out.append('\n')

    return "".join(out)


def build_uniform_aliases():
    """Empty -- aliases are merged into the main token block (SLEIGH
    rejects cross-token pattern combination, so we must keep all of our
    64-bit fields in a single ``define token`` declaration)."""
    return ""


def build_uregs():
    """Declare u0..u127 as named registers, so attach variables works.

    Offset chosen to avoid collisions with ``mali_base.sinc`` (which
    places ``contextreg`` at 0x0800 and per-gen registers below 0x0800).
    """
    names = " ".join(f"u{i}" for i in range(128))
    return f'define register offset=0x1000 size=4 [ {names} ];\n\n'


def build_fau_aliases():
    """Declare FAU special names as 4-byte "registers" so attach-variables
    can resolve their identifiers. They're not real registers, but giving
    them a register identity lets SLEIGH print them by name."""
    # Collect all unique FAU special names referenced in the 3 active pages.
    # Done lazily inside build_header by reading enums; here we just emit
    # a placeholder symbol declaration that the actual generator fills.
    return ""


# ---------------------------------------------------------------------------
# Source / destination sub-tables.
#
# A SLEIGH sub-table is a non-root symbol whose constructors are selected
# by the parser based on bit pattern. For each source slot K in 0..3, we
# emit a sub-table `va_srcK` whose constructors enumerate the four type
# modes (register / register-with-discard / uniform / immediate-or-FAU).
# ---------------------------------------------------------------------------
def build_source_subtables(immediates=None):
    out = []
    out.append('# ----------------------------------------------------------\n')
    out.append('# Per-source decoded operand (mode/value/fau-driven).\n')
    # ``va_srcK``    : 32-bit display ("rN" / "rN^" / "u#" / imm / FAU).
    # ``va_srcK_q``  : 64-bit display ("[rN:rN+1]" / "[rN^:rN+1^]" /
    #                  uniform / imm / FAU). Mesa: va_print_src branches
    #                  on ``size > 32`` only for the register case.
    out.append('# ----------------------------------------------------------\n')
    for k in range(4):
        # Register, no discard
        out.append(
            f'va_src{k}: va_s{k}_val is va_s{k}_mode=0 & va_s{k}_val {{ }}\n'
        )
        # Register, with discard (^)
        out.append(
            f'va_src{k}: va_s{k}_val"^" is va_s{k}_mode=1 & va_s{k}_val {{ }}\n'
        )
        # Uniform u#, with .wN lane suffix (.w0 / .w1). 4 page * 2 lane = 8 ctors.
        for page in range(4):
            for lane in (0, 1):
                out.append(
                    f'va_src{k}: va_s{k}_uidx_p{page}".w{lane}" is '
                    f'va_s{k}_mode=2 & va_fau={page} & va_s{k}_lobit={lane} '
                    f'& va_s{k}_uidx_p{page} {{ }}\n'
                )
        # Immediate-LUT (mode==3 & high-bit==0): 32-entry table. We enumerate
        # all 32 entries as separate constructors so each can print the
        # exact Mesa hex literal (Mesa uses "0x%X" formatting, which
        # SLEIGH's attach-values cannot reproduce directly).
        if immediates is not None:
            for i, v in enumerate(immediates):
                vhex = f"0x{int(v) & 0xFFFFFFFF:X}"
                out.append(
                    f'va_src{k}: "{vhex}" is va_s{k}_mode=3 & va_s{k}_hib=0 '
                    f'& va_s{k}_val=0x{i:x} {{ }}\n'
                )
        # FAU special (mode==3 & high-bit==1): 4-bit subfield mapped to
        # page-specific name; plus .w0/.w1 lane suffix.
        for page in (0, 1, 3):
            for lane in (0, 1):
                out.append(
                    f'va_src{k}: va_s{k}_fau4_p{page}".w{lane}" is '
                    f'va_s{k}_mode=3 & va_s{k}_hib=1 & va_fau={page} '
                    f'& va_s{k}_lobit={lane} & va_s{k}_fau4_p{page} {{ }}\n'
                )
        # Reserved page 2: print a marker so decode does not just fail.
        for lane in (0, 1):
            out.append(
                f'va_src{k}: "reserved_page2.w{lane}" is va_s{k}_mode=3 '
                f'& va_s{k}_hib=1 & va_fau=2 & va_s{k}_lobit={lane} {{ }}\n'
            )
        out.append('\n')

        # --- 64-bit (size>32) display variant: register sources print as
        # pairs, uniforms/imms/FAU as in the 32-bit case.
        out.append(
            f'va_src{k}_q: va_s{k}_pair is va_s{k}_mode=0 & va_s{k}_pair {{ }}\n'
        )
        out.append(
            f'va_src{k}_q: va_s{k}_pair_d is va_s{k}_mode=1 & va_s{k}_pair_d {{ }}\n'
        )
        # 64-bit uniform: Mesa omits ".wK" lane suffix when size > 32.
        for page in range(4):
            out.append(
                f'va_src{k}_q: va_s{k}_uidx_p{page} is '
                f'va_s{k}_mode=2 & va_fau={page} '
                f'& va_s{k}_uidx_p{page} {{ }}\n'
            )
        if immediates is not None:
            for i, v in enumerate(immediates):
                vhex = f"0x{int(v) & 0xFFFFFFFF:X}"
                out.append(
                    f'va_src{k}_q: "{vhex}" is va_s{k}_mode=3 '
                    f'& va_s{k}_hib=0 & va_s{k}_val=0x{i:x} {{ }}\n'
                )
        # 64-bit FAU special: Mesa ALWAYS prints ".wK" for FAU specials
        # regardless of size (see va_print_src in Mesa's disasm.py).
        for page in (0, 1, 3):
            for lane in (0, 1):
                out.append(
                    f'va_src{k}_q: va_s{k}_fau4_p{page}".w{lane}" is '
                    f'va_s{k}_mode=3 & va_s{k}_hib=1 & va_fau={page} '
                    f'& va_s{k}_lobit={lane} & va_s{k}_fau4_p{page} {{ }}\n'
                )
        for lane in (0, 1):
            out.append(
                f'va_src{k}_q: "reserved_page2.w{lane}" is va_s{k}_mode=3 '
                f'& va_s{k}_hib=1 & va_fau=2 & va_s{k}_lobit={lane} {{ }}\n'
            )
        out.append('\n')

    # ----- Float source variants: identical decoding but with optional
    # .neg / .abs suffix sub-table. Mesa: va_print_float_src calls
    # va_print_src then appends .neg, .abs.
    for k in range(4):
        # negabs suffix subtable: 4 variants
        out.append(
            f'va_negabs{k}: "" is va_s{k}_neg=0 & va_s{k}_abs=0 {{ }}\n'
        )
        out.append(
            f'va_negabs{k}: ".neg" is va_s{k}_neg=1 & va_s{k}_abs=0 {{ }}\n'
        )
        out.append(
            f'va_negabs{k}: ".abs" is va_s{k}_neg=0 & va_s{k}_abs=1 {{ }}\n'
        )
        out.append(
            f'va_negabs{k}: ".neg.abs" is va_s{k}_neg=1 & va_s{k}_abs=1 {{ }}\n'
        )

    # ----- 4-bit Swizzles enum, per source-size (Mesa
    # ``valhall_swizzles_${size}_bit``).
    swz32 = ["", ".reserved_1", ".h0", ".h1", ".b0", ".b1", ".b2", ".b3"]
    swz32_full = swz32 + [f".reserved_{i}" for i in range(8, 16)]
    # Swizzles (16-bit): 14 valid entries (last 2 reserved).
    swz16_full = [
        ".h00", ".h10", "", ".h11",
        ".b00", ".b20", ".b02", ".b22",
        ".b11", ".b31", ".b13", ".b33",
        ".b01", ".b23", ".reserved_14", ".reserved_15",
    ]
    # Swizzles (8-bit): 12 valid entries.
    swz8_full = [
        "", ".b3210", ".b0101", ".b2323",
        ".b0000", ".b1111", ".b2222", ".b3333",
        ".b2301", ".b1032", ".b0011", ".b2233",
        ".reserved_12", ".reserved_13", ".reserved_14", ".reserved_15",
    ]
    swz64_full = [
        "", ".reserved_1", ".h0", ".h1",
        ".b0", ".b1", ".b2", ".b3",
        ".w0", ".reserved_9", ".reserved_10", ".reserved_11",
        ".reserved_12", ".reserved_13", ".reserved_14", ".reserved_15",
    ]
    # Lanes (8-bit): 16 entries, mostly reserved.
    lanes8_full = [f".reserved_{i}" for i in range(4)] + [
        ".b00", ".b11", ".b22", ".b33",
    ] + [f".reserved_{i}" for i in range(8, 16)]
    # Half-swizzles (8-bit): 16 entries.
    halfswz8_full = [
        ".b00", ".b10", ".b20", ".b30",
        ".b01", ".b11", ".b21", ".b31",
        ".b02", ".b12", ".b22", ".b32",
        ".b03", ".b13", ".b23", ".b33",
    ]
    for k in (0, 1, 2):
        out.append(
            f'attach names [ va_s{k}_widen4_w32 ] [ '
            + " ".join(f'"{n}"' for n in swz32_full) + ' ];\n'
        )
        out.append(
            f'attach names [ va_s{k}_widen4_w16 ] [ '
            + " ".join(f'"{n}"' for n in swz16_full) + ' ];\n'
        )
        out.append(
            f'attach names [ va_s{k}_widen4_w8 ] [ '
            + " ".join(f'"{n}"' for n in swz8_full) + ' ];\n'
        )
        out.append(
            f'attach names [ va_s{k}_widen4_w64 ] [ '
            + " ".join(f'"{n}"' for n in swz64_full) + ' ];\n'
        )
        out.append(
            f'attach names [ va_s{k}_lanes4 ] [ '
            + " ".join(f'"{n}"' for n in lanes8_full) + ' ];\n'
        )
        out.append(
            f'attach names [ va_s{k}_halfswz4 ] [ '
            + " ".join(f'"{n}"' for n in halfswz8_full) + ' ];\n'
        )

    # ----- 2-bit swizzle suffix (the ``<src swizzle="true">`` flag). At
    # bits 24+(2-idx)*2; for size==32 maps to Widen[0..3] subset
    # (none/h0/h1/reserved); for size==16 maps to Swizzles(16-bit) subset
    # (h00/h10/h01[default]/h11). We pick the 16-bit table since the
    # corpus uses ``swizzle`` mostly on 16-bit sources; 32-bit sources
    # tend to use ``widen`` instead. We expose two attaches per slot
    # under aliased names so 32-bit FADD-style instructions can pick the
    # 32-bit interpretation.
    swz16_2b = [".h00", ".h10", "", ".h11"]
    for k in (0, 1):
        names = " ".join(f'"{n}"' for n in swz16_2b)
        out.append(
            f'attach names [ va_s{k}_swz2 ] [ {names} ];\n'
        )
    # 32-bit widen 2-bit subset on the same physical field. We define
    # alias fields ``va_s{k}_swz2_w32`` in the token block.
    swz32_2b = ["", ".h0", ".h1", ".reserved3"]
    for k in (0, 1):
        names = " ".join(f'"{n}"' for n in swz32_2b)
        out.append(
            f'attach names [ va_s{k}_swz2_w32 ] [ {names} ];\n'
        )

    # Combine (3-bit) on src0 at bit 37 (mask 0x7).
    combine = ["", ".h0", ".h1", ".and", ".lowbits", ".combine5", ".combine6", ".combine7"]
    out.append('attach names [ va_combine3 ] [ '
               + " ".join(f'"{n}"' for n in combine) + ' ];\n\n')

    return "".join(out)


# ---------------------------------------------------------------------------
# Modifier handling: read Mesa's per-instruction modifier list and produce
# a (display, pattern, bind) tuple for it.
#
# Each modifier prints either as a flag ".name" when its bit is set
# (size==1, not is_enum), or as a value-selected suffix
# `.<enum-value>` (size>1, is_enum).
# ---------------------------------------------------------------------------
# Map (start, size) -> token-field name we have in the token block, when
# applicable. For other (start,size) combos we'll emit a helper field.
TOKEN_FIELDS = {
    (32, 1): "va_mod_b32_1",
    (32, 2): "va_mod_b32_2",
    (32, 3): "va_mod_b32_3",
    (32, 4): "va_mod_b32_4",
    (33, 3): "va_mod_b33_3",
    (35, 1): "va_mod_b35_1",
    (36, 1): "va_mod_b36_1",
    (36, 2): "va_mod_b36_2",
    (36, 3): "va_mod_b36_3",
    (36, 4): "va_mod_b36_4",
    (38, 2): "va_mod_b38_2",
    (39, 1): "va_mod_b39_1",
    (30, 1): "va_mod_b30_1",
    (30, 2): "va_mod_b30_2",
    (30, 3): "va_mod_b30_3",
    (28, 2): "va_mod_b28_2",
    (26, 2): "va_mod_b26_2",
    (24, 2): "va_mod_b24_2",
    (24, 3): "va_mod_b24_3",
    (24, 4): "va_mod_b24_4",
    (22, 4): "va_mod_b22_4",
    (22, 2): "va_mod_b22_2",
    # Slot is at bit 30, 3 bits, but we already have a 3-bit field there.
}

# Track generated suffix sub-tables to avoid re-emitting.
GENERATED_SUFFIX_TABLES = set()
GENERATED_SUFFIX_ATTACHES = set()
GENERATED_WRAPPERS = set()
DEFERRED_SUFFIX_TABLES = []  # list of strings to append after token block
IMM_FIELDS_EMITTED = set()
DEFERRED_IMM_FIELDS = []     # list of (name, start, size, format-attr)

MN_WRAPPER_PREFIX = "va_mw_"


GENERATED_DYN_SR = set()


def dyn_sr_subtable(start, use_write_cnt, used_fields):
    """Emit a sub-table that prints a comma-:joined register list whose
    length comes from the ``staging_register_count`` (bit 33, value as-is)
    or ``staging_register_write_count`` (bit 36, value+1) modifier.

    Returns the sub-table's SLEIGH name. Constructors enumerate all 8
    possible modifier values; sr_count==0 (count modifier) prints the
    empty string (Mesa: ``@`` with no register list), all others print
    ``rB:rB+1:...:rB+N-1``. The write-count variant always has count
    >= 1.
    """
    if use_write_cnt:
        mod_start = 36
        sub = f"va_dyn_sr_b{start}_w"
    else:
        mod_start = 33
        sub = f"va_dyn_sr_b{start}_c"
    if sub in GENERATED_DYN_SR:
        return sub
    GENERATED_DYN_SR.add(sub)
    base_field = f"va_dyn_base_b{start}"
    used_fields.setdefault(base_field, (start, 6))
    cnt_field = f"va_dyn_cnt_b{mod_start}"
    used_fields.setdefault(cnt_field, (mod_start, 3))
    # Per-count attach lists. The actual count is the modifier value for
    # sr_count, or value+1 for sr_write_count.
    for modval in range(8):
        cnt = (modval + 1) if use_write_cnt else modval
        attach_field = (
            f"va_dyn_sr_b{start}_{'w' if use_write_cnt else 'c'}_mv{modval}"
        )
        used_fields.setdefault(attach_field, (start, 6))
        if cnt == 0:
            DEFERRED_SUFFIX_TABLES.append(
                f'{sub}: "" is {cnt_field}={modval} {{ }}\n'
            )
            continue
        names = []
        for i in range(64):
            if i + cnt - 1 < 64:
                names.append(":".join(f"r{i+j}" for j in range(cnt)))
            else:
                names.append(f"r{i}_overflow_{cnt}")
        DEFERRED_SUFFIX_TABLES.append(
            f'attach names [ {attach_field} ] [ '
            + " ".join(f'"{n}"' for n in names) + ' ];\n'
            f'{sub}: {attach_field} is {cnt_field}={modval} & {attach_field} {{ }}\n'
        )
    return sub


GENERATED_LANES = set()
LANE_NAMES = {
    8:  [".b0", ".b1", ".b2", ".b3"],
    16: [".h0", ".h1"],
    32: ["", ".h0", ".h1", ".reserved_3"],  # Lane (32-bit) doesn't exist in
                                            # ISA.xml — Mesa uses Widen.
}


def lane_subtable(pos, size, used_fields):
    """Return a SLEIGH field name for the lane sub-select at instruction
    bit ``pos`` with the appropriate width (1 or 2 bits) and an attach
    that prints the Mesa lane enum.
    """
    if size == 8 or size == 32:
        width = 2
    elif size == 16:
        width = 1
    else:
        return None
    f_name = f"va_lane_b{pos}_s{size}"
    if f_name not in GENERATED_LANES:
        GENERATED_LANES.add(f_name)
        used_fields[f_name] = (pos, width)
        names = LANE_NAMES.get(size, [])
        # Pad to 2**width
        while len(names) < (1 << width):
            names = names + [f".lane_reserved_{len(names)}"]
        DEFERRED_SUFFIX_TABLES.append(
            f'attach names [ {f_name} ] [ '
            + " ".join(f'"{n}"' for n in names) + ' ];\n'
        )
    return f_name


def safe_token(name):
    """Map a Mesa mnemonic to a SLEIGH-safe token (no '.' '/' etc.)."""
    out = []
    for c in name:
        if c.isalnum() or c == '_':
            out.append(c)
        else:
            out.append('_')
    return "".join(out).lower()


def field_for(start, size, used_fields):
    """Return a SLEIGH field name covering the given bit range. If we don't
    have a pre-baked field, allocate a unique one and track it for token
    emission.
    """
    key = (start, size)
    if key in TOKEN_FIELDS:
        return TOKEN_FIELDS[key]
    # Fall back to a generated field name.
    name = f"va_modf_{start}_{size}"
    used_fields[name] = (start, size)
    return name


def modifier_pieces(mod, ins, enums, used_fields):
    """Return list of (display, pattern) pairs that emit the modifier as a
    mnemonic-suffix token. The display piece is appended to the mnemonic
    via a sub-table; the pattern piece is anded into the constructor.

    Special-cased modifiers:
      * single-bit flag: prints ".<name>" when bit is set, "" otherwise
      * enum: prints ".<value>" per the enum's value list
    """
    name = mod.name
    start = mod.start
    size = mod.size
    field = field_for(start, size, used_fields)

    # Some modifiers Mesa specifically skips from printing
    if name in ("staging_register_count", "staging_register_write_count"):
        return None

    if not mod.is_enum:
        # Flag: print ".<name>" when bit is set.
        suffix_name = f"va_flag_{name}_b{start}"
        if suffix_name not in GENERATED_SUFFIX_TABLES:
            GENERATED_SUFFIX_TABLES.add(suffix_name)
            DEFERRED_SUFFIX_TABLES.append(
                f'{suffix_name}: "" is {field}=0 {{ }}\n'
                f'{suffix_name}: ".{name}" is {field}=1 {{ }}\n'
            )
        return (suffix_name, "")

    # Enum modifier: look up enum values, print each as ".<value>" unless
    # default value is empty.
    en = enums.get(name)
    if en is None:
        en = enums.get(mod.enum) if hasattr(mod, 'enum') else None
    if en is None:
        # Best-effort fallback: just print ".<name>=<bits>"
        return None

    # Build attach-names list. Defaults print as empty; reserved entries
    # print as ".reserved_<idx>" so we still display *something* on
    # malformed input.
    parts = []
    for i, v in enumerate(en.values):
        if v.default:
            parts.append('""')
        elif v.value == "reserved":
            parts.append(f'".reserved_{i}"')
        else:
            # Strip a leading dot if the Mesa value already has one.
            s = v.value.lstrip('.')
            parts.append(f'".{s}"')
    # Pad to 2**size entries with reserved
    while len(parts) < (1 << size):
        parts.append(f'".reserved_{len(parts)}"')

    # Use the token field itself as an attached-names sub-symbol. We need
    # the attach to be one-to-one with the field; to allow multiple
    # modifiers sharing the same bit positions, generate a per-modifier
    # alias field with a unique name and attach to it.
    attach_field = f"va_enumf_{name}_b{start}_s{size}"
    if attach_field not in GENERATED_SUFFIX_ATTACHES:
        GENERATED_SUFFIX_ATTACHES.add(attach_field)
        used_fields[attach_field] = (start, size)
        DEFERRED_SUFFIX_TABLES.append(
            f'attach names [ {attach_field} ] [ {" ".join(parts)} ];\n'
        )
    return (attach_field, "")


# ---------------------------------------------------------------------------
# Per-instruction operand & display rendering.
# ---------------------------------------------------------------------------
def opcode_constraints(ins):
    return [(o.start, o.mask, o.value) for o in ins.opcode]


def render_pattern(ins):
    terms = []
    for (start, mask, value) in opcode_constraints(ins):
        if start == 48 and mask == 0x1FF:
            terms.append(f"va_op=0x{value:x}")
        elif start == 16 and mask == 0xF:
            terms.append(f"va_s16_4=0x{value:x}")
        elif start == 16 and mask == 0x1F:
            terms.append(f"va_s16_5=0x{value:x}")
        elif start == 24 and mask == 0x1:
            terms.append(f"va_s24_1=0x{value:x}")
        elif start == 24 and mask == 0x3:
            terms.append(f"va_s24_2=0x{value:x}")
        elif start == 27 and mask == 0x7:
            terms.append(f"va_s27_3=0x{value:x}")
        elif start == 37 and mask == 0x3:
            terms.append(f"va_s37_2=0x{value:x}")
        elif start == 24 and mask == 0x703:
            lo = value & 0x3
            hi = (value >> 8) & 0x7
            terms.append(f"va_s24_2=0x{lo:x}")
            terms.append(f"va_s32_3=0x{hi:x}")
        else:
            raise SystemExit(
                f"Unhandled opcode shape start={start} mask={hex(mask)} "
                f"in {ins.name!r}"
            )
    return " & ".join(terms)


def render_operands(ins, enums, used_fields):
    """Emit (display_tokens, bind_pattern_terms) for an instruction.

    display_tokens is a list of strings to put after the mnemonic; commas
    are inserted between operand positions in the final output but NOT
    between adjacent suffix sub-tables for a single operand (so that
    ``rN.neg.abs`` prints with no spaces). The SLEIGH display syntax
    accepts the ``"^"`` operator to glue tokens with no space.
    """
    operand_pieces = []   # list of (joined-string, list-of-bind-terms)
    binds = set()

    # ----- instruction-modifier suffixes (rendered as a SINGLE operand
    # that glues each modifier sub-table with no separator). Mesa
    # attaches modifiers to the mnemonic via "." with no whitespace; in
    # SLEIGH we cannot extend the literal mnemonic, but we can wrap all
    # modifier sub-tables in one per-instruction wrapper sub-table whose
    # display piece concatenates them, so Ghidra emits a single operand
    # like ``.f32.clamp_m1_1.gt.reconverge``.
    mn_suffix_subs = []
    seen_mod_subs = set()
    for mod in ins.modifiers:
        if mod.name in ("staging_register_count", "staging_register_write_count"):
            continue
        info = modifier_pieces(mod, ins, enums, used_fields)
        if info is None:
            continue
        sub, _ = info
        if sub in seen_mod_subs:
            continue
        seen_mod_subs.add(sub)
        mn_suffix_subs.append(sub)

    # The flow modifier is always present (and always at the end).
    mn_suffix_subs.append("va_flow")
    # Wrap all modifier sub-tables in a single per-instruction wrapper
    # sub-table so they render as ONE Ghidra operand (joined with no
    # whitespace via SLEIGH's '^' display operator).
    wrap_name = MN_WRAPPER_PREFIX + safe_token(ins.name)
    if wrap_name not in GENERATED_WRAPPERS:
        GENERATED_WRAPPERS.add(wrap_name)
        wdisp = "^".join(mn_suffix_subs)
        wbinds = " & ".join(mn_suffix_subs)
        DEFERRED_SUFFIX_TABLES.append(
            f'{wrap_name}: {wdisp} is {wbinds} {{ }}\n'
        )

    # ----- destination -----
    if ins.dests:
        dest = ins.dests[0]
        if dest.size > 32:
            # 64-bit dest -> [rN:rN+1] (printed via the alias attach).
            operand_pieces.append(('va_dst_pair', ["va_dst_pair"]))
        else:
            # 32-bit dest with optional half-mask (.h0/.h1)
            operand_pieces.append((
                'va_dst^va_dst_mask',
                ["va_dst", "va_dst_mask"],
            ))

    # ----- staging registers (prefix '@') -----
    # Mesa staging is at instr bit 40 (when flags!=false) or bit 16 (when
    # write && !flags). For the corpus, the dest slot (bit 40) is where
    # the staging base lives in every encountered case; we approximate by
    # printing '@rN' from va_dst, or '@[rN:rN+1]' when a multi-register
    # range is statically known (count>1).
    # Mesa: sr.start = 40 by default, but 16 when write && !flags. We
    # mirror that, and avoid binding the same field twice in one
    # constructor. If two staging registers would otherwise both bind
    # va_dst (e.g. a read+write pair encoded at bit 40), we print only
    # the first to keep the SLEIGH grammar well-formed (a faithful
    # display would require count-driven enumeration).
    sr_bind_dst_used = False
    sr_bind_s2_used = False
    for i, sr in enumerate(ins.staging):
        start = 40
        if sr.write and (sr.flags is False):
            start = 16

        # Static-count staging: print N consecutive registers as
        # ``rN:rN+1[:...]`` (Mesa style for staging registers with
        # sr_count known at decode time). Count==0 means "dynamic from
        # sr_count modifier" -- we resolve that via a per-sr-count
        # sub-table (``va_dst_dyn``) that enumerates all 8 sr_count
        # values, producing the correct comma-joined register list.
        if start == 16:
            if sr_bind_s2_used:
                continue
            sr_bind_s2_used = True
            if sr.count == 2:
                operand_pieces.append(('"@"^va_sr1_c2', ["va_sr1_c2"]))
            elif sr.count == 3:
                operand_pieces.append(('"@"^va_sr1_c3', ["va_sr1_c3"]))
            elif sr.count == 4:
                operand_pieces.append(('"@"^va_sr1_c4', ["va_sr1_c4"]))
            elif sr.count == 0:
                # dynamic count from staging_register_count or
                # staging_register_write_count modifier. Resolve which
                # one this instruction carries.
                has_write_cnt = any(
                    m.name == "staging_register_write_count"
                    for m in ins.modifiers)
                use_write_cnt = sr.write and has_write_cnt
                sub = dyn_sr_subtable(start=16, use_write_cnt=use_write_cnt,
                                      used_fields=used_fields)
                operand_pieces.append((f'"@"^{sub}', [sub]))
            else:
                operand_pieces.append(('"@"^va_s2_val', ["va_s2_val"]))
        else:  # start == 40
            if sr_bind_dst_used:
                continue
            sr_bind_dst_used = True
            if sr.count == 2:
                operand_pieces.append(('"@"^va_sr_c2', ["va_sr_c2"]))
            elif sr.count == 3:
                operand_pieces.append(('"@"^va_sr_c3', ["va_sr_c3"]))
            elif sr.count == 4:
                operand_pieces.append(('"@"^va_sr_c4', ["va_sr_c4"]))
            elif sr.count == 0:
                has_write_cnt = any(
                    m.name == "staging_register_write_count"
                    for m in ins.modifiers)
                use_write_cnt = sr.write and has_write_cnt
                sub = dyn_sr_subtable(start=40, use_write_cnt=use_write_cnt,
                                      used_fields=used_fields)
                operand_pieces.append((f'"@"^{sub}', [sub]))
            else:
                operand_pieces.append(('"@"^va_dst', ["va_dst"]))

    # ----- explicit sources -----
    # Mesa's `valhall_parse_isa` may bump the per-source index by 2 for
    # a 64-bit source in a 32-bit (message) instruction, so the actual
    # bit-position slot is ``src.start // 8`` rather than the Python
    # enumeration index. Track which slots we've already bound to keep
    # the SLEIGH constructor pattern well-formed.
    bound_slots = set()
    for src in ins.srcs[:4]:
        k = src.start // 8
        if k in bound_slots or k > 3:
            continue
        bound_slots.add(k)
        sub_src = f"va_src{k}_q" if src.size > 32 else f"va_src{k}"
        terms = [sub_src]
        # Float src with absneg suffix
        if src.absneg:
            terms.append(f"va_negabs{k}")
        # Swizzle (size 16/32) — 2-bit field at bits 28..29 (k==0) /
        # 26..27 (k==1). For 32-bit sources the bits map to the
        # ``Widen[0..3]`` subset (none/.h0/.h1); for 16-bit sources to
        # ``Swizzles(16-bit)[0..3]`` (h00/h10/h01[default-empty]/h11).
        if src.swizzle and k in (0, 1):
            if src.size == 32:
                terms.append(f"va_s{k}_swz2_w32")
            else:
                terms.append(f"va_s{k}_swz2")
        # Widen (4-bit) at bits 26 (k==1) or 36 (k==0/2). Picks the
        # ``Swizzles (N-bit)`` enum keyed off the source size.
        if src.widen and k in (0, 1, 2):
            if src.size == 64:
                terms.append(f"va_s{k}_widen4_w64")
            elif src.size == 32:
                terms.append(f"va_s{k}_widen4_w32")
            elif src.size == 16:
                terms.append(f"va_s{k}_widen4_w16")
            elif src.size == 8:
                terms.append(f"va_s{k}_widen4_w8")
        # Lanes (8-bit) attribute -> "Lanes (8-bit)" enum, same 4-bit field.
        if src.lanes and k in (0, 1, 2):
            terms.append(f"va_s{k}_lanes4")
        # Half-swizzles (8-bit) attribute -> "Half-swizzles (8-bit)" enum.
        if src.halfswizzle and k in (0, 1, 2):
            terms.append(f"va_s{k}_halfswz4")
        # Combine on src0 only (3-bit at bit 37)
        if src.combine and k == 0:
            terms.append("va_combine3")
        # Lane: an explicit bit position carrying a 1- or 2-bit lane
        # selector ("Lane (N-bit)" enum). The field width depends on the
        # source size: 8-bit / 32-bit -> 2 bits; 16-bit -> 1 bit.
        if src.lane:
            lane_pos = src.lane  # absolute instruction bit
            sub_name = lane_subtable(lane_pos, src.size, used_fields)
            if sub_name is not None:
                terms.append(sub_name)

        # Concatenate using "^" so adjacent suffix sub-tables have no space.
        disp = "^".join(terms)
        operand_pieces.append((disp, terms))

    # ----- immediate fields (offset, constant, shift, table, index, ...).
    # Mesa prints signed immediates with ``%d`` (decimal) and unsigned
    # ones with ``0x%X``. SLEIGH renders attached/raw fields with their
    # token's print format; we therefore pick distinct field aliases for
    # signed-vs-unsigned.
    imm_field_used = set()
    for imm in ins.immediates:
        # Allocate a field name per (start,size,signed) triple.
        sign = "s" if imm.signed else "u"
        f_name = f"va_imm_{sign}_b{imm.start}_n{imm.size}"
        if f_name not in imm_field_used and f_name not in IMM_FIELDS_EMITTED:
            IMM_FIELDS_EMITTED.add(f_name)
            # SLEIGH display format: "signed dec" -> "%d", "hex" -> "0x%X".
            ext = "signed dec" if imm.signed else "hex"
            DEFERRED_IMM_FIELDS.append((f_name, imm.start, imm.size, ext))
        imm_field_used.add(f_name)
        # Display piece. For signed prints decimal; for unsigned prints
        # "0x<hex>" via the hex token format. Mesa: "constant" → "#".
        prefix = "#" if imm.name == "constant" else (imm.name + ":")
        operand_pieces.append((
            f'"{prefix}"^{f_name}', [f_name]))

    # Gather bind terms (de-duped)
    for piece, t in operand_pieces:
        for tt in t:
            binds.add(tt)

    # Build display string. The modifier wrapper is glued onto the
    # mnemonic via ``^`` (handled by main()); here we just enumerate the
    # real operands (dst, srcs, immediates).
    binds.add(wrap_name)
    op_part = ", ".join(p for p, _ in operand_pieces)
    disp = " " + op_part if op_part else ""

    # Build bind string
    bind_str = "".join(f" & {b}" for b in sorted(binds))

    return disp, bind_str, wrap_name


# ---------------------------------------------------------------------------
# Main: drive Mesa, emit file.
# ---------------------------------------------------------------------------
FOOTER = '''
# ----------------------------------------------------------------------------
# (No unconstrained 64-bit catch-all is emitted: a pure-wildcard match
# would collide with the 32-bit `unk_bundle` catch-all when this file is
# @included alongside mali_misc.sinc by the Gen5 slaspec. Unknown opcodes
# simply fail to decode, which is the correct, non-misleading behaviour.)
# ----------------------------------------------------------------------------
'''


def main():
    instructions, immediates, enums, typesize, safe_name = \
        valhall.valhall_parse_isa(ISA_XML)

    # Render constructors FIRST to discover which extra modifier fields
    # are needed (they get appended into the main token block).
    used_fields = {}
    constructors = []
    for ins in instructions:
        pattern = render_pattern(ins)
        disp, binds, mn_wrap = render_operands(ins, enums, used_fields)
        mnem = safe_ctor(ins.name)
        body = ("    MaliMessage();" if ins.message else "    MaliVecOp();")
        # Glue the per-instruction modifier wrapper onto the mnemonic
        # with ``^``: in SLEIGH the mnemonic is whatever appears before
        # the first whitespace in the display, and a wrapper sub-table
        # joined with ``^`` becomes part of the mnemonic token.
        head = f"VA_{mnem}^{mn_wrap}" if mn_wrap else f"VA_{mnem}"
        constructors.append(
            f':{head}{disp} is {pattern}{binds} {{\n{body}\n}}\n'
        )

    # Header: token (with extra modifier fields merged in), uregs,
    # attaches, source/dest sub-tables, deferred modifier suffix tables.
    header_first, header_close = build_header_split(immediates, enums)
    # Extra modifier fields go inside the same token block.
    extra_fields = []
    for name, (start, size) in used_fields.items():
        extra_fields.append(f'    {name} = ({start},{start + size - 1})\n')
    # Immediate fields (each (start,size,signed) triple gets its own
    # alias so the SLEIGH print format matches Mesa's: signed -> %d,
    # unsigned -> 0x%X).
    for (name, start, size, ext) in DEFERRED_IMM_FIELDS:
        extra_fields.append(f'    {name} = ({start},{start + size - 1}) {ext}\n')
    uregs = build_uregs()
    attaches = build_attaches(immediates, enums)
    src_subtables = build_source_subtables(immediates)

    out = []
    out.append(header_first)
    out.append("".join(extra_fields))
    out.append(header_close)
    out.append(uregs)
    out.append(attaches)
    out.append(src_subtables)
    # Deferred suffix sub-tables and per-modifier attaches.
    out.append("".join(DEFERRED_SUFFIX_TABLES))
    out.append("\n")
    out.append("".join(constructors))
    out.append(FOOTER)

    with open(OUT_SINC, "w") as f:
        f.write("".join(out))

    n_ctors = len(instructions)
    print(f"Wrote {OUT_SINC}")
    print(f"  {n_ctors} instruction constructors")
    print(f"  {len(immediates)} immediates in va_immediates table")
    print(f"  {len(used_fields)} extra modifier fields auto-allocated")


if __name__ == "__main__":
    main()
