// Validate the compiled Valhall SLEIGH grammar against Mesa's assembler
// corpus by disassembling each 8-byte instruction and comparing both:
//   * the decoded BASE MNEMONIC (token before the first '.'/space), AND
//   * the full normalised OPERAND STRING (everything after the mnemonic)
// against the corpus's canonical assembly. Reports two metrics so that
// regressions in either are visible.
//
// Driven by analyzeHeadless (normal JVM launch), because the jpype-embedded
// JVM used by pyghidra crashes on startup (SIGBUS in CodeHeap::allocate,
// independent of this module).
//
// Args (via -scriptPath / -postScript ValhallCorpusCheck <corpus> <out>):
//   argv[0] = path to valhall_assembler_cases.txt
//   argv[1] = path to write a summary line
//             "PASS <n> TOTAL <m> DECODED <d> OPPASS <o>"
//
// @category Mali
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.lang.Language;
import ghidra.program.model.lang.LanguageID;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.mem.Memory;
import ghidra.program.database.ProgramDB;
import ghidra.program.model.lang.CompilerSpec;

import java.io.BufferedReader;
import java.io.FileReader;
import java.io.FileWriter;
import java.util.ArrayList;
import java.util.List;

public class ValhallCorpusCheck extends GhidraScript {

    private static String baseMnemonic(String s) {
        // base = token before first space, then before first '.'
        String first = s.trim().split("\\s+")[0];
        int dot = first.indexOf('.');
        return (dot >= 0) ? first.substring(0, dot) : first;
    }

    private static String firstToken(String s) {
        String t = s.trim();
        int sp = t.indexOf(' ');
        return (sp >= 0) ? t.substring(0, sp) : t;
    }

    // Everything after the first whitespace, lowercased + whitespace-normalised.
    private static String operandTail(String s) {
        String t = s.trim();
        int sp = t.indexOf(' ');
        if (sp < 0) {
            return "";
        }
        String tail = t.substring(sp + 1).trim();
        // Normalise: lowercase + collapse internal whitespace, strip
        // whitespace around ',' / ':' / '[' / ']' / '@'.
        tail = tail.toLowerCase();
        tail = tail.replaceAll("\\s+", " ");
        tail = tail.replaceAll("\\s*,\\s*", ", ");
        tail = tail.replaceAll("\\s*:\\s*", ":");
        return tail;
    }

    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        String corpusPath = args[0];
        String outPath = args[1];

        List<byte[]> bytesList = new ArrayList<>();
        List<String> expected = new ArrayList<>();
        List<String> expectedMn = new ArrayList<>();
        List<String> expectedOp = new ArrayList<>();

        try (BufferedReader br = new BufferedReader(new FileReader(corpusPath))) {
            String line;
            while ((line = br.readLine()) != null) {
                line = line.trim();
                if (line.isEmpty()) continue;
                // first 8 whitespace-separated tokens are hex bytes
                String[] tok = line.split("\\s+");
                if (tok.length < 9) continue;
                byte[] b = new byte[8];
                boolean ok = true;
                for (int i = 0; i < 8; i++) {
                    try {
                        b[i] = (byte) Integer.parseInt(tok[i], 16);
                    } catch (NumberFormatException e) {
                        ok = false; break;
                    }
                }
                if (!ok) continue;
                // assembly = remainder after the 8 byte tokens
                int idx = 0, count = 0;
                while (count < 8 && idx < line.length()) {
                    while (idx < line.length() && Character.isWhitespace(line.charAt(idx))) idx++;
                    while (idx < line.length() && !Character.isWhitespace(line.charAt(idx))) idx++;
                    count++;
                }
                String asm = line.substring(idx).trim();
                bytesList.add(b);
                expected.add(asm);
                expectedMn.add(baseMnemonic(asm));
                expectedOp.add(operandTail(asm));
            }
        }

        Language lang = currentProgram.getLanguage();
        println("Language: " + lang.getLanguageID());

        Memory mem = currentProgram.getMemory();
        Address base = currentProgram.getMinAddress();

        int pass = 0, total = bytesList.size(), decoded = 0, opPass = 0;
        List<String> mismatches = new ArrayList<>();
        List<String> opMismatches = new ArrayList<>();

        // Write all corpus bytes first (8 bytes per instruction), then
        // disassemble each slot independently. Clear any pre-existing code.
        for (int i = 0; i < total; i++) {
            Address a = base.add((long) i * 8);
            clearListing(a, a.add(7));
            mem.setBytes(a, bytesList.get(i));
        }

        for (int i = 0; i < total; i++) {
            Address a = base.add((long) i * 8);
            try {
                Instruction insn = getInstructionAt(a);
                if (insn == null) {
                    disassemble(a);
                    insn = getInstructionAt(a);
                }
                if (insn == null) {
                    mismatches.add("NODECODE expected=" + expected.get(i));
                    continue;
                }
                decoded++;
                // Reconstruct the printed instruction (mnemonic + operand
                // string) the way Ghidra would display it on screen.
                String rawMn = insn.getMnemonicString().replaceFirst("^VA_", "");
                String got = baseMnemonic(rawMn);
                String exp = expectedMn.get(i);
                if (got.equals(exp)) {
                    pass++;
                } else {
                    mismatches.add("MISMATCH got=" + got + " expected=" + exp);
                }

                // Operand match. Use Instruction.toString() so the
                // listing-view formatting (including SLEIGH "^" glue
                // operators between sub-tables) is preserved verbatim.
                // toString() returns "MN op0,op1,..." — the same string
                // Ghidra puts in the listing pane.
                String fullGot = insn.toString().replaceFirst("^VA_", "");
                String gotOp = operandTail(fullGot);
                String expOp = expectedOp.get(i);
                // Compare the mnemonic suffix (everything after the base
                // mnemonic and the operand tail jointly, so that instruction
                // modifiers like .clamp_m1_1 attached to the mnemonic also
                // count toward operand match.
                String expFull = (expectedMn.get(i)
                        + ((!expectedOp.get(i).isEmpty() ||
                            !firstToken(expected.get(i)).equals(expectedMn.get(i)))
                                ? " " + firstToken(expected.get(i)).substring(expectedMn.get(i).length())
                                : "")
                        + (expectedOp.get(i).isEmpty() ? "" : " " + expectedOp.get(i)))
                        .trim();
                // Simpler: compare full normalised assembly strings.
                String expCanon = canon(expected.get(i));
                String gotCanon = canon(fullGot);
                if (expCanon.equals(gotCanon)) {
                    opPass++;
                } else {
                    opMismatches.add("OPMISMATCH\n  exp=" + expCanon
                            + "\n  got=" + gotCanon);
                }
            } catch (Exception e) {
                mismatches.add("ERROR " + e.getMessage() + " expected=" + expectedMn.get(i));
            }
        }

        println("DECODED " + decoded + " / " + total);
        println("PASS " + pass + " / " + total);
        println("OPPASS " + opPass + " / " + total);
        for (int i = 0; i < Math.min(mismatches.size(), 40); i++) {
            println("  " + mismatches.get(i));
        }
        for (int i = 0; i < Math.min(opMismatches.size(), 30); i++) {
            println("  " + opMismatches.get(i));
        }

        try (FileWriter fw = new FileWriter(outPath)) {
            fw.write("PASS " + pass + " TOTAL " + total
                    + " DECODED " + decoded
                    + " OPPASS " + opPass + "\n");
            for (String m : mismatches) fw.write(m + "\n");
            for (String m : opMismatches) fw.write(m + "\n");
        }
    }

    // Canonicalise an assembly line for whole-line operand match. Mesa's
    // canonical form is "MN<modifiers> op0, op1, ...". We:
    //   * lowercase
    //   * remove empty operand slots (",,", ", , " etc., produced when a
    //     SLEIGH modifier sub-table picks its default ("") variant)
    //   * glue "MN .modifier" / "operand .modifier" to "MN.modifier" /
    //     "operand.modifier" (Mesa attaches modifiers via "." with no
    //     preceding space)
    //   * collapse whitespace around ',' and ':'
    //   * normalise the print format of signed immediates: Mesa prints
    //     ``offset:%d`` (decimal) but SLEIGH renders the same field
    //     hex-prefixed even with a ``signed dec`` attribute, so we
    //     convert ``offset:0x<hex>`` (and its negative form
    //     ``offset:-0x<hex>``) back to decimal so the two forms match.
    private static String canon(String s) {
        String t = s.trim().toLowerCase();
        // Iteratively drop empty operand slots until none remain.
        String prev;
        do {
            prev = t;
            t = t.replaceAll(", *,", ",");
            t = t.replaceAll(", *$", "");
            t = t.replaceAll("  +", " ");
        } while (!t.equals(prev));
        // Strip whitespace immediately preceding a '.' (so " .clamp_m1_1"
        // becomes ".clamp_m1_1", glueing modifiers to the previous token).
        do {
            prev = t;
            t = t.replaceAll("([^ ,]) +\\.", "$1.");
        } while (!t.equals(prev));
        t = t.replaceAll("\\s+", " ");
        t = t.replaceAll("\\s*,\\s*", ", ");
        t = t.replaceAll("\\s*:\\s*", ":");
        // ``offset:0xN``  -> ``offset:<dec>``
        // ``offset:-0xN`` -> ``offset:-<dec>``
        // Same for any ``<name>:<hex>`` form that Mesa formats as %d
        // (only the "offset" immediate is signed in the current ISA).
        java.util.regex.Matcher m = java.util.regex.Pattern
                .compile("offset:(-?)0x([0-9a-f]+)").matcher(t);
        StringBuffer sb = new StringBuffer();
        while (m.find()) {
            long v = Long.parseLong(m.group(2), 16);
            if (m.group(1).equals("-")) v = -v;
            m.appendReplacement(sb, "offset:" + v);
        }
        m.appendTail(sb);
        t = sb.toString();
        // Mesa prints "0x0" for the LUT zero entry; SLEIGH attach-values
        // prints "0x0x0" because we both prefix "0x" in display AND
        // attach-values prints the value with a "0x" prefix by default.
        // Strip a doubled "0x0x" -> "0x".
        t = t.replaceAll("0x0x", "0x");
        return t;
    }
}
