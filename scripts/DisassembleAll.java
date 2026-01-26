// Force disassembly of every address in executable blocks at 4-byte boundaries.
//
// Mali instructions vary by generation (Midgard ~128-bit bundles, Bifrost
// clauses with ~64-bit tuples, Valhall 64/128-bit flat scalar). We use the
// SLEIGH-declared alignment (4 bytes) as the brute-force step so the linear
// disassembler isn't fooled by clauses or divergent control flow.
//
// Unlike DisassembleEntry which follows control flow, this script
// brute-forces disassembly to handle code missed by the linear
// disassembler.
//
// @category Mali
// @keybinding
// @menupath Analysis.Mali.Disassemble All

import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import ghidra.program.model.mem.*;
import ghidra.program.model.address.*;

public class DisassembleAll extends GhidraScript {

    @Override
    protected void run() throws Exception {
        Memory memory = currentProgram.getMemory();
        int disCount = 0;
        int step = 4;  // matches SLEIGH `define alignment=4;`

        for (MemoryBlock block : memory.getBlocks()) {
            if (monitor.isCancelled()) break;
            if (!block.isExecute() || !block.isInitialized()) continue;

            Address start = block.getStart();
            Address end = block.getEnd();
            long size = block.getSize();

            println("Force-disassembling: " + block.getName() +
                    " [" + start + " - " + end + "] (" + size + " bytes)");

            Address addr = start;
            long offset = addr.getOffset();
            if (offset % step != 0) {
                addr = addr.add(step - (offset % step));
            }

            while (addr.compareTo(end) <= 0) {
                if (monitor.isCancelled()) break;

                Instruction existing = getInstructionAt(addr);
                if (existing == null) {
                    try {
                        disassemble(addr);
                        disCount++;
                    } catch (Exception e) {
                        // skip addresses that fail to disassemble
                    }
                }
                try {
                    addr = addr.add(step);
                } catch (Exception e) {
                    break;
                }
            }
        }

        InstructionIterator iter = currentProgram.getListing().getInstructions(true);
        int total = 0, unknown = 0;
        while (iter.hasNext()) {
            if (monitor.isCancelled()) break;
            Instruction instr = iter.next();
            total++;
            String mnem = instr.getMnemonicString();
            if ("UNKNOWN".equals(mnem) || (mnem != null && mnem.equals("unk_bundle"))) {
                unknown++;
            }
        }

        println("Force disassembly touched " + disCount + " new address(es)");
        println("Total: " + total + " instructions, " + unknown + " UNKNOWN");
    }
}
