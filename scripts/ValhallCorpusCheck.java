// Validate the compiled Valhall SLEIGH grammar against Mesa's assembler
// corpus by disassembling each 8-byte instruction and comparing the
// decoded base mnemonic to the corpus assembly's base mnemonic.
//
// Driven by analyzeHeadless (normal JVM launch), because the jpype-embedded
// JVM used by pyghidra crashes on startup in this environment (SIGBUS in
// CodeHeap::allocate, independent of this module).
//
// Args (via -scriptPath / -postScript ValhallCorpusCheck <corpus> <out>):
//   argv[0] = path to valhall_assembler_cases.txt
//   argv[1] = path to write a summary line "PASS <n> TOTAL <m>"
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

    @Override
    protected void run() throws Exception {
        String[] args = getScriptArgs();
        String corpusPath = args[0];
        String outPath = args[1];

        List<byte[]> bytesList = new ArrayList<>();
        List<String> expected = new ArrayList<>();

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
                expected.add(baseMnemonic(asm));
            }
        }

        Language lang = currentProgram.getLanguage();
        println("Language: " + lang.getLanguageID());

        Memory mem = currentProgram.getMemory();
        Address base = currentProgram.getMinAddress();

        int pass = 0, total = bytesList.size(), decoded = 0;
        List<String> mismatches = new ArrayList<>();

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
                String got = baseMnemonic(insn.getMnemonicString().replaceFirst("^VA_", ""));
                String exp = expected.get(i);
                if (got.equals(exp)) {
                    pass++;
                } else {
                    mismatches.add("MISMATCH got=" + got + " expected=" + exp);
                }
            } catch (Exception e) {
                mismatches.add("ERROR " + e.getMessage() + " expected=" + expected.get(i));
            }
        }

        println("DECODED " + decoded + " / " + total);
        println("PASS " + pass + " / " + total);
        for (int i = 0; i < Math.min(mismatches.size(), 40); i++) {
            println("  " + mismatches.get(i));
        }

        try (FileWriter fw = new FileWriter(outPath)) {
            fw.write("PASS " + pass + " TOTAL " + total + " DECODED " + decoded + "\n");
            for (String m : mismatches) fw.write(m + "\n");
        }
    }
}
