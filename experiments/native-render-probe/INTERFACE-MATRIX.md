# Render interface discovery and binding matrix (2026-12-02)

## Qualified device evidence
The user's private 0.4.33 report confirmed DX12, native AMD loader and upscaler mappings, and all five direct imports/exports (including ffxDispatch). This identifies the entry point, not runtime descriptor contents or GPU execution. Do not copy private raw reports to this repository.

## New installed diagnostic 0.4.34
Exact qualified archive SHA-256: f44e80f3a26e1ee54fe234d3ac9640dc4bec7fa72d2de2b286caf2fa2a4e9781.
Release qualification: https://github.com/linuskemmann-bot/DeckBild-Lab/actions/runs/46987327014 (55+64 tests, 64 repeated measurement cycles, package/download parity). The one-button controller remains unchanged at the UI boundary. Only read-only file and process diagnostics; no new native binary is installed.

## Source and binding map
| Desired data | Candidate acquisition boundary | Evidence required before binding |
|---|---|---|
| Pre-upscale scene color, depth, motion, exposure and reactive/transparency masks | Game direct ffxDispatch import via amd_fidelityfx_loader_dx12.dll and actual upscaler provider | Runtime successful upscale descriptor, context and ABI; actual resource format, dimensions, flags, state, lifetime and queue proof before any copy. |
| Jitter, scale, frame delta, camera near/far/FOV and reset | Same FFX descriptor and context-creation flags | Qualified sampled session receipt v2; null/unknown kept distinct. Sampled metadata is not a GPU measurement. |
| Rendered output | FFX output resource before downstream UI/postprocessing; DXGI swapchain for final presented output | Actual producer/consumer order and format/encoding, fence and queue ownership; do not assume equivalence to post-HUD frame. |
| Native vs generated frame count | FFX frame generation context and presentation boundary; alternative XeSS FG/Streamline only if active | Actual frame-kind evidence and present sequence. Loaded FG library alone insufficient. |
| Geometry/material channels, normals, albedo, roughness, metallic, object IDs | Engine-owned REDengine G-buffer/render graph or documented REDkit renderer/controlled asset scene; D3D12 resources are candidate catalog only | Semantic naming or engine-owned resource declarations, known layouts and render pass order. No guessing semantics from formats or memory addresses. |
| Direct/indirect light, reflections, translucency | Engine render-pass declarations and validated resource catalog | Verified light-space/scene-linear encoding; specific producer and resource role. No generic inference from SSAO or ray reconstruction DLL presence. |
| GPU phase timing | Owner-controlled D3D12 query heap and queue timestamps; Vulkan timestamp queries on known supported queue families | Queue frequency, query validity, exact submission and asynchronous resolve; separate CPU time, presented-frame time and GPU duration. |
| Memory pressure and GPU client workloads | Linux amdgpu DRM fdinfo for verified single process, existing sysfs host metrics | Driver-reported units and stable client identity across samples; no sum of shared memory; aggregate busy time can overlap across engines. |
| Real memory bandwidth, caches, wave occupancy | Documented hardware performance counters or isolated microbenchmarks | Supported device counter interfaces, privileges, units, sampling effects; never infer bandwidth from memory clock or occupancy from engine busy time. |
| FP16/INT8/model costs | Isolated owned D3D12/Vulkan compute workload, later actual model graph | Same test inputs, weights/precision/backend identifiers, measured GPU timing, resource peaks and numerical quality. |
| Ghosting, flicker, perceptual fidelity | Aligned reference and enhanced sequences, known motion/depth convention | Explicit opt-in local capture or controlled synthetic/reference assets; no raw gameplay upload by default. |

## Local identification rules
- Installed file presence, PE import edges, exact same-file FSR mapping and runtime module basename candidates have distinct evidentiary strengths.
- A DLL present on disk or mapped is not proof of dispatch. The 0.4.34 inventory is a way to narrow interfaces, not a way to obtain texture contents.
- GPU client counter samples remain optional. Multiple client memory allocations may overlap, so the reported memory statistic is a per-client maximum, not total game memory. Engine busy time may overlap and is not normalized utilization.
- Only inspect known files and matched Witcher process; no game modification, elevated privileges, executable loading, raw shader extraction or raw memory reads in the installed diagnostic.

Sources: SteamDB depots 292032 and 292042 (candidate binary names); Linux kernel DRM usage stats (https://docs.kernel.org/6.14/gpu/drm-usage-stats.html); Microsoft Direct3D12 timing (https://learn.microsoft.com/en-us/windows/win32/direct3d12/timing); AMD SDK commit 7539ae8b6568ad29ed78a753404351daf3b5cca7 for official descriptors. Public file listings may differ from the installed build.

## Next gate
Use a normal 4–5 minute stock measurement with the new package. Read the actual inventory/DRM receipt, not just UI indicators. Then select the minimal native runtime adapter route and prove launch/rollback and real dispatch before GPU access. Experimental forwarder/session v2 and isolated provider tests are not included in 0.4.34. Do not claim all desired channels are reachable.
