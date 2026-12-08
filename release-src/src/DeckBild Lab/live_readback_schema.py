"""Strict same-list fence-retired sparse GPU readback evidence, no raw export.
This schema records reported observer evidence; never a model execution permit.
"""
import math,re
SCHEMA="deckbild-live-depth-motion-v1"
LIMIT=32
def require(v):
    if not v:raise ValueError("invalid live readback evidence")
def uint(v,lo,hi):require(type(v) is int and lo<=v<=hi)
def scalar(v):require(type(v) in (int,float) and math.isfinite(v) and 0<abs(v)<=16384)
def summarize(c):
    require(type(c) is list and len(c)==45)
    for x in c:uint(x,0,2**32-1)
    n=256;require(c[0]==n and max(c[1:4])<=n and max(0,c[1]+c[2]-n)<=c[3]<=min(c[1],c[2]))
    require(sum(c[9:25])==c[1] and sum(c[25:41])==c[2])
    require(c[6]<=65535 and c[7]<=65535 and c[8]<=524288)
    if c[1]:
        low=65535-c[7];high=c[6]
        require(low<=high and c[1]*low<=c[4]<=c[1]*high)
    else:require(not any(c[i] for i in (4,6,7)))
    if c[2]:
        require(c[8]<=c[5]<=c[2]*c[8] and all(x<=c[2]*c[8] for x in c[41:45]))
        require(c[41]+c[42]<=c[5]+c[2] and c[43]+c[44]<=c[5]+c[2])
    else:require(not any(c[i] for i in (5,8,41,42,43,44)))
    return {"sample_count":n,"paired_valid_fraction":c[3]/n,"depth_valid_fraction":c[1]/n,
            "depth_mean":c[4]/(65535*c[1]) if c[1] else None,
            "depth_min":(65535-c[7])/65535 if c[1] else None,
            "depth_max":c[6]/65535 if c[1] else None,
            "motion_valid_fraction":c[2]/n,"motion_mean_px":c[5]/(32*c[2]) if c[2] else None,
            "motion_max_px":c[8]/32 if c[2] else None,
            "motion_mean_xy_px":[(c[41]-c[42])/(32*c[2]),(c[43]-c[44])/(32*c[2])] if c[2] else None,
            "depth_histogram":c[9:25],"motion_log2_histogram":c[25:41]}
ROW={"generation","render","depth","motion","grid","scale","copy_bytes","readback_bytes","counters","fence_verified","reset_verified","raw_buffer_exported","model_execution"}
PLANAR={"native_depth_format","depth_row_pitch"}
def row(v):
    require(type(v) is dict and set(v) in (ROW,ROW|PLANAR))
    planar="native_depth_format" in v
    uint(v["generation"],1,2**64-1)
    for k in ("render","depth","motion"):
        a=v[k];require(type(a) is list and len(a)==2)
        for x in a:uint(x,16,4096)
    require(all(v["render"][i]<=v[k][i] for k in ("depth","motion") for i in (0,1)))
    require(v["grid"]==[16,16] and all(type(x) is int for x in v["grid"]))
    require(type(v["scale"]) is list and len(v["scale"])==2)
    for x in v["scale"]:scalar(x)
    w=v["render"][0];pitch=(4*w+255)&~255;stride=(pitch+511)&~511
    if planar:
        require(type(v["native_depth_format"]) is int and v["native_depth_format"]==19)
        dw,dh=v["depth"];z=v["depth_row_pitch"]
        uint(z,dw*4,65536);require(z%256==0)
        expected_copy=dw*dh*4+16*w*4
        expected_readback=((z*dh+511)&~511)+16*stride
        uint(v["copy_bytes"],1,8*1024*1024);uint(v["readback_bytes"],1,8*1024*1024)
        require(v["copy_bytes"]==expected_copy and v["readback_bytes"]==expected_readback and expected_copy<=expected_readback)
    else:
        uint(v["copy_bytes"],1,524288);uint(v["readback_bytes"],1,524288)
        require(v["copy_bytes"]==32*w*4 and v["readback_bytes"]==32*stride)
    require(v["fence_verified"] is True and v["reset_verified"] is True and v["raw_buffer_exported"] is False and v["model_execution"] is False)
    summarize(v["counters"]);return v
def empty(run):
    return {"schema":SCHEMA,"run_id":run,"rows":[],"malformed":0,"truncated":False,"source":"ffx_provider_same_list","raw_buffer_exported":False,"model_execution":False}
ADMISSION_KEYS={"revision","sequence","code","mask","phase","lease_bound"}
def admission(v):
    require(type(v) is dict and set(v)==ADMISSION_KEYS)
    uint(v["revision"],2,2);uint(v["sequence"],1,64);uint(v["code"],1,23)
    uint(v["mask"],0,511);uint(v["phase"],0,6);require(type(v["lease_bound"]) is bool)
    require(v["lease_bound"]==(v["code"]!=1))
    if v["code"]==23:require(v["phase"]==1 and v["mask"]==507)
    return v
TEXTURE_FIELDS=("ffx_type","ffx_format","ffx_flags","ffx_depth","ffx_mips","ffx_state","ffx_width","ffx_height","native_dimension","native_format","native_flags","native_array","native_mips","native_samples","native_layout","native_width","native_height")
GATE_FIELDS=("mask","phase","list_identity","same_device","region_valid","reset")
def texture_rejection(v):
    require(type(v) is dict and set(v)=={"revision","sequence","code","motion","depth","gates"})
    uint(v["revision"],1,1);uint(v["sequence"],1,32);uint(v["code"],4,5)
    for k in ("motion","depth"):
        t=v[k];require(type(t) is dict and set(t)==set(TEXTURE_FIELDS))
        for name,value in t.items():uint(value,0,2**64-1 if name=="native_width" else 2**32-1)
    g=v["gates"];require(type(g) is dict and set(g)==set(GATE_FIELDS))
    uint(g["mask"],0,511);uint(g["phase"],0,6)
    for k in GATE_FIELDS[2:]:uint(g[k],0,1)
    return v
def canonical(v,run):
    require(type(run) is str and re.fullmatch(r"[a-f0-9]{32}",run))
    require(type(v) is dict and set(empty(run))<=set(v)<=set(empty(run))|{"admission","texture_rejections"} and v["schema"]==SCHEMA and v["run_id"]==run)
    if "admission" in v:
        a=v["admission"];require(type(a) is list and 0<len(a)<=64)
        last=0
        for item in a:
            admission(item);require(item["sequence"]>last);last=item["sequence"]
    if "texture_rejections" in v:
        t=v["texture_rejections"];require(type(t) is list and 0<len(t)<=32)
        previous=0
        for item in t:
            texture_rejection(item);require(item["sequence"]>previous);previous=item["sequence"]
    require(v["source"]=="ffx_provider_same_list" and v["raw_buffer_exported"] is False and v["model_execution"] is False)
    require(type(v["truncated"]) is bool);uint(v["malformed"],0,16*1024*1024)
    require(type(v["rows"]) is list and len(v["rows"])<=LIMIT)
    last=0
    for x in v["rows"]:
        row(x);require(x["generation"]>last);last=x["generation"]
    return v
