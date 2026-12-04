"""Strict descriptor-only evidence from direct FFX inputs.
No GPU contents, pointers, provider success or execution permission asserted.
"""
import math,re
SCHEMA="deckbild-direct-ffx-input-v1"
ROUTES=(1,2,3)
MAX_ROWS=64
SIZE=("render","target","depth_size","motion_size")
INT=("depth_fmt","motion_fmt","depth_state","motion_state","dispatch_flags")
SCALARS={"pre_exposure":(0.000001,100000),"camera_near":(-1e9,1e9),"camera_far":(-1e9,1e9),
         "vertical_fov":(0,3.141593),"world_scale":(0,1e9)}
FIELDS={"route","sequence",*SIZE,*INT,"motion_scale","jitter",*SCALARS,"reset","optional_mask"}
def require(ok):
    if not ok:raise ValueError("invalid direct input evidence")
def integer(v,lo,hi):require(type(v) is int and lo<=v<=hi)
def scalar(v,lo,hi,nullable=False):
    require((nullable and v is None) or (type(v) in (int,float) and math.isfinite(v) and lo<=v<=hi))
def row(v):
    require(type(v) is dict and set(v)==FIELDS)
    integer(v["route"],1,3);integer(v["sequence"],1,2**64-1)
    for k in SIZE:
        x=v[k];require(type(x) is list and len(x)==2)
        for n in x:integer(n,0 if k=="target" else 1,16384)
        if k=="target":require(x==[0,0] or all(x))
    for k in INT:integer(v[k],0,2**32-1)
    for k in ("motion_scale","jitter"):
        x=v[k];require(type(x) is list and len(x)==2)
        for n in x:scalar(n,-16384 if k=="motion_scale" else -16,16384 if k=="motion_scale" else 16,k=="jitter")
    for k,(lo,hi) in SCALARS.items():scalar(v[k],lo,hi,True)
    require(type(v["reset"]) is bool);integer(v["optional_mask"],0,7)
    return v
def empty(run):
    return {"schema":SCHEMA,"run_id":run,"rows":[],"malformed":0,"truncated":False,"gpu_contents_verified":False}
def canonical(v,run):
    require(type(run) is str and re.fullmatch(r"[a-f0-9]{32}",run))
    require(type(v) is dict and set(v)==set(empty(run)) and v["schema"]==SCHEMA and v["run_id"]==run)
    require(v["gpu_contents_verified"] is False and type(v["truncated"]) is bool)
    integer(v["malformed"],0,16*1024*1024)
    require(type(v["rows"]) is list and len(v["rows"])<=MAX_ROWS*len(ROUTES))
    counts={r:0 for r in ROUTES}
    last={r:0 for r in ROUTES}
    for x in v["rows"]:
        row(x);r=x["route"];require(x["sequence"]>last[r]);last[r]=x["sequence"];counts[r]+=1
        require(counts[r]<=MAX_ROWS)
    return v
