# Material and engine resource discovery — Lab 0.4.36

## Scope and evidence
Read-only directory indexing of known Witcher base-game and expansion bundles using POTATO70 v3/v5 index formats. Layout references: https://github.com/Systemcluster/w3edit/blob/main/src/bundle.rs and https://github.com/WolvenKit/WolvenKit-7/blob/main/WolvenKit.Bundles/Bundle.cs . Candidate files are based on the retail Steam depot 292031 (https://steamdb.info/depot/292031/manifests/) and REDkit documentation (https://cdprojektred.atlassian.net/wiki/spaces/W3REDkit). No external extractor, executable loading, payload decompression, proprietary shader copy, or game modification.

The one-button stock measurement starts a low-priority non-root helper alongside performance collection. It stops after a 12-second index budget, 160 MiB aggregate index bytes and 64 MiB per archive; the enclosing worker timeout is 18 seconds. Only complete records and bounded aggregate counts, fixed archive labels, known cache names and keyword evidence from selected configuration/engine script files are returned. Unknown archive layouts, invalid offsets, truncated reads, unavailable files and budget-exhausted indices have explicit states. Partial prefix coverage is not statistically representative. No raw resource names, paths, data, config values or shader content are exported.

## Evidence-to-binding route
- Material instances/graphs (.w2mi/.w2mg), mesh (.w2mesh), texture (.xbm), cubemap, array, terrain, entity and effect candidates: static inventory only. To establish material channels, inspect legitimate engine-owned definitions via REDkit or a controlled scene, then match actual runtime resource tagging and producer/consumer pass boundaries.
- Albedo, normal, roughness, metallic, AO, emission, opacity, skin, hair, water, vegetation, lighting, reflection, shadows, fog, G-buffer, camera, depth/motion, postprocessing and upscaling: naming hints, not confirmed GPU semantics. Short texture suffixes remain uninterpreted naming conventions. Cached shaders/PSO/texture/dependency files indicate a storage route, not a callable render interface.
- Selected engine configuration and script token hints can narrow the subsequent interface investigation, but do not expose live user settings or prove a native function is callable.
- Continue to use the previous PE imports/exports, Vulkan capabilities, exact-file module mapping and DRM client counters. A runtime FFX/engine adapter with verified ABI, resource lifetime, command queue, state and ownership remains necessary before sampling actual native GPU textures.
- Do not use archive naming to infer that a G-buffer channel is currently rendered. No material, color, depth, motion, lighting or normal readback is included in this release. No neural model is executed.

Package qualification: https://github.com/linuskemmann-bot/DeckBild-Lab/actions/runs/46991107978 .
