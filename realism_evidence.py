"""Read-only, bounded native Realism evidence from the existing host log.
A submitted command is not completion. Missing/stale evidence is not OFF.
No raw log text, file paths or process details leave this module.
"""
import math,os,re,stat,time
from pathlib import Path
from adapter_discovery import inspect_witcher

PREFIX=re.compile(r"^(?:\[\d{2}:\d{2}:\d{2}\.\d+\] \[I\] |\d{2}:\d{2}:\d{2}\.\d+\tI\t)DeckBild Realism native: (.*)$")
TIMING=re.compile(r"native_gpu_timing samples=([1-9][0-9]{0,8}) mean_ms=([0-9]+\.[0-9]+) min_ms=([0-9]+\.[0-9]+) max_ms=([0-9]+\.[0-9]+) correction_only=1")
SUBMITTED=re.compile(r"native_preview=submitted(?: model=(?:confirmed_auto|axial_sdr))? color_only=1")
STATES={"unknown","waiting","submitted","gpu_confirmed","stopped","stale"}
def valid_evidence(value):
    if not isinstance(value,dict) or value.get("state") not in STATES:return {"state":"unknown"}
    state=value["state"]
    out={"state":state}
    if state=="gpu_confirmed":
        n=value.get("samples");nums=[value.get(k) for k in ("min_ms","mean_ms","max_ms")]
        if type(n) is not int or not 1<=n<=100000000 or any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=10000 for v in nums) or nums!=sorted(nums) or nums[1]<=0:return {"state":"unknown"}
        out.update(samples=n,min_ms=nums[0],mean_ms=nums[1],max_ms=nums[2])
    if state=="stopped" and value.get("reason")=="gpu_budget":out["reason"]="gpu_budget"
    return out

class NativeLog:
    def __init__(self):
        self.identity=None;self.offset=0;self.fragment=b"";self.value={"state":"waiting"};self.last=None
    def _consume(self,line,now):
        try:m=PREFIX.fullmatch(line.decode("utf-8").rstrip("\r"))
        except UnicodeError:return
        if not m:return
        msg=m[1]
        if msg in ("native_preview=stopped","native_preview=stopped reason=gpu_budget"):
            self.value={"state":"stopped"}
            if msg.endswith("gpu_budget"):self.value["reason"]="gpu_budget"
            self.last=now;return
        if self.value["state"]=="stopped":return
        if SUBMITTED.fullmatch(msg) and self.value["state"]!="gpu_confirmed":self.value={"state":"submitted"};self.last=now;return
        m=TIMING.fullmatch(msg)
        if m:
            v=valid_evidence({"state":"gpu_confirmed","samples":int(m[1]),"mean_ms":float(m[2]),"min_ms":float(m[3]),"max_ms":float(m[4])})
            if v["state"]=="gpu_confirmed":self.value=v;self.last=now
    def poll(self,path,now=None,wall=None):
        now=time.monotonic() if now is None else now
        wall=time.time() if wall is None else wall
        try:
            fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
            with os.fdopen(fd,"rb") as f:
                s=os.fstat(f.fileno())
                if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid():raise OSError("wrong log")
                ident=(s.st_dev,s.st_ino)
                if self.identity!=ident or s.st_size<self.offset:
                    # Never replay pre-existing evidence, even when opened mid-game.
                    self.identity=ident;self.offset=s.st_size;self.fragment=b"";self.value={"state":"waiting"};self.last=None
                    return dict(self.value)
                if s.st_size>self.offset:
                    if s.st_size-self.offset>65536 or not -2<=wall-s.st_mtime<=15:
                        self.offset=s.st_size;self.fragment=b"";self.value={"state":"waiting"};self.last=None
                        return dict(self.value)
                    f.seek(self.offset);raw=f.read(min(65536,s.st_size-self.offset));self.offset+=len(raw)
                    chunks=(self.fragment+raw).split(b"\n");self.fragment=chunks.pop()
                    if len(self.fragment)>2048:self.fragment=b""
                    for line in chunks:
                        if len(line)<=2048:self._consume(line,now)
        except (OSError,ValueError):
            self.identity=None;self.fragment=b"";self.value={"state":"unknown"};self.last=None
            return dict(self.value)
        if self.value["state"] in ("gpu_confirmed","submitted") and (self.last is None or now-self.last>15):return {"state":"stale"}
        return dict(self.value)

class RealismEvidence:
    def __init__(self,home):
        self.home=Path(home);self.path=None;self.next_discovery=0.;self.log=NativeLog()
    def poll(self,app):
        if app!=292030:
            self.path=None;self.next_discovery=0.;self.log=NativeLog();return {"state":"unknown"}
        now=time.monotonic()
        if now>=self.next_discovery:
            self.next_discovery=now+30
            targets=inspect_witcher(self.home,include_paths=True).get("targets",[])
            paths=[Path(x["folder"])/"DeckBildRealism.log" for x in targets if x.get("mode")=="DX12"]
            path=paths[0] if len(paths)==1 else None
            if path!=self.path:self.path=path;self.log=NativeLog()
        return self.log.poll(self.path) if self.path else {"state":"unknown"}
