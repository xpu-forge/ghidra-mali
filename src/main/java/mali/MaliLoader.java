package mali;

import java.util.ArrayList;
import java.util.Collection;
import java.util.List;

import ghidra.app.util.bin.ByteProvider;
import ghidra.app.util.opinion.LoadSpec;
import ghidra.app.util.opinion.RawBinaryLoader;

/**
 * Placeholder loader for ARM Mali GPU shader binaries.
 *
 * Mali shader object formats are not publicly documented. Shader code
 * is emitted by ARM's proprietary compiler (or by Panfrost's compilers
 * in the open-source stack), packaged inside command-stream blobs that
 * the job manager (Midgard/Bifrost) or CSF firmware (Valhall/5th-Gen)
 * consumes. There is no equivalent of the EM_CUDA / EM_AMDGPU /
 * EM_INTELGT ELF machine codes for Mali. Until a target container
 * format is identified — likely by extracting shader payloads from
 * captured GLES/Vulkan submissions via Panfrost tooling — users should
 * import as a raw binary with the appropriate Mali:LE:64:&lt;variant&gt;
 * language manually.
 *
 * This subclass exists so the extension registers a Mali-aware loader
 * entry point; today it offers no opinions beyond the base raw-binary
 * loader.
 */
public class MaliLoader extends RawBinaryLoader {

    @Override
    public String getName() {
        return "ARM Mali GPU (raw)";
    }

    @Override
    public Collection<LoadSpec> findSupportedLoadSpecs(ByteProvider provider) {
        List<LoadSpec> specs = new ArrayList<>();
        return specs;
    }
}
