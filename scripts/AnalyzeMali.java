// ARM Mali GPU Master Analysis Script
// Runs the Mali analysis scripts in sequence for comprehensive shader analysis.
//
// Usage: Run from Ghidra Script Manager after loading a Mali shader binary.
//
// @category Mali
// @keybinding
// @menupath Analysis.Mali.Analyze All

import ghidra.app.script.GhidraScript;

public class AnalyzeMali extends GhidraScript {

    @Override
    protected void run() throws Exception {
        println("=== ARM Mali GPU Comprehensive Analysis ===");
        println("Program: " + currentProgram.getName());
        println("Processor: " + currentProgram.getLanguage().getProcessor());
        println("Variant: " + currentProgram.getLanguage().getLanguageDescription().getVariant());
        println("");

        // 1. Force-disassemble all bytes in executable blocks; Mali shaders
        //    have divergent control flow / clause structure the linear
        //    disassembler may miss.
        println("--- Phase 1: Force Disassembly ---");
        runScript("DisassembleAll");

        // 2. Mali variant-specific structural annotation hooks would go
        //    here (clause-boundary detection on Bifrost, wait-counter
        //    pairing on Valhall, texture descriptor parsing, etc.).
        //    They are M2+ scope and live as analyzer-side TODOs for now.
        println("");
        println("--- Phase 2: (M2 placeholder — variant-specific passes) ---");
        println("    Bifrost clause-boundary detection: NOT IMPLEMENTED (M2)");
        println("    Valhall wait-counter pairing: NOT IMPLEMENTED (M2)");
        println("    Texture descriptor / message slot decode: NOT IMPLEMENTED (M2)");

        println("");
        println("=== ARM Mali GPU Analysis Complete ===");
    }
}
