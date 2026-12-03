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
from game_provider_trial import checked_file, deck_trial, TrialError, COMPAT, STAGES

CANDIDATE = "a6eb5cc58703830ad7b14f687545084a098fd1d0412503cce09e531ef9255cf1"
LOADER_HASH = "e2d85aa05a9bd9ed8b38935fdf5199372cca6f74c12015143bb6f945ee1608aa"
PROVIDER_HASH = "d0dcccc74a43c44ba435b7a369b456e0970d8a4464e4bd683119b374f2c9fb46"
VERSION = "3.1.6"
FILES = {"provider-fixture.exe", "BufferStatistics.hlsl", "NativeSessionForwarder.dll"}
REASONS = {"bundle_missing", "bundle_invalid", "idle_or_memory", "game_not_found",
           "game_identity_changed", "trial_failed", "ok"}

def result(reason, samples=0, version=VERSION, diagnostic=None):
    value = {"schema": "fixed-game-provider-trial-v1",
            "status": "passed" if reason == "ok" else
                      "failed" if reason in ("bundle_invalid", "trial_failed") else "blocked",
            "reason": reason, "dispatch_samples": samples,
            "output_equal": reason == "ok", "version": version,
            "loader_sha256": LOADER_HASH, "provider_sha256": PROVIDER_HASH,
            "candidate_sha256": CANDIDATE,
            "game_qualified": False, "runtime_approved": False,
            "scope": "isolated_copied_game_binaries"}
    if diagnostic is not None:value["diagnostic"]=diagnostic
    return value

def canonical(value):
    if type(value) is not dict or set(value)-{"diagnostic"} != set(result("ok")):
        raise ValueError("invalid provider trial receipt")
    reason, samples = value["reason"], value["dispatch_samples"]
    if type(reason) is not str or reason not in REASONS or type(samples) is not int:
        raise ValueError("invalid provider trial reason or count")
    if not (1 <= samples <= 64 if reason == "ok" else samples == 0):
        raise ValueError("invalid provider trial count")
    if (value["game_qualified"] is not False or value["runtime_approved"] is not False or
            type(value["output_equal"]) is not bool):
        raise ValueError("invalid qualification")
    version=value["version"]
    if type(version) is not str or not (COMPAT.fullmatch(version) or version=="auto" and reason!="ok"):
        raise ValueError("invalid provider version")
    diagnostic=value.get("diagnostic")
    if "diagnostic" in value:
        if reason!="trial_failed" or type(diagnostic) is not dict or set(diagnostic)!={"mode","stage","outer_exit","child_exit"}:
            raise ValueError("invalid provider diagnosis")
        if diagnostic["mode"] not in ("direct","forwarded","compare","setup") or diagnostic["stage"] not in STAGES:
            raise ValueError("invalid provider diagnosis")
        for k in ("outer_exit","child_exit"):
            v=diagnostic[k]
            if v is not None and (type(v) is not int or not -2147483648<=v<=4294967295):
                raise ValueError("invalid provider exit")
    expected = result(reason, samples, version, diagnostic)
    if value != expected:
        raise ValueError("invalid provider trial scope")
    return expected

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


def status_text(value):
    """Persistent privacy-safe text for the existing measurement progress field."""
    if value is None:return ""
    try:v=canonical(value)
    except (ValueError,TypeError,KeyError):return "Witcher-Provider: ungueltiger Befund."
    if v["status"]=="passed":
        return "Witcher-Provider FSR "+v["version"]+": isolierter Vergleich bestanden; noch kein Spieltest."
    labels={"bundle_missing":"Testpaket fehlt","bundle_invalid":"Testpaket ungueltig",
            "idle_or_memory":"Spiel aktiv oder Speicher knapp","game_not_found":"DX12-Installation nicht gefunden",
            "game_identity_changed":"Bibliotheken geaendert","trial_failed":"isolierter Vergleich fehlgeschlagen"}
    stages={"launch":"Proton-Start","adapter":"GPU","shader":"Shader","loader":"Bibliothek",
            "query":"Versionsabfrage","dispatch":"FSR-Aufruf","compare":"Bildvergleich","output":"Ausgabe",
            "complete":"Prozessabschluss","identity":"Dateipruefung","output_missing":"Ausgabe fehlt",
            "output_mismatch":"Bildabweichung","receipt_missing":"Quittung fehlt","worker_exception":"interner Testfehler","supervisor_interrupted":"Testprozess unterbrochen","receipt_invalid":"Quittung ungueltig","unknown":"unbekannt"}
    text="Witcher-Provider: "+labels[v["reason"]]
    if "diagnostic" in v:
        modes={"direct":"Original","forwarded":"Beobachter","compare":"Vergleich","setup":"Vorbereitung"}
        dg=v["diagnostic"];text+=" ("+modes[dg["mode"]]+": "+stages[dg["stage"]]+")"
    return text+". GPU-Messdaten bleiben erhalten."
