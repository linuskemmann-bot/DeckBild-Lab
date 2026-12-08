"""Fixed non-root benchmark entry point; no external paths from frontend."""
import hashlib,json,math,os,re,shutil,statistics,subprocess,sys,tempfile
from datetime import datetime,timezone
from pathlib import Path

def active_steam_app():
    # Best-effort independent check for a Steam game carrying an app ID.
    # This is not exhaustive detection of every possible external workload.
    uid=os.geteuid()
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():continue
        try:
            if entry.stat().st_uid!=uid:continue
            with (entry/"environ").open("rb") as f:raw=f.read(131072)
            for value in raw.split(b"\0"):
                if value.startswith((b"SteamAppId=",b"SteamGameId=")):
                    app=value.split(b"=",1)[1]
                    if app.isdigit() and int(app)>0 and int(app)!=769:return True
        except OSError:continue
    return False

EXPECTED_COMMIT="1b708f0cffef7e6580a94d28232eff1c48fffae2"
FILES={"chain-bench","hardware-compare.py","HARDWARE-COMPARE.md","COMMIT.txt","model-v054.bin","model-v054-mixed.bin",
       *(n+".spv" for n in ("local-infer","local-infer-tiled","local-infer-mixed","local-infer-dot4","downsample","temporal-image","hybrid-composite","hybrid-composite-tiled"))}

def stage_bundle(source,dest):
    manifest=source/"SHA256SUMS"
    if not manifest.is_file() or manifest.is_symlink():raise ValueError("invalid manifest")
    raw=manifest.read_bytes()
    if len(raw)>8192:raise ValueError("oversized manifest")
    entries={}
    for line in raw.decode("ascii").splitlines():
        digest,name=line.split("  ",1)
        if name not in FILES or name in entries or not re.fullmatch(r"[a-f0-9]{64}",digest):raise ValueError("unexpected manifest entry")
        entries[name]=digest
    if set(entries)!=FILES:raise ValueError("incomplete manifest")
    dest.mkdir(mode=0o700)
    for name,digest in entries.items():
        p=source/name
        if not p.is_file() or p.is_symlink() or p.stat().st_size>16*1024*1024:raise ValueError("invalid bundle file")
        data=p.read_bytes()
        if hashlib.sha256(data).hexdigest()!=digest:raise ValueError("hash mismatch")
        (dest/name).write_bytes(data)
    if (dest/"COMMIT.txt").read_text().strip()!=EXPECTED_COMMIT:raise ValueError("unexpected source commit")
    (dest/"SHA256SUMS").write_bytes(raw)
    (dest/"chain-bench").chmod(0o700)

# Versioned, fixed shortlist. No paths or commands supplied by the UI.
ARCH_COMMIT="711105a313d8aa64fdcb9d4de0ba45b2cf1b57e2"
ARCH_MODELS={"previous388":(12,1,2,388),"w12_f2":(12,1,2,388),"w32_f2":(32,2,2,2084),"w32_f4":(32,2,4,2084)}
ARCH_HASHES={"previous388":"639ca9b26261cfb9b8f6e24f9f4154f39490c93ef364b81ace1df2ac5088e5ca","w12_f2":"5719d697ae015d1ad82398e703594028165d2954b43a9361b2d91722190ba846","w32_f2":"d6d2bc8b5ca8a28f0eafbee9501eb86655b8bef7c4de6f39240377ba0466d0d9","w32_f4":"e920df2f5a2f5dd3e6dbff210561414b53988548057635c63637f9a39f3a411c"}
ARCH_ORDER=tuple(ARCH_MODELS)+tuple(reversed(ARCH_MODELS))
ARCH_STAGES=("downsample","inference","composite","total")
ARCH_FILES={"factorial-bench","arch-infer-12-1.spv","arch-infer-32-2.spv","downsample-fixed.spv","arch-composite.spv","run-factorial-hardware.sh","FACTORIAL-HARDWARE.md","COMMIT.txt",*(n+s for n in ARCH_MODELS for s in (".json",".f32"))}

def stage_architecture(source,dest):
    manifest=source/"SHA256SUMS"
    if not manifest.is_file() or manifest.is_symlink():raise ValueError("invalid manifest")
    raw=manifest.read_bytes()
    if len(raw)>8192:raise ValueError("oversized manifest")
    entries={}
    for line in raw.decode("ascii").splitlines():
        digest,name=line.split("  ",1)
        if name not in ARCH_FILES or name in entries or not re.fullmatch(r"[a-f0-9]{64}",digest):raise ValueError("unexpected manifest entry")
        entries[name]=digest
    if set(entries)!=ARCH_FILES:raise ValueError("incomplete architecture bundle")
    dest.mkdir(mode=0o700)
    for name,digest in entries.items():
        p=source/name
        if not p.is_file() or p.is_symlink() or p.stat().st_size>16*1024*1024:raise ValueError("invalid bundle file")
        data=p.read_bytes()
        if hashlib.sha256(data).hexdigest()!=digest:raise ValueError("hash mismatch")
        (dest/name).write_bytes(data)
    if (dest/"COMMIT.txt").read_text().strip()!=ARCH_COMMIT:raise ValueError("unexpected architecture source")
    for n,(w,d,f,p) in ARCH_MODELS.items():
        model=json.loads((dest/(n+".json")).read_text())
        data=(dest/(n+".f32")).read_bytes()
        if (model.get("width"),model.get("depth"),model.get("factor"),model.get("parameters"))!=(w,d,f,p) or model.get("runtime_approved") is not False or len(data)!=p*4 or hashlib.sha256(data).hexdigest()!=model.get("sha256") or model.get("sha256")!=ARCH_HASHES[n]:raise ValueError("invalid model metadata")
    (dest/"SHA256SUMS").write_bytes(raw)
    (dest/"factorial-bench").chmod(0o700)

def canonical_architecture(report):
    if report.get("schema")!=2 or report.get("commit")!=ARCH_COMMIT or report.get("complete") is not True or report.get("software_test") is not False:raise ValueError("unapproved architecture report")
    started=report["started_utc"]
    if not isinstance(started,str) or len(started)>40 or datetime.fromisoformat(started).utcoffset() is None:raise ValueError("timestamp")
    kernel=report["kernel"]
    if not isinstance(kernel,str) or not re.fullmatch(r"[A-Za-z0-9._+\-]{1,128}",kernel):raise ValueError("kernel")
    runs=report["runs"]
    if not isinstance(runs,list) or [r.get("model") for r in runs]!=list(ARCH_ORDER):raise ValueError("incomplete repeats")
    clean=[];identity=None;hashes={}
    for r in runs:
        n=r["model"];w,d,f,p=ARCH_MODELS[n];v=r["metrics"];sha=r["model_sha256"]
        if not isinstance(sha,str) or not re.fullmatch(r"[a-f0-9]{64}",sha) or sha!=ARCH_HASHES[n] or (n in hashes and hashes[n]!=sha):raise ValueError("model hash")
        hashes[n]=sha
        if v.get("vendor_id")!=4098 or v.get("device_type") not in (1,2) or v.get("hardware_mode") is not True or v.get("enabled") is not True or v.get("full")!=[1280,800] or v.get("samples")!=20 or (v.get("width"),v.get("depth"),v.get("factor"),v.get("parameters"))!=(w,d,f,p):raise ValueError("workload")
        dev=v["device_id"]
        if type(dev) is not int or not 0<dev<=65535:raise ValueError("device")
        if identity is None:identity=(dev,v["device_type"])
        if identity!=(dev,v["device_type"]):raise ValueError("device changed")
        mem=v["owned_buffer_image_allocation_bytes"]
        if type(mem) is not int or not 0<mem<=128*1024*1024:raise ValueError("memory")
        m={k:v[k] for k in ("vendor_id","device_type","device_id","hardware_mode","enabled","full","samples","width","depth","factor","parameters","owned_buffer_image_allocation_bytes")}
        for s in ARCH_STAGES:
            a,b=v[s]["median_ms"],v[s]["p95_ms"]
            if any(type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=90000 for x in (a,b)) or a>b:raise ValueError("timing")
            m[s]={"median_ms":a,"p95_ms":b}
        if m["total"]["median_ms"]<=0:raise ValueError("zero total")
        clean.append({"model":n,"model_sha256":sha,"metrics":m})
    summary={}
    for n in ARCH_MODELS:
        vs=[r["metrics"] for r in clean if r["model"]==n]
        summary[n]={s:{"median_of_run_medians_ms":statistics.median(v[s]["median_ms"] for v in vs),"worst_run_p95_ms":max(v[s]["p95_ms"] for v in vs)} for s in ARCH_STAGES}
    return {"schema":2,"commit":ARCH_COMMIT,"started_utc":started,"kernel":kernel,"software_test":False,"complete":True,"standalone_only":True,"runs":clean,"summary":summary}

def enough_memory():
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):return int(line.split()[1])>=2162688
    except (OSError,ValueError,IndexError):pass
    return False

def run_architecture(staged):
    started=datetime.now(timezone.utc).isoformat();runs=[]
    env={"HOME":os.environ["HOME"],"PATH":"/usr/bin:/bin","LANG":"C.UTF-8","DECKBILD_REQUIRE_AMD_GPU":"1"}
    for i,n in enumerate(ARCH_ORDER):
        if active_steam_app() or not enough_memory():raise ValueError("game active or low memory")
        w,d,f,_=ARCH_MODELS[n]
        print(f"factor={f} mode={n} pass={i+1}",flush=True)
        cmd=[str(staged/"factorial-bench"),str(staged),str(staged/(n+".f32")),str(w),str(d),str(f),"hardware","on","unused"]
        p=subprocess.run(cmd,env=env,capture_output=True,text=True,timeout=45,check=True)
        if len(p.stdout)>16384 or len(p.stderr)>16384:raise ValueError("oversized output")
        rows=[l[len("architecture_bench_json="):] for l in p.stdout.splitlines() if l.startswith("architecture_bench_json=")]
        if len(rows)!=1:raise ValueError("missing or duplicate benchmark")
        sha=json.loads((staged/(n+".json")).read_text())["sha256"]
        runs.append({"model":n,"model_sha256":sha,"metrics":json.loads(rows[0])})
    if active_steam_app() or not enough_memory():raise ValueError("game active or low memory")
    return canonical_architecture({"schema":2,"commit":ARCH_COMMIT,"started_utc":started,"kernel":os.uname().release,"software_test":False,"complete":True,"runs":runs})

def main():
    if os.geteuid()==0 or len(sys.argv)!=2:raise ValueError("non-root only")
    if active_steam_app():raise ValueError("close running Steam games")
    bundle=Path(sys.argv[1]).resolve(strict=True)
    home=Path(os.environ["HOME"]).resolve(strict=True)
    parent=home/".local"/"share"/"deckbild-realism-benchmark"
    parent.mkdir(parents=True,exist_ok=True)
    if parent.resolve()!=parent or parent.stat().st_uid!=os.geteuid():raise ValueError("unsafe report directory")
    folder=Path(tempfile.mkdtemp(prefix="run-",dir=parent))
    result=folder/"results"
    staged=folder/"payload"
    try:
        if (bundle/"factorial-bench").is_file():
            stage_architecture(bundle,staged)
            report=run_architecture(staged)
            result.mkdir(mode=0o700)
            (result/"report.json").write_text(json.dumps(report,allow_nan=False))
        else:
            stage_bundle(bundle,staged)
            subprocess.run(["/usr/bin/python3","-I","-u",str(staged/"hardware-compare.py"),"--output",str(result)],check=True)
            path=result/"report.json"
            if path.stat().st_size>100000:raise ValueError("oversized result")
            report=json.loads(path.read_text())
    finally:
        if staged.exists():shutil.rmtree(staged)
    if report.get("complete") is not True or report.get("software_test") is not False:raise ValueError("incomplete physical result")
    print("report_json="+json.dumps(report,separators=(",",":"),allow_nan=False),flush=True)

if __name__=="__main__":main()
