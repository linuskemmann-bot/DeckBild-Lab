# Extended interface catalog (0.4.35)
The normal Lab measurement gains three additional evidence classes. No DLL replacement, no actual native GPU texture capture.

1. PE64 public symbol edges and exports: FFX/FSR2, XeSS/XeFG, Streamline/NGX, D3D/DXGI, compiler/reflection, Vulkan, AGS and dynamic-loader functions. Direct and delayed imports are distinct. Ordinal counts are anonymous; unselected names and addresses never leave the device. Dynamic-loader presence alone does not establish a dynamically resolved function. COM vtable methods are not PE exports; their actual invocation is still unknown.
2. Engine asset candidate inventory: fixed config and shader-cache paths drawn from Steam depots, plus known REDkit shader-source directory candidates. File presence only; no binary, shader source, configuration contents, save or user path export. Material/normal/albedo/lighting semantics require engine-owned declarations or verified runtime resource tags, not an inference from names.
3. Driver capability discovery: unique AMD sysfs device, available fixed sensor endpoints, memory busy percentage and common gpu_metrics header revision, PMU names only; independent Vulkan physical-device query for one AMD device under the Steam user's privileges. No logical device or GPU command submission. Only allowlisted extension names, API version and queue family capabilities/count/timestamp bits returned. No claim that an extension is enabled in Witcher's device, or that its associated optional feature bits are supported. No assumption that the independent ICD query is the game's exact Vulkan device.

## Interpretation and follow-on
- Existing native module inode evidence is stronger than filename candidates. Actual successful FFX dispatch, context and live resource ownership remain required for texture sampling.
- FSR/XeSS/Streamline resource tagging may provide depth/motion/color/masks; it does not establish that geometry/material buffers are accessible.
- GPU clocks/occupancy/memory traffic are distinct; mem_busy_percent is utilization, not bandwidth. PMU presence is not a permission or measurement check.
- Timestamp-capable queues are an eligibility signal for an owner-integrated GPU phase profiler. Device extension enumeration is a capability signal, not actual GPU inference throughput.
- If a capability is unavailable, the report retains that fact, not a fabricated zero. Existing 0.4.34 measurements remain valid.
- Use one standard gameplay measurement to inspect all newly available receipts before selecting further binding. Do not collect multiple separate diagnostics.
Sources: https://steamdb.info/depot/292032/ ; https://steamdb.info/depot/2684662/ ; https://docs.kernel.org/gpu/amdgpu/thermal.html ; https://www.intel.com/content/www/us/en/developer/articles/guide/xe-super-sampling-developer-guide.html ; https://registry.khronos.org/vulkan/
