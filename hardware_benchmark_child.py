"""Fixed non-root benchmark entry point; no external paths from frontend."""
import hashlib,json,os,re,shutil,subprocess,sys,tempfile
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
        stage_bundle(bundle,staged)
        subprocess.run(["/usr/bin/python3","-I","-u",str(staged/"hardware-compare.py"),"--output",str(result)],check=True)
    finally:
        if staged.exists():shutil.rmtree(staged)
    path=result/"report.json"
    if path.stat().st_size>100000:raise ValueError("oversized result")
    report=json.loads(path.read_text())
    if report.get("complete") is not True or report.get("software_test") is not False:raise ValueError("incomplete physical result")
    print("report_json="+json.dumps(report,separators=(",",":"),allow_nan=False),flush=True)

if __name__=="__main__":main()
