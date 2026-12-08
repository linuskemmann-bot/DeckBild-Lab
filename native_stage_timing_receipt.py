"""Read bounded native stage timing only after the existing AMD probe verifier.

The caller supplies the result of the original verify(root) and its observed
PCI device IDs. Do not use this as a replacement for frame, route or adapter
verification. No raw image or log is returned; the original budget is intact.
"""
import hashlib,math,re
from pathlib import Path
STAGES=("history","input_pack","stem","residual_1","residual_2","rgb_head","compose")
SCHEMA="native-v11-stage-timing-v1"
MAX_LOG=2*1024*1024
MAX_UINT64=(1<<64)-1
KEYS={"schema","frame","generation","ticks","frequency","stage_ticks","fixture_only","runtime_approved","physical_game_approved","physical_hardware_attested"}
def require(ok,why):
    if not ok:raise ValueError(why)
def uint(x,minimum=0):
    return type(x) is int and minimum<=x<=MAX_UINT64
def canonical(r):
    require(type(r) is dict and set(r)==KEYS and r["schema"]==SCHEMA,"stage schema")
    require(r["fixture_only"] is True and all(r[k] is False for k in ("runtime_approved","physical_game_approved","physical_hardware_attested")),"stage approval")
    require(type(r["frame"]) is int and r["frame"]==0 and type(r["generation"]) is int and r["generation"]==1,"stage identity")
    require(uint(r["ticks"],1) and uint(r["frequency"],1),"stage total")
    a=r["stage_ticks"]
    require(type(a) is list and len(a)==len(STAGES) and all(uint(t) for t in a) and sum(a)==r["ticks"],"stage interval sum")
    return dict(r,stage_ticks=list(a))
def same_total(detail,ms):
    r=canonical(detail)
    require(type(ms) in (float,int) and math.isfinite(ms) and ms>0,"original model cost")
    require(math.isclose(1000*r["ticks"]/r["frequency"],ms,rel_tol=6e-6,abs_tol=1e-6),"stage total differs from original cost")
    return r
def read_stage_timing(root,verified,pci_devices):
    """Call only on retained outputs immediately after verify(root) succeeds."""
    require(type(verified) is dict and verified.get("schema")=="native-alpha-hardware-probe-v1" and verified.get("status")=="passed","unqualified probe")
    require(verified.get("fixture_only") is True and verified.get("candidate_adapter_only") is True and verified.get("last_reset_bit_exact") is True and all(verified.get(k) is False for k in ("runtime_approved","physical_game_approved","physical_hardware_attested")),"unqualified controls")
    a=verified["adapters"]
    require(a["bypass"]==a["probe"],"adapter mismatch")
    d=a["probe"]
    require(type(d) is dict and set(d)=={"vendor","device","software_flag"} and all(type(v) is int for v in d.values()) and d["vendor"]==4098 and d["software_flag"]==0 and 0<d["device"]<=65535 and d["device"] in pci_devices,"AMD PCI mismatch")
    result=None
    for mode in ("bypass","probe"):
        path=Path(root)/mode/"stdout.log"
        require(path.is_file() and not path.is_symlink() and path.stat().st_size<=MAX_LOG,"stage log size")
        with path.open("rb") as f:raw=f.read(MAX_LOG+1)
        require(len(raw)<=MAX_LOG and hashlib.sha256(raw).hexdigest()==verified["log_sha256"][mode],"stage log changed")
        lines=raw.decode("utf-8","strict").splitlines()
        exports=[x for x in lines if x.startswith("NATIVE_TIMING_EXPORT")]
        require(exports==["NATIVE_TIMING_EXPORT present=1"],"timing export identity")
        rows=[x for x in lines if x.startswith("NATIVE_STAGE_TIMING")]
        if mode=="bypass":
            require(not rows,"timing on bypass");continue
        require(len(rows)==1 and len(rows[0])<=512,"stage receipt count")
        m=re.fullmatch(r"NATIVE_STAGE_TIMING frame=(\d{1,20}) generation=(\d{1,20}) ticks=(\d{1,20}) frequency=(\d{1,20}) stages=(\d{1,20}(?:,\d{1,20}){6}) guards=passed",rows[0],flags=re.ASCII)
        require(m is not None,"stage receipt syntax")
        f,g,t,h=map(int,m.groups()[:4])
        result=canonical(dict(schema=SCHEMA,frame=f,generation=g,ticks=t,frequency=h,stage_ticks=list(map(int,m[5].split(","))),fixture_only=True,runtime_approved=False,physical_game_approved=False,physical_hardware_attested=False))
        r=verified["modes"]["probe"][0]
        require(r["frame"]==r["cost_frame"]=="0" and r["cost_valid"]==r["recorded"]==r["restored"]=="1","stage active frame")
        same_total(result,float(r["cost_ms"]))
        same_total(result,verified["model_ms"])
    require(result is not None,"missing stage receipt")
    return result
