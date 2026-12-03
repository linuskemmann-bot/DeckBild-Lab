"""Non-root standalone official FSR probe. No game files or automatic upload."""
import json,os,sys,subprocess,tempfile,hashlib,re,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from hardware_benchmark_child import active_steam_app,enough_memory
from fsr_diagnostics import diagnose,canonical_diagnostic
from fsr_preflight import canonical_preflight
from fsr_launch_matrix import matrix,canonical_matrix
from fsr_full_test import run_full
from fsr_render_diag import canonical_attempts,REVISION
from fsr_timing_device import run_timing
COMMIT="6065518d46ddf91fc18b90dfc6baddd883a0bc55"
MODEL="02037681689532012d4ccd9a0f5d1679b1bf4630834335c6243a236cffdc289e"
FILES={"direct-fsr.exe","standalone-fsr-test.py","README.txt","runway-scene-pool.hlsl","runway-cnn.hlsl","runway-linear-texture.hlsl","scene-linear-compose.hlsl","runway-texture-read.hlsl","data/weights.f32","data/frame-0-old-color.f32","data/frame-0-old-depth.f32",*(f"data/frame-{i}-{n}.f32" for i in range(6) for n in ("color","depth","motion"))}
def stage(src,dst):
    if (src/"manifest.json").is_symlink():raise ValueError("manifest link")
    raw=(src/"manifest.json").read_bytes()
    if len(raw)>16384:raise ValueError("manifest size")
    m=json.loads(raw)
    if m["source_commit"]!=COMMIT or m["model_sha256"]!=MODEL or m["runtime_approved"] is not False or set(m["files"])!=FILES:raise ValueError("wrong pinned bundle")
    if "fixture_revision" in m and (m["fixture_revision"]!=REVISION or not re.fullmatch(r"[a-f0-9]{64}",m.get("fixture_base_exe_sha256",""))):raise ValueError("fixture revision")
    dst.mkdir(mode=0o700)
    for n,h in m["files"].items():
        p=src/n
        if not p.is_file() or p.is_symlink() or p.resolve()!=p.absolute() or p.stat().st_size>16*1024*1024 or not re.fullmatch(r"[a-f0-9]{64}",h):raise ValueError("invalid payload")
        data=p.read_bytes()
        if hashlib.sha256(data).hexdigest()!=h:raise ValueError("hash mismatch")
        t=dst/n;t.parent.mkdir(exist_ok=True,parents=True);t.write_bytes(data)
    (dst/"manifest.json").write_bytes(raw)
    return m
def proton(home):
    roots=(home/".local/share/Steam",home/".steam/steam")
    for steam in roots:
        exact=steam/"compatibilitytools.d/GE-Proton10-32/proton"
        if exact.is_file():return steam.resolve(),exact.resolve()
    for steam in roots:
        for folder in (steam/"steamapps/common/Proton - Experimental",steam/"steamapps/common/Proton 10.0"):
            if (folder/"proton").is_file():return steam.resolve(),(folder/"proton").resolve()
    raise ValueError("Kein kompatibles Proton gefunden")
def clean_report(r):
    if r.get("source_commit")!=COMMIT or r.get("model_sha256")!=MODEL or r.get("runtime_approved") is not False or r.get("actual_game_route") is not False or r.get("physical_amd_requested") is not True:raise ValueError("invalid report")
    if r.get("status")!="passed":return {"status":"failed","source_commit":COMMIT,"model_sha256":MODEL,"runtime_approved":False,"error":"FSR-Test fehlgeschlagen; Proton- oder GPU-Kompatibilität nicht bestätigt"}
    a=r.get("adapter")
    if r.get("physical_device_reported") is not True or not isinstance(a,list) or len(a)!=3 or a[0]!=4098 or a[2]!=1 or type(a[1]) is not int or not 0<a[1]<=65535:raise ValueError("not physical AMD")
    if set(r.get("modes",{}))!={"same-off","same-on","on","bypass"} or any(v.get("frames")!=6 or v.get("adapter")!=a for v in r["modes"].values()):raise ValueError("incomplete modes")
    rows=r.get("parity",[]);changes=r.get("changed_pixels",[])
    if len(rows)!=6 or len(changes)!=6 or any(type(n) is not int or not 0<n<=24576 for n in changes):raise ValueError("incomplete parity")
    for i,v in enumerate(rows):
        if v.get("frame")!=i or any(type(v.get(k)) not in (int,float) or not 0<=v[k]<=2e-5 for k in ("off_vs_bypass_max","same_vs_two_list_max")):raise ValueError("parity")
    return {"status":"passed","source_commit":COMMIT,"model_sha256":MODEL,"adapter":a,"parity":rows,"changed_pixels":changes,"frames":24,"runtime_approved":False,"physical_amd_requested":True,"physical_device_reported":True,"actual_game_route":False}
def fail(code,diagnostic=None,preflight=None,attempts=None,render_attempts=None):
    report={"status":"failed","failure_code":code,"runtime_approved":False}
    if diagnostic is not None:report["diagnostic"]=canonical_diagnostic(diagnostic)
    if preflight is not None:report["preflight"]=canonical_preflight(preflight)
    if attempts:report["launch_matrix"]=canonical_matrix(attempts)
    if render_attempts:report.update(fixture_revision=REVISION,render_attempts=canonical_attempts(render_attempts))
    print("fsr_report_json="+json.dumps(report,separators=(",",":")),flush=True)

def classify(r):
    # Only fixed diagnostic codes leave the child. Never include raw logs/paths.
    message=r.get("error","")
    if not isinstance(message,str):return "invalid_result"
    if "SDK hash mismatch" in message or "SDK size limit" in message or "urlopen" in message or "HTTP Error" in message:return "sdk_download_or_hash"
    if "on/off route mismatch" in message or "no model correction" in message:return "parity_failed"
    if "adapter" in message or "hardware gate" in message:return "adapter_unavailable"
    if "provider" in message:return "provider_unavailable"
    if "timed out" in message:return "test_timeout"
    if "failed mode" in message:return "process_failed"
    return "unknown_backend"

def main():
    if os.geteuid()==0 or len(sys.argv)!=2:raise ValueError("non-root only")
    if active_steam_app() or not enough_memory():return fail("idle_or_memory")
    home=Path(os.environ["HOME"]).resolve(strict=True)
    try:steam,exe=proton(home)
    except ValueError:return fail("proton_missing")
    kind={"GE-Proton10-32":"ge_10_32","Proton - Experimental":"experimental","Proton 10.0":"proton_10"}.get(exe.parent.name)
    # Proton's directory may resolve through an installed symlink.
    if kind is None:kind="unknown"
    # Restore only the current non-root user's session variables; never inherit
    # credentials or a game's compatibility prefix from Decky.
    import pwd
    user=pwd.getpwuid(os.geteuid())
    env=os.environ.copy();env["USER"]=user.pw_name;env["LOGNAME"]=user.pw_name
    runtime=Path("/run/user")/str(user.pw_uid)
    if runtime.is_dir() and runtime.stat().st_uid==user.pw_uid:
        env["XDG_RUNTIME_DIR"]=str(runtime)
    # Use the user's home so the local Steam Runtime can see both Windows
    # receipts and the pinned payload. No game prefix or system configuration.
    with tempfile.TemporaryDirectory(prefix=".deckbild-fsr-",dir=home) as tmp:
        root=Path(tmp);payload=root/"payload"
        try:
            manifest=stage(Path(sys.argv[1]).resolve(strict=True),payload)
            if manifest.get("fixture_revision")!=REVISION:raise ValueError("fixture revision required")
        except (OSError,ValueError,KeyError,TypeError):return fail("payload_invalid")
        out=root/"result"
        def idle():return not active_steam_app() and enough_memory()
        print("fsr_progress=Proton-Grafikumgebung, Vulkan und FSR separat prüfen",flush=True)
        try:
            attempts,route,sdk=matrix(root,Path(sys.argv[1]).resolve(strict=True).parent/"fsr-preflight.exe",home,env,idle)
        except (OSError,ValueError,TypeError):return fail("payload_invalid")
        if not attempts:return fail("idle_or_memory" if not idle() else "proton_missing")
        rows=attempts[-1]["stages"];kind=attempts[-1]["proton"]
        if route is None:return fail("preflight_failed",preflight=rows,attempts=attempts)
        if not idle():return fail("idle_or_memory",preflight=rows,attempts=attempts)
        print("fsr_progress=Vorprüfung bestanden; vollständiger FSR-Test",flush=True)
        try:raw=run_full(out,payload,sdk,route,idle)
        except (OSError,ValueError,TypeError):return fail("invalid_result",preflight=rows,attempts=attempts)
        raw.update(source_commit=COMMIT,model_sha256=MODEL,runtime_approved=False,actual_game_route=False,physical_amd_requested=True)
        if not idle():return fail("idle_or_memory",preflight=rows,attempts=attempts,render_attempts=raw.get("render_attempts"))
        try:r=clean_report(raw)
        except (OSError,ValueError,KeyError,TypeError):return fail("invalid_result",preflight=rows,attempts=attempts)
        if r["status"]=="failed":
            code=classify(raw)
            # Inspect only known fixed test markers, without uploading stdout.
            if code=="process_failed":
                for mode in ("same-off","same-on","on","bypass"):
                    log=out/(mode+".log")
                    if not log.is_file():continue
                    with log.open("rb") as f:sample=f.read(131072)
                    if b"no AMD hardware adapter" in sample:code="adapter_unavailable"
                    elif b"FSR 3.1.6 not available" in sample:code="provider_unavailable"
                    elif b"actual SDK dispatch rejected" in sample or b"bypass FSR dispatch failed" in sample:code="dispatch_failed"
            diagnostic=diagnose(out,raw,raw.get("launch_exit") if type(raw.get("launch_exit")) is int else -1,kind)
            if type(raw.get("child_exit")) is int:diagnostic["child_exit"]=raw["child_exit"]
            return fail(code,diagnostic,rows,attempts,raw.get("render_attempts"))
        r["preflight"]=rows;r["launch_matrix"]=attempts;r["fixture_revision"]=REVISION;r["render_attempts"]=canonical_attempts(raw["render_attempts"])
        print("fsr_checkpoint_compat_json="+json.dumps(r,allow_nan=False,separators=(",",":")),flush=True)
        # Compatibility stays passed even if the separate timing experiment fails.
        try:r["timing"]=run_timing(root/"timing",payload,sdk,route,idle,r["adapter"],Path(sys.argv[1]).resolve(strict=True))
        except (OSError,ValueError,TypeError,KeyError):r["timing"]={"revision":"gpu-timing-v1","status":"failed","cases":[],"failure_code":"invalid_result"}
        print("fsr_checkpoint_timing_json="+json.dumps(r,allow_nan=False,separators=(",",":")),flush=True)
        print("fsr_progress=Isolierte Witcher-Provider-Prüfung",flush=True)
        from provider_trial_receipt import result
        try:
            from provider_trial_runner import execute
            r["provider_trial"]=execute(Path(sys.argv[1]).resolve(strict=True)/"provider-qualification",home,route,idle)
        except Exception:
            r["provider_trial"]=result("trial_failed",version="auto",diagnostic={
                "mode":"setup","stage":"worker_exception","outer_exit":None,"child_exit":None})
        if r["provider_trial"]["status"]=="passed":
            print("fsr_checkpoint_provider_json="+json.dumps(r,allow_nan=False,separators=(",",":")),flush=True)
            print("fsr_progress=Privater Proton-FSR-Test",flush=True)
            from namespace_trial_receipt import result as ns_result
            try:r["namespace_trial"]=execute(Path(sys.argv[1]).resolve(strict=True)/"provider-qualification",home,route,idle,private=True)
            except Exception:r["namespace_trial"]=ns_result("worker_failed",stage="worker_exception")
        print("fsr_report_json="+json.dumps(r,allow_nan=False,separators=(",",":")),flush=True)
if __name__=="__main__":main()
