"""Read-only assessment of the isolated device-test receipt.

Never returns authorization, installs files, or treats synthetic results as
live game evidence. Input must have passed fixed_report canonical validation.
"""
from provider_trial_receipt import canonical, CANDIDATE, LOADER_HASH, PROVIDER_HASH
from namespace_trial_receipt import canonical as canonical_namespace

def assess(report):
    stages=report["stages"]
    env=stages["environment"].get("data") or {}
    fsr=stages["fsr"].get("data") or {}
    pre=env.get("observer_preflight") or {}
    trial=fsr.get("provider_trial")
    out={"status":"not_measured","reason":"receipt_missing","version":None,
         "dispatch_samples":0,"diagnostic":None,"isolated_device_parity":False,
         "namespace_device_parity":False,"namespace_status":"not_measured","namespace_reason":"receipt_missing",
         "namespace_stage":None,"game_qualified":False,"runtime_approved":False,
         "next_gate":"isolated_exact_game_provider"}
    if trial is None:return out
    t=canonical(trial)
    out.update(status=t["status"],reason=t["reason"],version=t["version"],
               dispatch_samples=t["dispatch_samples"],diagnostic=t.get("diagnostic"))
    if t["status"]!="passed":return out
    # Match the independent environment inventory and physical FSR route.
    # A provider report alone is not enough even for the isolated milestone.
    if not (stages["environment"]["status"]=="passed" and (stages["fsr"]["status"]=="passed" or (stages["fsr"]["status"]=="partial" and stages["fsr"].get("reason")=="namespace_trial_incomplete"))
            and pre.get("abi_match") is True
            and pre.get("loader",{}).get("sha256")==LOADER_HASH
            and pre.get("upscaler",{}).get("sha256")==PROVIDER_HASH
            and t["candidate_sha256"]==CANDIDATE
            and fsr.get("adapter")==[4098,5173,1]
            and fsr.get("physical_device_reported") is True
            and fsr.get("actual_game_route") is False
            and fsr.get("timing",{}).get("status")=="passed"):
        out.update(status="unconfirmed",reason="independent_evidence_mismatch")
        return out
    out.update(isolated_device_parity=True,next_gate="private_namespace_device_qualification")
    ns=fsr.get("namespace_trial")
    if ns is None:return out
    ns=canonical_namespace(ns)
    out.update(namespace_status=ns["status"],namespace_reason=ns["reason"],namespace_stage=ns["stage"])
    if ns["status"]!="passed":return out
    # Both independent device trials must identify the same provider version.
    # The successful route must be the direct Proton route that the namespace
    # harness actually supports, not an earlier unsuccessful matrix entry.
    matrix=fsr.get("launch_matrix") or []
    route=matrix[-1] if matrix else {}
    if not (stages["fsr"]["status"]=="passed" and ns["version"]==t["version"]
            and route.get("strategy")=="direct" and route.get("init_exit")==0
            and [s.get("stage") for s in route.get("stages",[])]==["hello","d3d12","sdk_download","fsr"]
            and all(s.get("passed") is True for s in route["stages"])):
        out.update(namespace_status="unconfirmed",namespace_reason="independent_evidence_mismatch")
        return out
    out.update(namespace_device_parity=True,next_gate="explicit_private_game_observer_qualification")
    return out
