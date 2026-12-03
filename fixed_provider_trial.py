"""Fixed FSR stage: exact Witcher provider trial, never a live hook.

The bundle is assembled by CI and must be included in the verified Lab package.
Only an allowlisted result leaves the child process. No game paths or bytes.
"""
import json
import os
import tempfile
from pathlib import Path

from adapter_discovery import inspect_witcher
from observer_preflight import scan, LOADER, PROVIDER
from game_provider_trial import checked_file, deck_trial, TrialError
from provider_trial_receipt import (result,canonical,status_text,CANDIDATE,LOADER_HASH,PROVIDER_HASH,VERSION,FILES,COMPAT,STAGES)

def run_fixed(bundle, home, route, idle):
    bundle, home = Path(bundle), Path(home)
    if not idle():
        return result("idle_or_memory")
    if not bundle.exists():
        return result("bundle_missing")
    try:
        if bundle.is_symlink() or bundle.resolve() != bundle.absolute():
            raise ValueError("unsafe bundle")
        manifest = bundle / "manifest.json"
        if manifest.is_symlink() or not manifest.is_file() or manifest.stat().st_size > 4096:
            raise ValueError("unsafe manifest")
        hashes = json.loads(manifest.read_bytes())
        if set(hashes) != FILES or hashes["NativeSessionForwarder.dll"] != CANDIDATE:
            raise ValueError("invalid bundle identity")
        with tempfile.TemporaryDirectory(prefix=".deckbild-provider-bundle-", dir=home) as tmp:
            stage = Path(tmp)
            for name in sorted(FILES):
                (stage / name).write_bytes(checked_file(bundle / name, hashes[name]))
            if not idle():
                return result("idle_or_memory")
            info = inspect_witcher(home, include_paths=True)
            targets = [t for t in info.get("targets", []) if t["mode"] == "DX12"]
            if info.get("state") != "found" or len(targets) != 1:
                return result("game_not_found")
            folder = Path(targets[0]["folder"])
            pre = scan(home, os.geteuid())
            if (folder.resolve() != folder or not pre["abi_match"] or
                    pre["loader"]["sha256"] != LOADER_HASH or
                    pre["upscaler"]["sha256"] != PROVIDER_HASH):
                return result("game_identity_changed")
            if not idle():
                return result("idle_or_memory")
            try:
                receipt = deck_trial(folder, stage / "NativeSessionForwarder.dll",
                                     stage / "provider-fixture.exe", stage / "BufferStatistics.hlsl",
                                     {LOADER: LOADER_HASH, PROVIDER: PROVIDER_HASH, "candidate": CANDIDATE},
                                     "auto", route, home, idle=idle)
                if not idle():
                    return result("idle_or_memory")
                if (receipt["output_equal"] is not True or receipt["game_qualified"] is not False or
                        not COMPAT.fullmatch(receipt["version"]) or receipt["loader_sha256"] != LOADER_HASH or
                        receipt["provider_sha256"] != PROVIDER_HASH or receipt["candidate_sha256"] != CANDIDATE or
                        receipt["scope"] != "copied_game_binaries_isolated_physical_d3d12"):
                    raise ValueError("invalid isolated receipt")
                return canonical(result("ok", receipt["dispatch_samples"],receipt["version"]))
            except TrialError as e:
                if not idle():return result("idle_or_memory",version="auto")
                return canonical(result("trial_failed",version="auto",diagnostic=e.diagnostic))
            except (OSError, ValueError, TypeError, KeyError):
                return result("idle_or_memory",version="auto") if not idle() else canonical(
                    result("trial_failed",version="auto",diagnostic={"mode":"setup","stage":"identity","outer_exit":None,"child_exit":None}))
    except (OSError, ValueError, TypeError, KeyError):
        return result("bundle_invalid")


