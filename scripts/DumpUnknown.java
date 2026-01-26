// Collect unknown/unrecognized opcodes from ARM Mali GPU disassembly and dump
// them to /tmp/ghidra_unknown_mali.txt for analysis.
//
// Mali instructions vary by generation: Midgard ~128-bit bundles, Bifrost
// 128-byte clauses (multiple ~64-bit tuples), Valhall flat 64/128-bit
// scalar instructions. For the dump we read up to 16 bytes per instruction.
//
// @category Mali
// @keybinding
// @menupath Analysis.Mali.Dump Unknown

import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import ghidra.program.model.mem.Memory;
import java.io.*;

public class DumpUnknown extends GhidraScript {

    @Override
    protected void run() throws Exception {
        String outPath = "/tmp/ghidra_unknown_mali.txt";
        PrintWriter pw = new PrintWriter(new FileWriter(outPath));
        Memory memory = currentProgram.getMemory();
        InstructionIterator iter = currentProgram.getListing().getInstructions(true);

        int total = 0, unknown = 0;
        java.util.Map<String, Integer> opcodes = new java.util.TreeMap<>();

        pw.println("Program: " + currentProgram.getName());
        pw.println("Language: " + currentProgram.getLanguageID());
        pw.println("");

        while (iter.hasNext()) {
            if (monitor.isCancelled()) break;

            Instruction instr = iter.next();
            total++;
            String mnemonic = instr.getMnemonicString();

            // Treat the placeholder unk_bundle as "unknown" for M1 purposes.
            boolean isUnknown = "UNKNOWN".equals(mnemonic) || "??".equals(mnemonic)
                || (mnemonic != null && (mnemonic.startsWith("UNKNOWN")
                                         || mnemonic.equals("unk_bundle")));
            if (isUnknown) {
                unknown++;
                try {
                    int instrLen = instr.getLength();
                    int readLen = Math.min(instrLen > 0 ? instrLen : 16, 16);
                    byte[] bytes = new byte[readLen];
                    memory.getBytes(instr.getAddress(), bytes);

                    // Build hex key from first 4 bytes (the 32-bit Mali word).
                    StringBuilder keyBuilder = new StringBuilder();
                    for (int i = 0; i < Math.min(readLen, 4); i++) {
                        keyBuilder.append(String.format("%02X", bytes[i] & 0xFF));
                    }
                    String key = keyBuilder.toString();
                    opcodes.merge(key, 1, Integer::sum);

                    StringBuilder hexAll = new StringBuilder();
                    for (int i = 0; i < readLen; i++) {
                        hexAll.append(String.format("%02X ", bytes[i] & 0xFF));
                    }
                    pw.println("  " + instr.getAddress() + ": " + hexAll.toString().trim());
                } catch (Exception e) {
                    pw.println("  " + instr.getAddress() + ": (read error)");
                }
            }
        }

        pw.println("");
        pw.println("Total: " + total + " instructions, " + unknown + " UNKNOWN");
        pw.println("");
        pw.println("UNKNOWN opcode patterns (first 4 bytes):");
        for (var entry : opcodes.entrySet()) {
            pw.println("  " + entry.getValue() + "x " + entry.getKey());
        }

        pw.close();
        println("Unknown analysis written to " + outPath);
        println("Total: " + total + " instructions, " + unknown + " UNKNOWN");
    }
}
