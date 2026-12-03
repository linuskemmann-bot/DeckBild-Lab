"""Independent namespace test receipt. No arbitrary text or activation flags."""
from provider_trial_receipt import COMPAT,CANDIDATE,LOADER_HASH,PROVIDER_HASH,STAGES
REASONS={"ok","prerequisites","idle_or_memory","bundle_invalid","game_identity_changed","trial_failed","worker_failed"}
CATEGORIES={"namespace_denied","mount_failed","readonly_path","wine_runtime","proton_exception","wine_loader","unknown","timeout","spawn_error","child_failed"}
EXTRA={"prefix_init","namespace_start","proton_start","worker_input","worker_import","worker_exception","worker_timeout","worker_exit","worker_protocol","worker_cleanup","supervisor_interrupted"}
def result(reason,version=None,samples=0,stage=None,child_exit=None,diagnostic=None):
    v={"schema":"private-namespace-provider-v1",
            "status":"passed" if reason=="ok" else "blocked" if reason in ("prerequisites","idle_or_memory","game_identity_changed") else "failed",
            "reason":reason,"version":version,"dispatch_samples":samples,
            "output_equal":reason=="ok","original_fixture_unchanged":reason=="ok",
            "loader_sha256":LOADER_HASH,"provider_sha256":PROVIDER_HASH,"candidate_sha256":CANDIDATE,
            "stage":stage,"child_exit":child_exit,"actual_game_route":False,
            "game_qualified":False,"installation_authorized":False,"runtime_approved":False}
    if diagnostic is not None:v["diagnostic"]=diagnostic
    return v
def canonical(v):
    if type(v) is not dict or set(v)-{"diagnostic"}!=set(result("ok")):raise ValueError("namespace receipt shape")
    reason,version,n,stage,rc=(v[k] for k in ("reason","version","dispatch_samples","stage","child_exit"))
    if reason not in REASONS or type(n) is not int:raise ValueError("namespace receipt reason")
    if reason=="ok":
        if type(version) is not str or not COMPAT.fullmatch(version) or not 1<=n<=64 or stage is not None or rc is not None:raise ValueError("namespace pass evidence")
    elif version is not None or n!=0 or stage is not None and stage not in STAGES|EXTRA:
        raise ValueError("namespace failure evidence")
    if rc is not None and (type(rc) is not int or not -2147483648<=rc<=4294967295):raise ValueError("namespace exit")
    diagnostic=v.get("diagnostic")
    if "diagnostic" in v:
        if reason!="trial_failed" or type(diagnostic) is not dict or set(diagnostic)!={"mode","outer_exit","category"} or diagnostic["mode"] not in ("direct","forwarded") or diagnostic["category"] not in CATEGORIES:raise ValueError("namespace diagnosis")
        outer=diagnostic["outer_exit"]
        if outer is not None and (type(outer) is not int or not -2147483648<=outer<=4294967295):raise ValueError("namespace exit")
    expected=result(reason,version,n,stage,rc,diagnostic)
    for k in ("output_equal","original_fixture_unchanged","actual_game_route","game_qualified","installation_authorized","runtime_approved"):
        if v[k] is not expected[k]:raise ValueError("namespace approval flags")
    if v!=expected:raise ValueError("namespace receipt identity")
    return expected
def status_text(value):
    if value is None:return ""
    v=canonical(value)
    if v["status"]=="passed":return "Privater Proton-FSR-Test bestanden; kein Spielstart."
    return "Experimenteller Proton-Test (separat): "+{"prerequisites":"Voraussetzungen fehlen","idle_or_memory":"Spiel aktiv oder Speicher knapp","bundle_invalid":"Testpaket ungueltig","game_identity_changed":"Bibliotheken geaendert","trial_failed":"Vergleich fehlgeschlagen","worker_failed":"Testprozess unterbrochen"}[v["reason"]]+"."
