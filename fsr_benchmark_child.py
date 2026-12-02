"""Non-root standalone official FSR probe. No game files or automatic upload."""
import json,os,sys,subprocess,tempfile,hashlib,re,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from hardware_benchmark_child import active_steam_app,enough_memory
from fsr_diagnostics import diagnose,canonical_diagnostic
from fsr_preflight import run as run_preflight,canonical_preflight
COMMIT="6065518d46ddf91fc18b90dfc6baddd883a0bc55"
MODEL="02037681689532012d4ccd9a0f5d1679b1bf4630834335c6243a236cffdc289e"
FILES={"direct-fsr.exe","standalone-fsr-test.py","README.txt","runway-scene-pool.hlsl","runway-cnn.hlsl","runway-linear-texture.hlsl","scene-linear-compose.hlsl","runway-texture-read.hlsl","data/weights.f32","data/frame-0-old-color.f32","data/frame-0-old-depth.f32",*(f"data/frame-{i}-{n}.f32" for i in range(6) for n in ("color","depth","motion"))}
def stage(src,dst):
    if (src/"manifest.json").is_symlink():raise ValueError("manifest link")
    raw=(src/"manifest.json").read_bytes()
    if len(raw)>16384:raise ValueError("manifest size")
    m=json.loads(raw)
    if m["source_commit"]!=COMMIT or m["model_sha256"]!=MODEL or m["runtime_approved"] is not False or set(m["files"])!=FILES:raise ValueError("wrong pinned bundle")
    dst.mkdir(mode=0o700)
    for n,h in m["files"].items():
        p=src/n
        if not p.is_file() or p.is_symlink() or p.resolve()!=p.absolute() or p.stat().st_size>16*1024*1024 or not re.fullmatch(r"[a-f0-9]{64}",h):raise ValueError("invalid payload")
        data=p.read_bytes()
        if hashlib.sha256(data).hexdigest()!=h:raise ValueError("hash mismatch")
        t=dst/n;t.parent.mkdir(exist_ok=True,parents=True);t.write_bytes(data)
    (dst/"manifest.json").write_bytes(raw)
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
def fail(code,diagnostic=None,preflight=None):
    report={"status":"failed","failure_code":code,"runtime_approved":False}
    if diagnostic is not None:report["diagnostic"]=canonical_diagnostic(diagnostic)
    if preflight is not None:report["preflight"]=canonical_preflight(preflight)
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
    with tempfile.TemporaryDirectory(prefix="deckbild-fsr-") as tmp:
        root=Path(tmp);payload=root/"payload"
        try:stage(Path(sys.argv[1]).resolve(strict=True),payload)
        except (OSError,ValueError,KeyError,TypeError):return fail("payload_invalid")
        out=root/"result"
        print("fsr_progress=Proton, DirectX 12 und FSR-Loader separat prüfen",flush=True)
        try:
            rows,sdk=run_preflight(root,Path(sys.argv[1]).resolve(strict=True).parent/"fsr-preflight.exe",steam,exe,env)
        except (OSError,ValueError,TypeError):return fail("payload_invalid")
        if not all(row["passed"] for row in rows):return fail("preflight_failed",preflight=rows)
        if active_steam_app() or not enough_memory():return fail("idle_or_memory",preflight=rows)
        print("fsr_progress=Vorprüfung bestanden; vollständiger FSR-Test",flush=True)
        cmd=["/usr/bin/python3","-I","-u",str(payload/"standalone-fsr-test.py"),"--sdk-dir",str(sdk),"--proton",str(exe),"--steam-root",str(steam),"--out",str(out)]
        try:
            with (root/"run.log").open("wb") as log:
                p=subprocess.run(cmd,cwd=payload,stdout=log,stderr=subprocess.STDOUT,timeout=780,env=env)
        except subprocess.TimeoutExpired:return fail("test_timeout",diagnose(out,{},-1,kind),rows)
        except OSError:return fail("process_failed",diagnose(out,{},-1,kind),rows)
        if active_steam_app() or not enough_memory():return fail("idle_or_memory")
        f=out/"report.json"
        if not f.is_file() or f.stat().st_size>65536:return fail("invalid_result",diagnose(out,{},p.returncode,kind),rows)
        try:
            raw=json.loads(f.read_text());r=clean_report(raw)
            if (p.returncode==0)!=(r["status"]=="passed"):return fail("invalid_result")
        except (OSError,ValueError,KeyError,TypeError):return fail("invalid_result",preflight=rows)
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
            return fail(code,diagnose(out,raw,p.returncode,kind),rows)
        r["preflight"]=rows
        print("fsr_report_json="+json.dumps(r,allow_nan=False,separators=(",",":")),flush=True)
if __name__=="__main__":main()
