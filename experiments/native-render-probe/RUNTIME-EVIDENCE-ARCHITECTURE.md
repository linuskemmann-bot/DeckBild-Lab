# Runtime evidence integration — research checkpoint

## Established by the actual game report
The retail DX12 executable directly imports FidelityFX `ffxDispatch` and Streamline `slSetTagForFrame` / `slSetConstants`; native AMD loader and upscaler mappings were verified. XeSS and other graphics APIs remain alternatives, not evidence of use. Archive inventory identifies material/texture/mesh resources, not live render targets. No successful live FFX call, live Streamline tag, or native GPU readback has yet been obtained from Witcher.

## New research components
- `SemanticTagProbe.h`: official Streamline header ABI, 73 roles, explicit resource lifetime and dimensions, unchanged forwarding; no resource dereference beyond SDK descriptors.
- `SemanticConstants.h`: camera transforms, jitter, motion convention, near/far/FOV and reset flags; nullable unknowns, no world position.
- `SemanticSessionAccumulator.h`, `SemanticIntervalJson.h`: nonblocking interval capture with generation isolation, counts across multiple passes, serialization off the render thread; contention coverage unknown, not zero.
- `SemanticStatistics.hlsl`: private bounded scalar/channel histograms for explicitly decoded normalized, signed and HDR channels. Seven isolated D3D12/WARP fixtures validate counters. The test owns resources, list, queue and fence. This does not qualify use on a game-owned queue or prove a live buffer's encoding.
- `forwarder_abi.py`: full local PE export surface and hashes, including ordinals/aliases; rejects unqualified export shapes. No game DLL build/install performed.
- `native_session_host.py`, `semantic_session_receipt.py`: research-only verified-owner session marker and bounded complete-line FFX/semantic readers, exact run/sequence, isolated failed streams and frozen stop snapshot. Requires an explicitly authorized already qualified host; caller must manage durable ownership journal and actual process proof.
- `native_render_evidence.py`, `fixed_report.py`, `fixed_measurement.py`: strict unified receipt, role/extent association, same run, optional negotiated `native_snapshot` operation; existing one-button/outbox flow; legacy hosts unchanged and no automatic adapter install.
- `analyze_measurement.py`: offline evidence grades and candidate route mapping; independently distinguish metadata, reported histograms and verified GPU execution.
- `render_inventory.py`: matched-client DRM time deltas with contributor counts, including missing counters and changing client sets.

## Critical remaining gate
The released DeckBild 0.3.78 / Lab 0.4.36 combination has no live native producer. The new Lab receiver can be tested with a negotiated mock host, but a production DeckBild host must advertise the protocol only when an independently qualified observer is loaded and session ownership is established. The owner previously prohibited DLL/INI/launch-option changes in Spielstandard. A transparent prelaunch observer, if authorized later, must preserve exact FSR provider and complete ABI, prove Proton game launch and image parity, and restore the original files safely. Do not silently change stock or substitute FSR 3.1. Streamline may not tag material resources with the selected AMD profile. Actual resource states, subresource ranges, encoding, descriptor ownership, same queue and fence retirement must be proven before GPU operations; a metadata tag is not that proof. GPU material statistics and all proprietary neural-model research remain non-production.

No further game test requested until a real producer/host route is qualified. No raw gameplay textures, private reports, local paths or credentials in this repository. No new release or device installation in this checkpoint.

## Qualification
[Semantic ABI, session, camera and WARP fixtures](https://github.com/linuskemmann-bot/DeckBild-Lab/actions/runs/46996423597).
[Final report integration and legacy regression](https://github.com/linuskemmann-bot/DeckBild-Lab/actions/runs/46996685679).
[Previous successful report integration](https://github.com/linuskemmann-bot/DeckBild-Lab/actions/runs/46996447602).
