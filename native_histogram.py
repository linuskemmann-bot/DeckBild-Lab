"""Versioned GPU histogram receipt. No arbitrary metadata or raw resources.
Fixture receipts are deliberately not admissible as game observations.
"""
import json,math
SCHEMA="native-fsr-histogram-v1"
FIELDS={"schema","source","provider","depth_size","motion_size","grid","motion_scale","counters"}
def require(ok):
    if not ok:raise ValueError("invalid native histogram")
def integer(v,lo,hi):
    require(type(v) is int and lo<=v<=hi);return v
def pair(v,lo,hi):
    require(type(v) is list and len(v)==2)
    return [integer(n,lo,hi) for n in v]
def canonical(p,source="native_dispatch"):
    require(type(p) is dict and set(p)==FIELDS and p["schema"]==SCHEMA)
    require(source in ("native_dispatch","synthetic_warp") and p["source"]==source)
    require(type(p["provider"]) is str and p["provider"] in ("2.3.4","3.1.6"))
    for name in ("depth_size","motion_size"):pair(p[name],1,4096)
    gx,gy=pair(p["grid"],1,64)
    scale=p["motion_scale"]
    require(type(scale) is list and len(scale)==2 and all(type(v) in (float,int) and math.isfinite(v) and 0<abs(v)<=16384 for v in scale))
    c=p["counters"];require(type(c) is list and len(c)==35)
    n=integer(c[0],1,4096);require(n==gx*gy)
    for v in c:integer(v,0,n)
    require(sum(c[3:19])==c[1] and sum(c[19:35])==c[2])
    return p
def summarize(receipts,source="native_dispatch"):
    require(type(receipts) is list and 0<len(receipts)<=64)
    totals=[0]*35
    for p in receipts:
        p=canonical(p,source)
        totals=[a+b for a,b in zip(totals,p["counters"])]
    n=totals[0]
    return {"source":source,"capture_count":len(receipts),"sample_count":n,
            "depth":{"valid":totals[1],"invalid":n-totals[1],"histogram":totals[3:19]},
            "motion":{"valid":totals[2],"invalid":n-totals[2],"histogram":totals[19:35]},
            "depth_bins":"normalized_depth_linear_16","motion_bins":"log2_1_plus_pixel_magnitude_16",
            "raw_buffer_uploaded":False}
def read_fixture_log(raw):
    require(type(raw) is str and len(raw)<=65536)
    prefix="NATIVE_HISTOGRAM "
    receipts=[canonical(json.loads(line[len(prefix):]),"synthetic_warp") for line in raw.splitlines() if line.startswith(prefix)]
    require(len(receipts)==2 and {p["provider"] for p in receipts}=={"2.3.4","3.1.6"})
    return receipts
