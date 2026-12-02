"""Future host-owned native render evidence envelope.

This module accepts metadata and compact GPU histograms, never pixels or
pointers. The existing private report boundary must validate the exact run.
Host authentication and queue proof are separate prerequisites; a JSON source
label alone is never authorization to access the GPU.
"""
import json,re
from native_dispatch_receipt import canonical as dispatch,summarize as summarize_dispatch
from semantic_evidence import tags,hist,summarize_tags,req,ROLES,constants,interval
MAX_BYTES=512*1024
def empty(run):
    return {"schema":"native-render-evidence-v1","run_id":run,"ffx":[],"semantic":[],"histograms":[]}
def canonical(d,run):
    req(type(run) is str and re.fullmatch(r"[a-f0-9]{32}",run))
    req(type(d) is dict and set(d)==(set(empty(run))|{k for k in ("constants","intervals","stream_status") if k in d}) and d["schema"]=="native-render-evidence-v1" and d["run_id"]==run)
    f=d["ffx"];s=d["semantic"];h=d["histograms"]
    req(type(f) is list and len(f)<=64 and type(s) is list and len(s)<=64 and type(h) is list and len(h)<=64)
    for i,r in enumerate(f,1):
        dispatch(r,run);req(r["sequence"]==i)
    last=-1
    for row in s:
        req(type(row) is dict and set(row)=={"offset_ms","batch"})
        t=row["offset_ms"];req(type(t) is int and last<=t<=3600000);last=t
        tags(row["batch"])
    c=d.get("constants",[])
    req(type(c) is list and len(c)<=64)
    last=-1
    for row in c:
        req(type(row) is dict and set(row)=={"offset_ms","sample"})
        t=row["offset_ms"];req(type(t) is int and last<=t<=3600000);last=t
        constants(row["sample"])
    iv=d.get("intervals",[])
    req(type(iv) is list and len(iv)<=64)
    last=-1
    for row in iv:
        req(type(row) is dict and set(row)=={"offset_ms","sample"})
        t=row["offset_ms"];req(type(t) is int and last<t<=3600000);last=t
        interval(row["sample"])
    last=-1
    for row in h:
        req(type(row) is dict and set(row)=={"offset_ms","sample","semantic_index"})
        t=row["offset_ms"];req(type(t) is int and last<=t<=3600000);last=t
        i=row["semantic_index"];req(type(i) is int and 0<=i<len(s) and s[i]["offset_ms"]<=t)
        p=hist(row["sample"])
        # A histogram must be associated with an observed role/extent. This
        # validates consistency, not live queue ownership or actual execution.
        req(any(r["role"]==p["role"] and r["present"] and r["size"]==p["size"] for r in s[i]["batch"]["rows"]))
    if "stream_status" in d:
        status=d["stream_status"];req(type(status) is dict and set(status)=={"ffx","semantic"})
        for key,rows in (("ffx",f),("semantic",iv)):
            value=status[key];req(value in ("reported","empty","missing","invalid"))
            req((value=="reported")==bool(rows))
    req(len(json.dumps(d,separators=(",",":"),allow_nan=False).encode())<=MAX_BYTES)
    return d
def summarize(d,run):
    canonical(d,run)
    roles=summarize_tags([r["batch"] for r in d["semantic"]])
    for row in d.get("intervals",[]):
        for r in row["sample"]["roles"]:
            v=roles["roles"].setdefault(ROLES[r["role"]],{"present_samples":0,"removed_samples":0,"dimensions":[],"formats":[],"lifecycles":[]})
            v["present_samples"]+=r["present_tags"];v["removed_samples"]+=r["removed_tags"]
            if r["last"] is not None:
                t=r["last"]
                for key,value in (("dimensions",t["size"]),("formats",t["format"]),("lifecycles",t["lifecycle"])):
                    if (key!="dimensions" or value!=[0,0]) and value not in v[key]:v[key].append(value)
    roles["intervals"]=len(d.get("intervals",[]))
    for row in d["histograms"]:
        p=row["sample"];key=ROLES[p["role"]]
        r=roles["roles"][key]
        # Distinguish reported samples from independent GPU qualification.
        r["reported_histogram_samples"]=r.get("reported_histogram_samples",0)+1
        r["reported_grid_points"]=r.get("reported_grid_points",0)+p["counters"][0]
    return {"ffx":summarize_dispatch(d["ffx"],run),"semantic":roles,
            "histogram_count":len(d["histograms"]),"camera_constant_samples":len(d.get("constants",[]))+sum(r["sample"]["camera_samples"] for r in d.get("intervals",[])),"raw_buffer_captured":False,
            "stream_status":d.get("stream_status"),"independent_gpu_execution_verified":False}
