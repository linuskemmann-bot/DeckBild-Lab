"""Physical timing report; bounded optional extension of the unchanged fsr-1 receipt."""
from fsr_gpu_timing import TARGETS,MODES
import math
REASONS={"idle_or_memory","disk_space","payload_invalid","timeout","device_lost","process_failed","invalid_result","adapter_changed","no_correction"}
def canonical_timing(t):
    if not isinstance(t,dict) or t.get("revision")!="gpu-timing-v1" or t.get("status") not in ("passed","failed"):raise ValueError("timing")
    out=dict(revision="gpu-timing-v1",status=t["status"])
    cases=t.get("cases")
    if not isinstance(cases,list) or len(cases)>len(TARGETS):raise ValueError("timing cases")
    out["cases"]=[]
    for i,c in enumerate(cases):
        w,h=TARGETS[i]
        if c.get("extent")!=[w,h] or c.get("output_extent")!=[w*2,h*2]:raise ValueError("extent")
        modes=c.get("modes")
        if not isinstance(modes,dict) or set(modes)!=set(MODES):raise ValueError("modes")
        q=dict(extent=[w,h],output_extent=[2*w,2*h],modes={})
        for mode in MODES:
            samples=modes[mode]
            if not isinstance(samples,list) or len(samples)!=6:raise ValueError("samples")
            clean=[]
            for j,r in enumerate(samples):
                row={}
                for k,lo,hi in (("frame",j,j),("frequency",1,10**12),("model_ticks",0,6*10**13),("fsr_ticks",1,6*10**13),("readback_ticks",0,6*10**13),("total_ticks",1,6*10**13)):
                    v=r[k]
                    if type(v) is not int or not lo<=v<=hi:raise ValueError(k)
                    row[k]=v
                if row["total_ticks"]!=sum(row[k] for k in ("model_ticks","fsr_ticks","readback_ticks")) or row["total_ticks"]>row["frequency"]*60 or (mode=="same-on" and row["model_ticks"]<=0):raise ValueError("ticks")
                if clean and row["frequency"]!=clean[0]["frequency"]:raise ValueError("frequency")
                clean.append(row)
            q["modes"][mode]=clean
        n=c.get("changed_pixels")
        if not isinstance(n,list) or len(n)!=6 or any(type(x) is not int or not 0<x<=4*w*h for x in n):raise ValueError("change")
        q["changed_pixels"]=n
        out["cases"].append(q)
    if t["status"]=="passed":
        if len(cases)!=len(TARGETS):raise ValueError("incomplete timing")
    else:
        reason=t.get("failure_code")
        if reason not in REASONS:raise ValueError("timing reason")
        out["failure_code"]=reason
        if "failed_extent" in t:
            if len(cases)>=len(TARGETS) or t["failed_extent"]!=list(TARGETS[len(cases)]):raise ValueError("failed extent")
            out["failed_extent"]=t["failed_extent"]
    return out
