# FFX native observer candidate — qualification boundary

This checkpoint implements a concrete metadata-only producer for an already
authorized, previously installed observer. It is not registered by the released
DeckBild host, and no game files are modified by this code.

- `SessionReceipt.h`: pre-dispatch copy of the bounded FFX descriptor; only a
  successful original return submits a background write. Invariant numeric
  locale, 35-minute marker age cap, no GPU commands, no raw texture bytes.
- `qualify_ffx_forwarder.py`: strict comparison of all five export names,
  exact ordinals, local digests; reject unknown, alias, ordinal-only or forwarded
  export shapes rather than assume compatibility.
- `qualified_ffx_producer.py`: trusted explicit authorization, exact discovered
  DX12 folder, hashes for executable, candidate, original backup and upscaler,
  immutable file identities and unique same-UID process generation. Checks
  actual mapping of all four files; no memory read beyond /proc mapping metadata.
  Host death leaves a marker with a hard expiration, not a forever-active probe.
  Marker ownership and process identity are different: on loss of qualification,
  revoke only the marker this host owns and do not report the ambiguous data.
- `native_session_host.py`: exact marker revocation, stable snapshot after normal
  game exit, and independent FFX/semantic receipt validation.

## Gates before a physical trial
1. The public signed SDK fixture is not Witcher's shipped binary. The actual
   original game loader's complete export surface, file digests and provider
   compatibility must be compared locally. No assumption that the shipped
   loader matches the SDK test fixture.
2. Integrate the concrete producer into a trusted DeckBild host construction
   and establish an exclusive game-launch/install lease and recovery journal.
   Test the real Steam/Proton launch and exact original-file restoration.
3. Only after explicit user authorization of the temporary native loader
   forwarding may the observer be installed in the stopped game. Preserve the
   original AMD loader and provider; do not silently change Spielstandard,
   upscaling or frame generation. Stop measurement without exiting the game;
   restore files only after game exit. A marker TTL does not replace rollback.
4. The first device trial is metadata only (FSR descriptors). No game-owned
   GPU command list, texture sampling or Streamline material capture is enabled.
   Do not report GPU content, material tags or image parity on physical hardware
   until separately proven.

Qualification run: https://github.com/linuskemmann-bot/DeckBild-Lab/actions/runs/47065504504 .
The Linux proc fixtures are synthetic, while the Windows WARP fixture exercises
the public AMD provider. Neither is the installed Witcher process. No release.

## Fixed-stage integration (development only)
The existing FSR child now attempts the isolated trial after the compatibility and timing tests. The CI artifact contains a separately hashed provider-qualification payload; package it under fsr-benchmark/provider-qualification in a future qualified Lab package. The trial is restricted to the exact loader and provider fingerprints received on 2026-12-03 and the Deck AMD adapter (PCI device 5173). Missing bundle, changed game files, and lack of idle capacity block the trial without inventing success. The private FSR report retains only an allowlisted status and dispatch sample count; game qualification and runtime approval remain false. No live injection, game launch, new UI control, or release in this checkpoint.

## Packaging checkpoint
The candidate package is built from the SHA-256-pinned public 0.4.39 ZIP, preserves all existing pacing measurements and unchanged entry permissions, and adds only the isolated test payload and its Python controller. The real WARP forwarded-SDK test must produce a valid observer receipt and identical output before the full package qualification can succeed. No release publication is enabled by this workflow. Physical exact-game compatibility, and live observation, are still unproven.

2026-12-03: run 47175307850 passed the actual forwarded SDK/WARP output parity and emitted one valid observer sample. The candidate ZIP was built successfully, but three package tests failed because newer experimental compact-cost fixtures were run against the unchanged released native evidence decoder. Keep the 0.4.39 package decoder, use its previously qualified fixture revision 7dc5854c3dbe705e2669609676d276870aed0398 for the packaged native tests and run the experimental compact-cost tests separately against their research source. No test removed from qualification and no cost decoder silently enabled.

2026-12-03: run 47176254151 passed the actual WARP check and all 15 research-format tests. Package qualification stopped before the remaining release suite because the older pinned native fixture tree does not contain test_pacing_analysis. Restore the exact two pacing analysis files from public 0.4.39 source 371fceee4e86f143d75d2a18a2b0ebc8f8b4e570, verify their Git blob identities, and retain every suite. The fixed measurement test now checks the private outbox retains the provider receipt. No game installation mutation or live observer activation.

2026-12-03 physical Lab 0.4.40 report 30c0f21d497ceff4283a761160ead439f81d49cb: regular FSR GPU fixture passed; exact-game isolated provider_trial failed with no samples. The generic old failure code cannot establish which step failed. Next candidate 0.4.41 removes the unrelated runtime histogram shader from the metadata parity route, queries the installed loader for a compatible 3.1.x version rather than requiring 3.1.6, pins the same selected version for the forwarded comparison, and preserves only fixed diagnostic stages/exits (no raw stdout or paths). No live installation or automatic model activation.

0.4.41 follow-up: make the shipped controller mark FSR partial when timing passes but the separate observer trial does not. Persist the sanitized provider result in the existing UI progress field; no extra control. Package regression explicitly tests absent, blocked, failed and successful provider outcomes and preservation of timing. Old receipts remain readable.

Read-only analysis checkpoint: research decoder accepts 0.4.39–0.4.41 and the released p95/over33 window format. Provider gate analysis preserves failure classification, checks independent AMD and environment fingerprints before advancing the isolated milestone, and never authorizes installation or runtime. This change is outside the already pinned 0.4.41 package and publication workflow.

2026-12-03 physical 0.4.41 receipt fc4288af2fe65a05b2994dcd7d3f74eb1afb566e ended with supervisor_failed, no ordinary FSR receipt or detailed provider evidence. Actual cause unknown. 0.4.42 separates compatibility and timing checkpoints from final optional result, validates and retains them on child errors, and adds bounded supervisor failure classification. Cancelling before the game starts is recorded as cancelled rather than failed. The five fault-injection tests run against the extracted package. No live installation or active model execution.

2026-12-03 physical 0.4.42 receipt 441cb2130b2eebc891995c212c91e80ca622e70d: verified FSR compatibility and all three GPU timing targets preserved; gameplay correctly cancelled; optional Python child exited 1 after timing checkpoint. Exact Python cause not known. Separate pure receipt schema from provider execution, launch optional test in independently isolated Python interpreter, return bounded phase/exit diagnostics even on import errors, protocol errors, timeout or child cleanup failure. Test real isolated interpreter entrypoint and schema import independence before publishing any subsequent package.

2026-12-03 physical Lab 0.4.43 milestone: exact copied-game loader/provider on AMD device 5173 reported FSR 3.1.5, output_equal=true, one successful dispatch receipt, passed full FSR compatibility and all three timing resolutions. This is the first passing isolated physical game-provider trial; no actual game was launched. Root cause of older Python child exits remains unconfirmed. The read-only evidence binding validates the full canonical receipt and compares all three current binary identities, records a local executable fingerprint and does not create an install manifest, grant consent, or activate the producer. The next gate is a real exclusive Steam launch/install lease plus durable recovery and explicit consent. No game files changed and no new Lab release is needed for this research change.

Next research checkpoint: read-only recovery inventory classifies clean/original, journal-only, backup-ready, staged, installed and conflicting states. It never creates the game-directory lock or claims mutation permission. A separate guarded restore revalidates exact expected hashes and marker absence under the caller's externally enforced exclusive lease; unknown Steam updates, missing backup, links, corrupt journals and active markers are not overwritten. Transaction file and directory ownership checks tightened. All new mutation tests operate only in disposable temporary directories. Production lease provider and explicit consent remain unavailable; no host registration or game installation change.

Alternative no-replacement route, research only: use a private staged DX12 directory mounted over a synthetic original within a Linux mount namespace. The original host tree is read-only in the fixture; only the private view can receive the session marker. No overlayfs/reflink requirement, no real game path or Steam launch. Source: https://github.com/containers/bubblewrap (mount namespace and bind mounts); nested Steam pressure-vessel compatibility is explicitly unknown (https://github.com/ValveSoftware/steam-runtime/issues/826). The synthetic actual-kernel result may be blocked; that is not evidence of working Proton. Future gates: exact copy inventory, verified process-visible file identities, Steam/Proton namespace propagation, private marker location, unchanged ordinary launch, and explicit consent. Preserve existing rollback route as separate research. No production changes.

Namespace initial CI 47193272565: 5/5 simulated tests passed; actual kernel fixture blocked because bwrap was absent. The next CI uses Ubuntu 22.04 and installs only the distribution Bubblewrap package on the disposable runner (no security policy/sysctl changes and no Steam Deck changes). Added a research-only private staging context: bounded copy of selected DX12 directory using no-follow directory-relative descriptors, rejects links/special files/case collisions/existing journals, hashes source and candidate, verifies original and resource copies, detects changed source inventory, cleans scratch on exit. All five staging tests use synthetic files. Evidence is advisory, never permission to install or launch. No game data is uploaded or copied into the repo; Proton and actual game compatibility remain unproven.

2026-12-03: namespace/staging CI 47193982943 succeeded: 10/10 tests and actual non-root Linux namespace passed with private marker and host unchanged. Added a separate real Wine proof that compiles small synthetic PE consumer/original/forwarder binaries; uses the existing checked private staging code; invokes stock-before, private forwarding, stock-after in separate bubblewrap namespaces, a disposable Wine prefix and no network namespace access. Only the private view and disposable runtime are writable. The synthetic loader must forward value 17 unchanged and expose a separate observer marker; stock must never see it. No actual FFX or game files involved, no Proton qualification claimed. No device or production changes.

Wine CI 47194410470: 10/10 source tests passed but stock_before exited 1 before private forwarding. This is not a failure of the observer and cannot qualify Wine. The next fixture selects the distribution wine64 executable when present, checks ordinary host Wine in a disposable prefix, tests strict and minimal mount namespace capabilities separately, and uses distinct fresh prefixes for each test. Minimal mount-only is explicitly not network/PID isolation; it is a synthetic compatibility probe, not a production sandbox. Bounded diagnostics distinguish the phases and CI-only synthetic logs expose the startup failure. No game path or SteamOS policy changed.

Wine CI 47194906493: 13/13 source tests passed; the ordinary Wine64 baseline and both namespace capability checks passed. Both namespace stock runs failed at wineserver mkdir /run/user/1001/wine/... with a read-only filesystem, before the DLL comparison. The synthetic namespace now mounts a fresh mode-0700 directory over the invoking UID's runtime directory inside the child only. It never grants access to the actual host socket directory or changes host policy. Session bus and socket environment overrides are removed from the fixture. The real Wine rerun must prove stock/private/stock; Proton and actual game remain unqualified.

Private-view host identity research: the previous qualified producer only recognizes inodes of the original Steam installation. A copied namespace view therefore needs a separate proof. New read-only guard checks a caller-owned PID, stable start time, distinct mount namespace, pinned bytes of all four private binaries, exact process-visible inode identities via procfs root and all four mapped identities. Missing permission, incorrect namespace, stale PID or mismatched mappings fail closed. Five synthetic tests cover these cases. No marker, host registration or production launch; actual SteamOS procfs visibility and ownership remain unproven.

Private-view session adapter research: analysis run 47195751437 passed 52 tests including all five synthetic private process identity cases. The new PrivateProducer reuses HostSession and canonical metadata evidence in a strictly separate private directory. Caller-supplied owned PID and explicit revocable consent are mandatory; mismatched PID, profile or runtime identity deny collection. Cleanup revokes the exact owned marker even after consent loss; failed cleanup retains the session for retry. The adapter does not launch a process, create a trusted host registration or install files. Actual private-view Wine/Proton execution and host lifetime/lease enforcement remain prerequisites. Six synthetic lifecycle tests added.

2026-12-03: private session adapter analysis CI 47196017114 succeeded (63 tests). Wine socket correction CI 47195399924 was still installing distribution packages at this checkpoint. Added a separate, unregistered research physical namespace harness: exact known original/provider/candidate hashes, existing FFX trial and independent PE dispatch receipt, direct Proton only, fresh disposable prefix per variant, strict namespace with physical DRM access and private runtime socket directory. Both variants see the same synthetic direct directory path; the forwarded variant overlays only its copied fixture sibling and the host baseline must remain unchanged. No actual game path is ever a mount target; no live game launch, new release, device changes or fallback to a weaker sandbox. Five source regression tests, no claim of actual Proton execution yet. Before device use qualify the harness and integrate it into the fixed one-button idle measurement supervisor with bounded lifetime and canonical private upload.

0.4.44 research package candidate: physical Proton namespace source analysis 47196485355 passed 68 tests. Added a separate strict namespace receipt, independent isolated worker mode and third supervisor checkpoint after the successful ordinary provider trial. The optional namespace test cannot erase that result or earlier compatibility/timing evidence. A bounded blocked/failed namespace result is separate from the provider result; the fixed one-button controller shows partial and a fixed status string. The copied-binary test uses only DRM render nodes, fresh prefixes, no game-directory mounts and no network. Package qualification initiated; no publication until validation. Wine proof still pending. No new authorization, game launch or production changes.

2026-12-03: exact candidate Wine run 47197031940 succeeded: 13/13 source tests, real strict namespace stock-before/private-forwarded/stock-after, marker in private view, clean staging, unchanged host. Windows SDK qualification in run 47197031787 also passed; final release ZIP qualification still pending at this checkpoint. The actual 0.4.43 private device report confirms GE-Proton10-32/direct, all four preflight stages passed. Read-only gate analysis now retains successful ordinary provider evidence if the new namespace test fails and checks same FSR version plus the independently reported successful direct route before advancing namespace evidence. It never approves the actual game or runtime. This analysis-only commit is separate from the pinned 0.4.44 build.
