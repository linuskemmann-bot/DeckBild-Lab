# Native render probe — research contract

Goal: collect depth and motion from actual FSR input resources while preserving game-native FSR. The published Lab controller must not modify the game, load experimental code or replace the upscaler in Spielstandard. This research path is not a native-game integration yet.

## Interface and gates

1. Discover exact provider ABI and actual dispatch call; a loaded DLL alone is insufficient. Prefer an official instrumentation interface or a separately qualified transparent forwarding layer that preserves the original implementation. Statically linked or inaccessible providers remain unsupported.
2. At a verified dispatch boundary obtain authoritative depth and motion resource descriptors, SRV format, sample count, extent, depth convention, motion units/scale and jitter convention. Never guess semantic resources from their format. Reject unsupported typeless, multisampled, aliased or unknown resources.
3. Host must prove ownership, resource state, queue and lifetime and restore states and descriptor bindings exactly. Use a separate diagnostic compute pipeline and private output allocation. Do not write to original depth/motion or color. Do not enqueue if proof is incomplete. No hot injection or replacing loaded modules.
4. BufferStatistics.hlsl is the first bounded reduction kernel: 35 uint counters, maximum 4096 spatial samples per invocation, normalized depth and pixel-space motion magnitude histograms. Inputs may use different extents. Invalid samples counted separately by subtraction. Host must verify dimensions and finite motion scaling, allocate/zero the private output, bind read-only views, dispatch ceil(grid/8) groups, and use a fence-backed nonblocking readback; never stall render queue for CPU readback. Drop samples if busy.
5. The host must measure model-off vs observation-only output equivalence, GPU time and memory overhead, device removal, reset, resize, context destruction, cancellation, and repeated start/stop. A hardware test does not qualify the actual game. No active renderer or GPU dispatch in the release until the integration passes all gates.
6. Lab remains sole session controller and report owner. Export bounded aggregate statistics with provenance and coverage, never raw frame buffers or unrelated process data. Spielstandard stays untouched until a non-mutating route is demonstrated. An explicit missing state is valid.

## Current qualification

- Isolated WARP shader and official SDK descriptor adapter: passed (run 46978950610).
- Actual AMD FSR 3.1.6 provider, synthetic textures, copied depth/motion histograms and exact observed/baseline output equality: passed (run 46979766956).
- Native ABI preflight: PE64 direct/delay import inspection and export validation, read-only. This is eligibility evidence only; it cannot establish a game's dynamically resolved dispatch or exact SDK version. Game binaries have not been examined.
- PrivateSnapshot: new queue/list/generation-bound private completion fence; no retirement by unrelated fence or timeout. Host must serialize queue execution and signal, prove single submission and retain pending resources across failed signaling. New qualification pending.
- Missing: a verified game-owned call/queue/lifetime producer for the native Witcher FSR path, measured physical GPU overhead, game-side report transport, and deployment/rollback. No game loader replacement or injection is provided. No new published version.

The production report still summarizes available adapter statistics and observed descriptors, not actual native depth or motion arrays. Keep game-native FSR unchanged; do not ask for another full gameplay measurement until native collection is integrated.


## Witcher native ABI evidence (2026-12-02)

- SteamDB binary depot 292032 lists the native DX12 loader, upscaler and frame-generation DLLs: https://steamdb.info/depot/292032/apps/
- An independent, limited Witcher 5.00b CrossOver compatibility experiment reported forwarding the five FFX entry points including ffxDispatch to the original loader: https://www.codeweavers.com/compatibility/crossover/forum/the-witcher-3-wild-hunt?msg=361009 . Not a Steam Deck qualification, not evidence that the actual active upscale descriptor has been captured, and no third-party proxy code is adopted.
- Lab 0.4.33 candidate adds read-only static PE64 named import/delay-import and export evidence for the installed loader, plus live module identities (device/inode) to handle Proton mount aliases. It sends only allowlisted technical fields in the existing private report; no paths, executable data, or modifications to the game. A short measurement with confirmed stock profile and running Witcher is sufficient for this evidence.
- Keep dispatch_verified=false in the static ABI receipt. The actual runtime call, context/provider identity, and resource state/ownership still need direct game evidence before enabling native GPU copying. Missing/unknown is an honest outcome.
- The GPU histogram path has passed isolated provider tests for 2.3.4 and 3.1.6 (run 46981643384); not a game test. The diagnostic package is distinct from the native GPU integration.
