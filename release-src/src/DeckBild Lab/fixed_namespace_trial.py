"""Private namespace measurement using the exact pinned fixture, idle only."""
import os,json,tempfile
from pathlib import Path
from adapter_discovery import inspect_witcher
from observer_preflight import scan,LOADER,PROVIDER
from game_provider_trial import checked_file,TrialError
from provider_trial_receipt import FILES,CANDIDATE,LOADER_HASH,PROVIDER_HASH
from private_proton_fixture import qualify,Blocked,NamespaceFailure
from namespace_trial_receipt import result,canonical

def run_private(bundle,home,route,idle):
    if not idle():return result("idle_or_memory")
    bundle=Path(bundle);home=Path(home)
    try:
        if bundle.resolve()!=bundle.absolute() or not bundle.is_dir():return result("bundle_invalid")
        m=bundle/"manifest.json"
        if m.is_symlink() or not m.is_file() or m.stat().st_size>4096:return result("bundle_invalid")
        hashes=json.loads(m.read_bytes())
        if set(hashes)!=FILES or hashes["NativeSessionForwarder.dll"]!=CANDIDATE:return result("bundle_invalid")
        with tempfile.TemporaryDirectory(prefix=".deckbild-private-payload-",dir=home) as tmp:
            stage=Path(tmp)
            for name in sorted(FILES):(stage/name).write_bytes(checked_file(bundle/name,hashes[name]))
            if not idle():return result("idle_or_memory")
            info=inspect_witcher(home,include_paths=True)
            targets=[t for t in info.get("targets",[]) if t["mode"]=="DX12"]
            if info.get("state")!="found" or len(targets)!=1:return result("game_identity_changed")
            folder=Path(targets[0]["folder"]);pre=scan(home,os.geteuid())
            if folder.resolve()!=folder or not pre["abi_match"] or pre["loader"]["sha256"]!=LOADER_HASH or pre["upscaler"]["sha256"]!=PROVIDER_HASH:return result("game_identity_changed")
            try:
                v=qualify(folder,stage/"NativeSessionForwarder.dll",stage/"provider-fixture.exe",stage/"BufferStatistics.hlsl",route,home,idle)
            except Blocked:return result("prerequisites") if idle() else result("idle_or_memory")
            except NamespaceFailure as e:
                return canonical(result("trial_failed",stage=e.diagnostic["stage"],child_exit=e.diagnostic["child_exit"],diagnostic={"mode":e.diagnostic["mode"],"outer_exit":e.diagnostic["outer_exit"],"category":e.category}))
            except TrialError as e:return result("trial_failed",stage=e.diagnostic["stage"],child_exit=e.diagnostic["child_exit"])
            if not idle():return result("idle_or_memory")
            if not (v["schema"]=="private-namespace-provider-research-v1" and v["scope"]=="copied_game_binaries_private_namespace_physical_d3d12"
                and v["original_fixture_unchanged"] is True and v["output_equal"] is True
                and all(v[k] is False for k in ("actual_game_route","game_qualified","runtime_approved","installation_authorized"))
                and (v["loader_sha256"],v["provider_sha256"],v["candidate_sha256"])==(LOADER_HASH,PROVIDER_HASH,CANDIDATE)):
                return result("trial_failed",stage="identity")
            return canonical(result("ok",v["version"],v["dispatch_samples"]))
    except (OSError,ValueError,TypeError,KeyError):return result("bundle_invalid")
