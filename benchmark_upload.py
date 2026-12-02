"""Strict synthetic benchmark outbox. Separate from gameplay telemetry.
Only the explicitly requested private Lab Data repository is eligible.
Persistent pending receipts survive plugin reload; no credentials or raw logs.
"""
import base64,hashlib,json,math,os,re,statistics,urllib.error,urllib.parse
from datetime import datetime
from pathlib import Path
from device_auth import TARGET_REPO
from hardware_benchmark_child import EXPECTED_COMMIT,canonical_architecture

MODES=("baseline","tiled_fp32","scalar_int8","dot4","tiled_composite")
STAGES=("downsample_including_reuse_barriers","inference","temporal","hybrid","total")
KEYS=("min_ms","median_ms","p95_ms","max_ms")
SKIPS={"DOT4 extension unavailable","DOT4 feature unavailable","hardware DOT4 acceleration not reported"}
def canonical(report):
    if report.get('schema')==2:return canonical_architecture(report)
    if report.get("complete") is not True or report.get("software_test") is not False or report.get("commit")!=EXPECTED_COMMIT or report.get("schema")!=1:
        raise ValueError("unapproved benchmark report")
    started=report["started_utc"]
    if not isinstance(started,str) or len(started)>40 or datetime.fromisoformat(started).utcoffset() is None:raise ValueError("timestamp")
    kernel=report["kernel"]
    if not isinstance(kernel,str) or not re.fullmatch(r"[A-Za-z0-9._+\-]{1,128}",kernel):raise ValueError("kernel")
    skipped=report["skipped"]
    if skipped!={} and (set(skipped)!={"dot4"} or skipped["dot4"] not in SKIPS):raise ValueError("skipped")
    active=[m for m in MODES if m not in skipped]
    runs=[];identity=None;counts={}
    for row in report["runs"]:
        f,m,d=row["factor"],row["mode"],row["device"]
        if type(f) is not int or f not in (2,4) or m not in active or not isinstance(d,str) or not re.fullmatch(r"4098:[0-9]{1,10}:[0-9]{1,10}:[0-9]{1,10}",d):raise ValueError("device or mode")
        if identity is None:identity=d
        if d!=identity:raise ValueError("device changed")
        v=row["metrics"]
        if v["full"]!=[1280,800] or v["low"]!=[1280//f,800//f] or v["device_type"] not in (1,2) or v["warmup"]!=5 or v["samples"]!=30:raise ValueError("workload")
        clean={k:v[k] for k in ("full","low","device_type","warmup","samples")}
        for stage in STAGES:
            a=[v[stage][k] for k in KEYS]
            if any(type(x) not in (int,float) or not math.isfinite(x) or not 0<=x<=90000 for x in a) or a!=sorted(a):raise ValueError("timing")
            clean[stage]=dict(zip(KEYS,a))
        if clean["total"]["median_ms"]<=0:raise ValueError("zero total")
        counts[(f,m)]=counts.get((f,m),0)+1
        runs.append({"factor":f,"mode":m,"device":d,"metrics":clean})
    if counts!={(f,m):2 for f in (2,4) for m in active}:raise ValueError("incomplete repeats")
    summary={}
    for f in (4,2):
        summary[str(f)]={}
        for m in active:
            vs=[r["metrics"] for r in runs if r["factor"]==f and r["mode"]==m]
            summary[str(f)][m]={s:{"median_of_run_medians_ms":statistics.median(v[s]["median_ms"] for v in vs),"worst_run_p95_ms":max(v[s]["p95_ms"] for v in vs)} for s in STAGES}
    return {"schema":1,"commit":EXPECTED_COMMIT,"started_utc":started,"kernel":kernel,"software_test":False,"complete":True,"runs":runs,"skipped":skipped,"summary":summary}

def encode(report):
    return json.dumps(canonical(report),sort_keys=True,allow_nan=False,separators=(",",":")).encode()
class BenchmarkOutbox:
    encode=staticmethod(encode)
    folder='realism-hardware'
    message='DeckBild Lab synthetic Realism hardware benchmark'
    def __init__(self,path):
        self.path=Path(path);self.error=None
    def _dir(self):
        self.path.mkdir(mode=0o700,parents=True,exist_ok=True)
        if self.path.is_symlink() or self.path.stat().st_mode&0o077:raise ValueError("unsafe outbox")
    def enqueue(self,report):
        raw=self.encode(report)
        if len(raw)>65536:raise ValueError("report too large")
        self._dir();key=hashlib.sha256(raw).hexdigest()
        if (self.path/(key+".sent")).exists():return key
        p=self.path/(key+".json")
        if not p.exists():
            fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
            with os.fdopen(fd,"wb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
        return key
    def pending(self):
        return sorted(p for p in self.path.glob("*.json") if re.fullmatch(r"[a-f0-9]{64}\.json",p.name) and not p.is_symlink())
    def status(self,connected):
        pending=len(self.pending());sent=len(list(self.path.glob("*.sent")))
        return {"upload_state":("waiting_connection" if not connected and pending else "retry" if self.error and pending else "pending" if pending else "uploaded" if sent else "idle"),"pending":pending,"uploaded":sent}
    def send_one(self,sync):
        cfg=sync.config()
        if not cfg or cfg["repo"].lower()!=TARGET_REPO.lower():return False
        items=self.pending()
        if not items:return False
        p=items[0]
        if p.stat().st_size>65536:raise ValueError("report too large")
        raw=p.read_bytes()
        if self.encode(json.loads(raw))!=raw or hashlib.sha256(raw).hexdigest()!=p.stem:raise ValueError("invalid queued report")
        branch=sync.verify_private(cfg)
        suffix="/contents/deckbild-lab/"+self.folder+"/"+p.stem+".json"
        try:
            existing=sync.request(cfg,"GET",suffix+"?ref="+urllib.parse.quote(branch,safe=""))
            if existing.get("type")!="file" or base64.b64decode(existing.get("content",""))!=raw:raise ValueError("existing report conflict")
        except urllib.error.HTTPError as e:
            if e.code!=404:raise
            result=sync.request(cfg,"PUT",suffix,{"message":self.message,"content":base64.b64encode(raw).decode(),"branch":branch})
            if not isinstance(result.get("content"),dict) or result["content"].get("path")!=suffix.removeprefix("/contents/"):raise ValueError("upload not confirmed")
        os.replace(p,p.with_suffix(".sent"));self.error=None
        return True

class FSROutbox(BenchmarkOutbox):
    folder='fsr-hardware'
    message='DeckBild Lab synthetic FSR compatibility receipt'
    @staticmethod
    def encode(report):
        from fsr_report import canonical as canonical_fsr
        return json.dumps(canonical_fsr(report),sort_keys=True,allow_nan=False,separators=(',',':')).encode()
