"""Fixed non-root benchmark entry point; no external paths from frontend."""
import json,os,subprocess,sys,tempfile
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
    subprocess.run(["/usr/bin/python3","-I","-u",str(bundle/"hardware-compare.py"),"--output",str(result)],check=True)
    path=result/"report.json"
    if path.stat().st_size>100000:raise ValueError("oversized result")
    report=json.loads(path.read_text())
    if report.get("complete") is not True or report.get("software_test") is not False:raise ValueError("incomplete physical result")
    print("report_json="+json.dumps(report,separators=(",",":"),allow_nan=False),flush=True)

if __name__=="__main__":main()
