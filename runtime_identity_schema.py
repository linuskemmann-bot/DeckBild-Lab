"""Canonical bounded run-bound identity receipt; never executable-memory attestation."""
import re
def require(ok):
    if not ok:raise ValueError("runtime_identity_invalid")
def hexid(v,n):return type(v) is str and re.fullmatch("[0-9a-f]{"+str(n)+"}",v) is not None
def canonical(d,run):
    require(hexid(run,32) and type(d) is dict and set(d)=={"schema","run_id","witness","module","corroborated","loaded_bytes_verified","runtime_approved"})
    require(d["schema"]=="deckbild-module-identity-v1" and d["run_id"]==run)
    require(d["loaded_bytes_verified"] is False and d["runtime_approved"] is False and type(d["corroborated"]) is bool)
    w=d["witness"];m=d["module"]
    require(type(w) is dict and set(w)=={"schema","status","revision","matched","witnesses","malformed","stale","loaded_bytes_verified","runtime_approved"})
    require(w["schema"]=="deckbild-live-identity-v1" and w["status"] in ("missing","wrong_revision","conflict","invalid","matched_revision"))
    require(w["matched"] is (w["status"]=="matched_revision") and w["loaded_bytes_verified"] is False and w["runtime_approved"] is False)
    require(w["revision"] is None or hexid(w["revision"],40))
    require(all(type(w[k]) is int and 0<=w[k]<=16*1024*1024 for k in ("witnesses","malformed","stale")) and w["witnesses"]<=32)
    require((w["status"]=="invalid")==(w["malformed"]>0))
    if w["status"] in ("matched_revision","wrong_revision"):require(w["witnesses"]>=1 and w["revision"] is not None)
    if w["status"]=="missing":require(w["revision"] is None and w["witnesses"]==0)
    if w["status"]=="conflict":require(w["revision"] is None and w["witnesses"]>=2)
    require(type(m) is dict and set(m)=={"status","file_digest_matched","executable_mapping_matched","loaded_bytes_verified"})
    require(m["status"] in ("unavailable","wrong_digest","mapping_unconfirmed","matched_backing_file") and m["loaded_bytes_verified"] is False)
    require(type(m["file_digest_matched"]) is bool and type(m["executable_mapping_matched"]) is bool)
    require(m["executable_mapping_matched"] is (m["status"]=="matched_backing_file"))
    if m["status"] in ("mapping_unconfirmed","matched_backing_file"):require(m["file_digest_matched"] is True)
    if m["status"]=="wrong_digest":require(m["file_digest_matched"] is False)
    require(d["corroborated"] is (w["matched"] and m["executable_mapping_matched"]))
    return d
def qualified(d,run):
    try:return canonical(d,run)["corroborated"]
    except (ValueError,TypeError,KeyError):return False
