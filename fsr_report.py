"""Allowlist-only FSR diagnostic receipts. No logs, credentials or user paths."""
import re,math,uuid
from datetime import datetime,timezone
COMMIT="6065518d46ddf91fc18b90dfc6baddd883a0bc55"
MODEL="02037681689532012d4ccd9a0f5d1679b1bf4630834335c6243a236cffdc289e"
CODES={"idle_or_memory","proton_missing","payload_invalid","sdk_download_or_hash","adapter_unavailable","provider_unavailable","dispatch_failed","parity_failed","test_timeout","invalid_result","process_failed","supervisor_failed","unknown_backend","preflight_failed"}
MODES={"same-off","same-on","on","bypass"}
SUPERVISOR_PHASES={"no_report","child_exit","invalid_receipt","stream_error","interrupted"}
CHECKPOINTS={"none","compat","timing","provider"}
def canonical(r):
    if r.get("schema")!="fsr-1" or r.get("source_commit")!=COMMIT or r.get("model_sha256")!=MODEL or r.get("runtime_approved") is not False or r.get("actual_game_route") is not False or r.get("physical_amd_requested") is not True:raise ValueError("invalid FSR receipt")
    key=r["test_id"];ts=r["started_utc"]
    if not isinstance(key,str) or not re.fullmatch(r"[a-f0-9]{32}",key) or not isinstance(ts,str) or len(ts)>40 or datetime.fromisoformat(ts).utcoffset() is None:raise ValueError("receipt identity")
    status=r["status"]
    out=dict(schema="fsr-1",source_commit=COMMIT,model_sha256=MODEL,test_id=key,started_utc=ts,status=status,runtime_approved=False,actual_game_route=False,physical_amd_requested=True)
    if "supervisor_diagnostic" in r:
        d=r["supervisor_diagnostic"]
        if type(d) is not dict or set(d)!={"phase","checkpoint","child_exit"} or d["phase"] not in SUPERVISOR_PHASES or d["checkpoint"] not in CHECKPOINTS:
            raise ValueError("invalid supervisor diagnosis")
        rc=d["child_exit"]
        if rc is not None and (type(rc) is not int or not -2147483648<=rc<=4294967295):raise ValueError("invalid child exit")
        out["supervisor_diagnostic"]=dict(d)
    if "render_attempts" in r:
        from fsr_render_diag import canonical_attempts,REVISION
        if r.get("fixture_revision")!=REVISION:raise ValueError("fixture revision")
        out["fixture_revision"]=REVISION;out["render_attempts"]=canonical_attempts(r["render_attempts"])
        if status=="passed" and (len(out["render_attempts"])!=4 or any(x["reason"]!="passed" for x in out["render_attempts"])):raise ValueError("incomplete render evidence")
    if "launch_matrix" in r:
        from fsr_launch_matrix import canonical_matrix
        out["launch_matrix"]=canonical_matrix(r["launch_matrix"])
    if "preflight" in r:
        from fsr_preflight import canonical_preflight
        out["preflight"]=canonical_preflight(r["preflight"])
    if status=="failed":
        code=r["failure_code"]
        if code not in CODES:raise ValueError("unknown failure")
        out.update(failure_code=code,physical_device_reported=False)
        if "diagnostic" in r:
            from fsr_diagnostics import canonical_diagnostic
            out["diagnostic"]=canonical_diagnostic(r["diagnostic"])
        return out
    if status!="passed" or r.get("physical_device_reported") is not True or r.get("frames")!=24:raise ValueError("incomplete test")
    a=r["adapter"]
    if not isinstance(a,list) or len(a)!=3 or any(type(x) is not int for x in a) or a[0]!=4098 or a[2]!=1 or not 0<a[1]<=65535:raise ValueError("adapter")
    rows=r["parity"];changes=r["changed_pixels"]
    if not isinstance(rows,list) or len(rows)!=6 or not isinstance(changes,list) or len(changes)!=6 or any(type(n) is not int or not 0<n<=24576 for n in changes):raise ValueError("incomplete test")
    clean=[]
    for i,v in enumerate(rows):
        if type(v.get("frame")) is not int or v["frame"]!=i:raise ValueError("frame")
        row={"frame":i}
        for k in ("off_vs_bypass_max","same_vs_two_list_max"):
            x=v[k]
            if type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=2e-5:raise ValueError("parity")
            row[k]=x
        clean.append(row)
    if "timing" in r:
        from fsr_timing_report import canonical_timing
        out["timing"]=canonical_timing(r["timing"])
    if "provider_trial" in r:
        from provider_trial_receipt import canonical as canonical_provider_trial
        out["provider_trial"]=canonical_provider_trial(r["provider_trial"])
    if "namespace_trial" in r:
        from namespace_trial_receipt import canonical as ns_canonical
        if out.get("provider_trial",{}).get("status")!="passed":raise ValueError("namespace without ordinary provider proof")
        out["namespace_trial"]=ns_canonical(r["namespace_trial"])
    return dict(out,physical_device_reported=True,adapter=list(a),frames=24,parity=clean,changed_pixels=list(changes))
def identity():
    return dict(test_id=uuid.uuid4().hex,started_utc=datetime.now(timezone.utc).isoformat())
def receipt(result,ident):
    return canonical(dict(result,**ident,schema="fsr-1",source_commit=COMMIT,model_sha256=MODEL,runtime_approved=False,actual_game_route=False,physical_amd_requested=True))
def failure(code,ident):
    return receipt({"status":"failed","failure_code":code},ident)
