"""Read-only device-evidence binding for the future native observer trial.

A successful isolated parity test is necessary, never sufficient for installing
the observer. This module has no mutator or host registration. It does not mint
an install manifest or turn sdk_exact into a live-qualification flag.
"""
import hashlib
from fixed_report import encode
from provider_gate_analysis import assess
from provider_trial_receipt import CANDIDATE,LOADER_HASH,PROVIDER_HASH
from native_loader_transaction import valid_hash

def bind(report,plan):
    # Revalidate the canonical private report, including privacy constraints.
    raw=encode(report)
    verdict=assess(report)
    out={"schema":"isolated-device-evidence-v1","status":"blocked",
         "reason":"isolated_evidence_missing","version":None,
         "report_sha256":None,"exe_sha256":None,
         "isolated_device_parity":False,"game_qualified":False,
         "runtime_approved":False,"installation_authorized":False,
         "next_gate":"isolated_exact_game_provider"}
    if not verdict["isolated_device_parity"]:return out
    t=report["stages"]["fsr"]["data"]["provider_trial"]
    if (getattr(plan,"loader_sha",None)!=LOADER_HASH or
        getattr(plan,"provider_sha",None)!=PROVIDER_HASH or
        getattr(plan,"candidate_sha",None)!=CANDIDATE or
        not valid_hash(getattr(plan,"exe_sha",None))):
        out["reason"]="current_files_differ";return out
    if (t["loader_sha256"],t["provider_sha256"],t["candidate_sha256"])!=(plan.loader_sha,plan.provider_sha,plan.candidate_sha):
        out["reason"]="current_files_differ";return out
    out.update(status="matched",reason="isolated_device_evidence_matched",
               version=t["version"],report_sha256=hashlib.sha256(raw).hexdigest(),
               exe_sha256=plan.exe_sha,isolated_device_parity=True,
               next_gate="exclusive_launch_install_lease_and_explicit_consent")
    return out
