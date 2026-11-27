package mali;

import ghidra.app.services.AbstractAnalyzer;
import ghidra.app.services.AnalysisPriority;
import ghidra.app.services.AnalyzerType;
import ghidra.app.util.importer.MessageLog;
import ghidra.program.model.address.AddressSetView;
import ghidra.program.model.listing.Program;
import ghidra.util.Msg;
import ghidra.util.task.TaskMonitor;

/**
 * Skeleton analyzer for ARM Mali GPU shader binaries.
 *
 * Intentionally minimal at this stage — the Mali shader ISA is
 * proprietary across all shipping generations (Midgard, Bifrost,
 * Valhall, 5th-Gen / Immortalis) and the SLEIGH specs in
 * data/languages/ are incomplete (see README.md). As Panfrost / Panthor-derived
 * encoding tables get filled in, this analyzer should grow to cover:
 *
 *   - Midgard bundle reconstruction (add/mul/ld-st/tex/branch pipes)
 *   - Bifrost clause-boundary detection and tuple-level annotation
 *   - Valhall message slot / wait-counter pairing
 *   - 5th-Gen / Immortalis ray tracing unit op recognition
 *   - Tile-buffer / varying / blend descriptor parsing
 */
public class MaliAnalyzer extends AbstractAnalyzer {

    private static final String NAME = "Mali Analysis";
    private static final String DESCRIPTION =
        "ARM Mali GPU analyzer scaffold. Currently a no-op placeholder; " +
        "will grow to handle Midgard bundle layout, Bifrost clauses, " +
        "Valhall message slots, and 5th-Gen ray tracing ops as the ISA " +
        "is recovered via Panfrost / Panthor.";

    public MaliAnalyzer() {
        super(NAME, DESCRIPTION, AnalyzerType.BYTE_ANALYZER);
        setDefaultEnablement(true);
        setPriority(AnalysisPriority.DISASSEMBLY.after());
        setSupportsOneTimeAnalysis();
    }

    @Override
    public boolean canAnalyze(Program program) {
        String processorName = program.getLanguage().getProcessor().toString();
        return processorName.equalsIgnoreCase("Mali");
    }

    @Override
    public boolean added(Program program, AddressSetView set,
                        TaskMonitor monitor, MessageLog log) {
        String variant = program.getLanguage().getLanguageDescription().getVariant();
        String msg = "Mali analyzer: variant=" + variant + " (scaffold — no analysis performed yet)";
        log.appendMsg(msg);
        Msg.info(this, msg);
        return true;
    }
}
