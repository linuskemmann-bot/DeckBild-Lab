# DeckBild neural-render measurement plan
2026-12-02 — research plan, not a production capability declaration.

## Goal
Develop a platform-appropriate, temporally stable neural appearance-enhancement pipeline inspired by public DLSS 5 research. Do not equate DeckBild with NVIDIA's proprietary model or claim the exact model architecture. Keep native Witcher FSR and the one-button Lab contract intact. No raw gameplay capture or upload by default.

## Public evidence and inputs
- NVIDIA ADLR: https://research.nvidia.com/labs/adlr/DLSS5/ — public conditioning: rendered frame, engine motion vectors, temporal state, artistic-direction values.
- AMD FSR SDK: https://gpuopen.com/manuals/fsr_sdk/techniques/super-resolution-upscaler/ — color, depth, motion, jitter, exposure, optional masks and context conventions. A supplied resource is not evidence that its content is valid.
- Local private receipt a676ce2ac34ec5520199798297ca4ea96eccad0b: Witcher DX12 directly imports the five AMD loader entry points; loader and upscaler mapped. Actual game runtime dispatch remains unverified. Keep private raw report in private repository; no paths or identifying data here.

## Measurement tiers
| Tier | Inputs | Acquisition / evidence |
|---|---|---|
| A: released performance baseline | frame count, time, p95/p99 histogram bounds, CPU/GPU utilization, clocks, temperature, power, VRAM/GTT/RAM/swap, 30s windows | Lab 0.4.33, game report confirmed |
| B: sampled native descriptor metadata | render/output/depth/motion extents, formats, states, motion scale, jitter, engine delta, pre-exposure, near/far, FOV, world units, reset/sharpening, optional exposure/reactive/transparency presence | experimental forwarding receipt v2; original FSR call must succeed, no texture dereference, no GPU execution claim |
| C: actual native GPU contents | bounded depth/motion histograms, valid fractions, directional/coherence and disocclusion metrics, optional mask histograms, scene-linear luminance/chroma, HDR encoding and exposure statistics | GPU-only sampling after qualified list/queue ownership and fences; preserve source resources; no raw export |
| D: extended engine semantics | normals, albedo, roughness, metallic, material IDs, camera matrices, motion convention, UI separation, direct/indirect light, reflections, translucency | need verified engine or G-buffer integration; never infer semantic identity from format alone |
| E: model profiler | separate GPU timestamps for pre-processing, inference, temporal warp, enhancement and composite; transfer costs, peak allocation, bandwidth, precision, dispatch sizes, per-stage errors and fallback | isolated known workload first; then actual GPU with calibrated timestamps; no inference on the released game path |
| F: quality evaluation | aligned reference frames/sequence, temporal warping residual, ghosting, flicker, edge preservation, illumination/material plausibility, HUD fidelity, PSNR/SSIM/LPIPS where appropriate | opt-in local test assets or controlled sequences with lawful reference/training rights; human visual evaluation; no raw private gameplay upload by default |

## Experimental discipline
- Separate engine-reported frame delta from measured GPU timestamps and presented-frame intervals; separate real versus generated frame rates.
- Distinguish sampled reset flags from total reset events and mask presence from mask content.
- Record actual resolution, model ID/weights digest, backend and precision, fixed scene/camera route, quality settings and comparable warm-up, thermal and power conditions.
- Compare baseline vs observation-only first, then model off vs on. Report visual equivalence for forwarding/observation-only, overhead and percentile frame pacing; no bit-exact target for intentional enhancement.
- Preserve native FSR; measure target budget with headroom, not only mean FPS. 45 FPS implies 22.22 ms per presented frame; measured baseline ~19.69 ms average, arithmetic margin ~2.53 ms, not an actual GPU compute budget.
- Benchmarks must not run while a game is active. Drop telemetry rather than block the render thread; bounded samples and allocations; private report only.
- Existing isolated FSR 2.3.4 and 3.1.6 WARP parity is not physical Steam Deck performance evidence. Quality metrics and training data are not interchangeable with aggregated telemetry.

## Next implementation gates
1. Establish safe game launch/rollback and real runtime dispatch receipt from Witcher on Proton; current session forwarding is research-only.
2. Connect bounded native receipt to the existing one-button session and report; no second user-facing measurement control.
3. Prove game command-list generation, ownership, states and queue retirement before issuing GPU copies.
4. Qualify observation overhead on physical hardware and then add stage timestamps and independent model benchmark.
5. Controlled quality dataset and adaptive model tests; no claim of production neural rendering until measured.

