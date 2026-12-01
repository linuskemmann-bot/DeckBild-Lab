"""Read-only, bounded native Realism evidence from the existing host log.
A submitted command is not completion. Missing/stale evidence is not OFF.
No raw log text, file paths or process details leave this module.
"""
import math,os,re,stat,time
from pathlib import Path
from adapter_discovery import inspect_witcher

PREFIX=re.compile(r"^(?:\[\d{2}:\d{2}:\d{2}\.\d+\] \[I\] |\d{2}:\d{2}:\d{2}\.\d+\tI\t)(?:[A-Za-z_][A-Za-z0-9_:<>() .-]{0,159} )?DeckBild Realism (native|managed): (.*)$")
TIMING=re.compile(r"(?:native|managed)_gpu_timing samples=([1-9][0-9]{0,8}) mean_ms=([0-9]+\.[0-9]+) min_ms=([0-9]+\.[0-9]+) max_ms=([0-9]+\.[0-9]+) correction_only=1")
SUBMITTED=re.compile(r"(?:native_preview=submitted(?: model=(?:confirmed_auto|axial_sdr))? color_only=1|managed_preview=submitted(?: model=axial_sdr)? color_only=1 strength=1 SDR=1|managed_preview=submitted model=direct_hdr (?:PQ|scRGB)=1)")
STOP_REASONS={"gpu_budget","low_memory","timing_unavailable","unsupported_or_failed","allocation_failed"}
def stop_marker(msg,route):
    if msg==route+"_preview=stopped":return {}
    prefix=route+"_preview=stopped reason="
    if msg.startswith(prefix) and msg[len(prefix):] in STOP_REASONS:return {"reason":msg[len(prefix):]}
    return None
STATES={"unknown","waiting","submitted","gpu_confirmed","stopped","stale","blocked"}
REASONS={"low_memory","gpu_busy","authorization","effect_not_authorized","queue_changed","owner_mismatch","present_flags","guard_stopped","warmup","queue_interface","output_stopped","color_not_observed","color_unsupported","swapchain_interface","swapchain_description","backbuffer_unsupported","device_mismatch","model_unavailable","timing_unavailable","submission_failed","allocation_failed","present1_unsupported","not_attempted"}
HISTORICAL={"startup","swapchain","color","submitted","completed","stopped","blocked"}
PROBE=re.compile(r"^(?:\[\d{2}:\d{2}:\d{2}\.\d+\] \[I\] |\d{2}:\d{2}:\d{2}\.\d+\tI\t)(?:[A-Za-z_][A-Za-z0-9_:<>() .-]{0,159} )?DeckBild Realism native probe: DXGI-only stage=2$")
def historical_marker(line):
    try:line=line.decode("utf-8").rstrip("\r")
    except UnicodeError:return None
    if PROBE.fullmatch(line):return "startup"
    m=PREFIX.fullmatch(line)
    if not m:return None
    route,msg=m.groups()
    if not msg.startswith(route+"_"):return None
    if msg=="managed_startup=1":return "startup"
    if TIMING.fullmatch(msg):return "completed"
    if SUBMITTED.fullmatch(msg):return "submitted"
    if stop_marker(msg,route) is not None:return "stopped"
    if msg=="native_swapchain wrapped=1":return "swapchain"
    if re.fullmatch(r"native_color observed=1 value=[0-9]{1,10}",msg):return "color"
    if msg.startswith(route+"_status reason=") and msg.split("=",1)[1] in REASONS:return "blocked"
    return None
def valid_evidence(value):
    if not isinstance(value,dict) or not isinstance(value.get("state"),str) or value.get("state") not in STATES:return {"state":"unknown"}
    state=value["state"]
    out={"state":state}
    if state=="gpu_confirmed":
        n=value.get("samples");nums=[value.get(k) for k in ("min_ms","mean_ms","max_ms")]
        if type(n) is not int or not 1<=n<=100000000 or any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=10000 for v in nums) or nums!=sorted(nums) or nums[1]<=0:return {"state":"unknown"}
        out.update(samples=n,min_ms=nums[0],mean_ms=nums[1],max_ms=nums[2])
    if state=="stopped" and isinstance(value.get("reason"),str) and value["reason"] in STOP_REASONS:out["reason"]=value["reason"]
    if value.get("route") in ("native","managed"):out["route"]=value["route"]
    if state=="blocked" and isinstance(value.get("reason"),str) and value["reason"] in REASONS:out["reason"]=value["reason"]
    if isinstance(value.get("historical"),str) and value["historical"] in HISTORICAL:out["historical"]=value["historical"]
    return out

class NativeLog:
    def __init__(self):
        self.identity=None;self.offset=0;self.fragment=b"";self.value={"state":"waiting"};self.last=None;self.historical=None
    def _result(self):
        return dict(self.value,**({"historical":self.historical} if self.historical else {}))
    def _consume(self,line,now):
        try:m=PREFIX.fullmatch(line.decode("utf-8").rstrip("\r"))
        except UnicodeError:return
        if not m:
            try:
                if PROBE.fullmatch(line.decode("utf-8").rstrip("\\r")):self.value={"state":"waiting","route":"native"};self.last=None
            except UnicodeError:pass
            return
        route,msg=m.groups()
        if not msg.startswith(route+"_"):return
        if msg=="managed_startup=1":
            self.value={"state":"waiting","route":route};self.last=None;return
        stopped=stop_marker(msg,route)
        if stopped is not None:
            self.value={"state":"stopped","route":route,**stopped};self.last=now;return
        if self.value["state"]=="stopped":return
        if msg.startswith(route+"_status reason=") and msg.split("=",1)[1] in REASONS:
            self.value={"state":"blocked","route":route,"reason":msg.split("=",1)[1]};self.last=now;return
        if SUBMITTED.fullmatch(msg) and self.value["state"]!="gpu_confirmed":
            self.value={"state":"submitted","route":route};self.last=now;return
        m=TIMING.fullmatch(msg)
        if m:
            v=valid_evidence({"state":"gpu_confirmed","route":route,"samples":int(m[1]),"mean_ms":float(m[2]),"min_ms":float(m[3]),"max_ms":float(m[4])})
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
                    # Inspect a bounded historical tail, never replay it as live evidence.
                    self.historical=None
                    f.seek(max(0,s.st_size-65536));tail=f.read(65536)
                    lines=tail.splitlines()
                    if s.st_size>65536:lines=lines[1:]
                    for line in lines[-512:]:
                        if len(line)<=2048:
                            marker=historical_marker(line)
                            if marker:self.historical=marker
                    self.identity=ident;self.offset=s.st_size;self.fragment=b"";self.value={"state":"waiting"};self.last=None
                    return self._result()
                if s.st_size>self.offset:
                    if s.st_size-self.offset>65536 or not -2<=wall-s.st_mtime<=15:
                        self.offset=s.st_size;self.fragment=b"";self.value={"state":"waiting"};self.last=None
                        return self._result()
                    f.seek(self.offset);raw=f.read(min(65536,s.st_size-self.offset));self.offset+=len(raw)
                    chunks=(self.fragment+raw).split(b"\n");self.fragment=chunks.pop()
                    if len(self.fragment)>2048:self.fragment=b""
                    for line in chunks:
                        if len(line)<=2048:self._consume(line,now)
        except (OSError,ValueError):
            self.identity=None;self.fragment=b"";self.value={"state":"unknown"};self.last=None;self.historical=None
            return self._result()
        if self.value["state"] in ("gpu_confirmed","submitted","blocked") and (self.last is None or now-self.last>15):return {"state":"stale",**({"historical":self.historical} if self.historical else {})}
        return self._result()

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
