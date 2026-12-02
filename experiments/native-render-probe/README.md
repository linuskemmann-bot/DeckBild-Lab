# Native render probe — research contract

Goal: collect depth and motion from actual FSR input resources while preserving game-native FSR. The published Lab controller must not modify the game, load experimental code or replace the upscaler in Spielstandard. This research path is not a native-game integration yet.

## Interface and gates

1. Discover exact provider ABI and actual dispatch call; a loaded DLL alone is insufficient. Prefer an official instrumentation interface or a separately qualified transparent forwarding layer that preserves the original implementation. Statically linked or inaccessible providers remain unsupported.
2. At a verified dispatch boundary obtain authoritative depth and motion resource descriptors, SRV format, sample count, extent, depth convention, motion units/scale and jitter convention. Never guess semantic resources from their format. Reject unsupported typeless, multisampled, aliased or unknown resources.
3. Host must prove ownership, resource state, queue and lifetime and restore states and descriptor bindings exactly. Use a separate diagnostic compute pipeline and private output allocation. Do not write to original depth/motion or color. Do not enqueue if proof is incomplete. No hot injection or replacing loaded modules.
4. BufferStatistics.hlsl is the first bounded reduction kernel: 35 uint counters, maximum 4096 spatial samples per invocation, normalized depth and pixel-space motion magnitude histograms. Inputs may use different extents. Invalid samples counted separately by subtraction. Host must verify dimensions and finite motion scaling, allocate/zero the private output, bind read-only views, dispatch ceil(grid/8) groups, and use a fence-backed nonblocking readback; never stall render queue for CPU readback. Drop samples if busy.
5. The host must measure model-off vs observation-only output equivalence, GPU time and memory overhead, device removal, reset, resize, context destruction, cancellation, and repeated start/stop. A hardware test does not qualify the actual game. No active renderer or GPU dispatch in the release until the integration passes all gates.
6. Lab remains sole session controller and report owner. Export bounded aggregate statistics with provenance and coverage, never raw frame buffers or unrelated process data. Spielstandard stays untouched until a non-mutating route is demonstrated. An explicit missing state is valid.

Current status: shader source only; host binding and actual GPU execution not qualified. The release-side report summarizes available adapter statistics and observed FSR descriptors, not actual native depth or motion arrays.
