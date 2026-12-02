"""Strict local reader for sampled FSR dispatch descriptors.

Metadata only: a successful provider call does not prove GPU execution,
valid texture contents, or a particular provider version. No binary pointers,
paths, raw images or arbitrary strings are exported.
"""
import json,math,os,re,stat
SCHEMA="native-dispatch-metadata-v1"
LIMIT=64*1536
SCHEMA_V2="native-dispatch-metadata-v2"
FIELDS={"schema","run_id","sequence","depth_size","motion_size","depth_format","motion_format","depth_state","motion_state","motion_scale","provider_rc"}
def require(ok):
    if not ok:raise ValueError("invalid native dispatch receipt")
TEMPORAL_FIELDS={"render_size","upscale_size","color_format","output_format","dispatch_flags","optional_buffers_mask","jitter","engine_frame_ms","pre_exposure","camera_near","camera_far","vertical_fov_rad","viewspace_to_meters","sharpness","history_reset","sharpening_enabled"}
def nullable(v,lo,hi):
    require(v is None or (type(v) in (float,int) and math.isfinite(v) and lo<=v<=hi))
def temporal(p):
    require(type(p) is dict and set(p)==TEMPORAL_FIELDS)
    for k in ("render_size","upscale_size"):
        v=p[k]
        require(type(v) is list and len(v)==2 and all(type(n) is int and 0<=n<=16384 for n in v))
        require(all(v) or (k=="upscale_size" and v==[0,0]))
    for k in ("color_format","output_format","dispatch_flags"):
        require(type(p[k]) is int and 0<=p[k]<=0xffffffff)
    require(type(p["optional_buffers_mask"]) is int and 0<=p["optional_buffers_mask"]<=7)
    j=p["jitter"];require(type(j) is list and len(j)==2)
    for v in j:nullable(v,-16,16)
    for k,lo,hi in (("engine_frame_ms",0,10000),("pre_exposure",.000001,100000),("camera_near",-1e9,1e9),("camera_far",-1e9,1e9),("vertical_fov_rad",0,3.141593),("viewspace_to_meters",0,1e9),("sharpness",0,1)):
        nullable(p[k],lo,hi)
    for k in ("history_reset","sharpening_enabled"):require(type(p[k]) is bool)
    return p
def canonical(row,run):
    require(type(run) is str and re.fullmatch(r"[a-f0-9]{32}",run))
    require(type(row) is dict and row.get("schema") in (SCHEMA,SCHEMA_V2))
    require(set(row)==(FIELDS|{"temporal"} if row["schema"]==SCHEMA_V2 else FIELDS) and row["run_id"]==run)
    if row["schema"]==SCHEMA_V2:temporal(row["temporal"])
    require(type(row["provider_rc"]) is int and row["provider_rc"]==0)
    require(type(row["sequence"]) is int and 1<=row["sequence"]<=64)
    for k in ("depth_size","motion_size"):
        v=row[k];require(type(v) is list and len(v)==2 and all(type(n) is int and 1<=n<=16384 for n in v))
    for k in ("depth_format","motion_format","depth_state","motion_state"):
        v=row[k];require(type(v) is int and 0<=v<=0xffffffff)
    v=row["motion_scale"];require(type(v) is list and len(v)==2 and all(type(n) in (float,int) and math.isfinite(n) and abs(n)<=16384 for n in v))
    return row
def read_receipt(folder,run,uid):
    require(type(run) is str and re.fullmatch(r"[a-f0-9]{32}",run))
    fd=os.open(folder,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        try:f=os.open(".deckbild-native-"+run+".jsonl",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
        except FileNotFoundError:return []
        with os.fdopen(f,"rb") as stream:
            s=os.fstat(stream.fileno())
            require(stat.S_ISREG(s.st_mode) and s.st_uid==uid and s.st_nlink==1 and s.st_size<=LIMIT)
            data=stream.read(LIMIT+1)
        require(len(data)<=LIMIT)
    finally:os.close(fd)
    return parse(data,run)
def parse(data,run):
    require(type(data) is bytes and len(data)<=LIMIT)
    # A writer may have been interrupted mid-record; only complete lines count.
    lines=data.split(b"\n")[:-1]
    require(len(lines)<=64)
    result=[]
    for i,line in enumerate(lines,1):
        require(0<len(line)<=1535)
        row=canonical(json.loads(line),run);require(row["sequence"]==i)
        result.append(row)
    return result

def summarize(rows,run):
    """Sampled descriptor statistics, never infer per-frame reset counts,
    actual camera motion, texture contents or GPU execution from these samples."""
    require(type(rows) is list and len(rows)<=64)
    for i,r in enumerate(rows,1):
        canonical(r,run);require(r["sequence"]==i)
    t=[r["temporal"] for r in rows if r["schema"]==SCHEMA_V2]
    def scalar(values):
        values=[v for v in values if v is not None]
        return {"n":len(values),"min":min(values) if values else None,
                "max":max(values) if values else None,"mean":round(sum(values)/len(values),8) if values else None}
    def sizes(key):
        return [list(v) for v in sorted({tuple(p[key]) for p in t})]
    result={"dispatch_samples":len(rows),"temporal_samples":len(t),
            "render_sizes":sizes("render_size"),"upscale_sizes":sizes("upscale_size"),
            "color_formats":sorted({p["color_format"] for p in t}),
            "output_formats":sorted({p["output_format"] for p in t}),
            "dispatch_flags":sorted({p["dispatch_flags"] for p in t}),
            "history_reset_samples":sum(p["history_reset"] for p in t),
            "sharpening_enabled_samples":sum(p["sharpening_enabled"] for p in t),
            "optional_buffer_samples":{k:sum(bool(p["optional_buffers_mask"]&mask) for p in t) for k,mask in (("exposure",1),("reactive",2),("transparency",4))},
            "scalars":{k:scalar([p[k] for p in t]) for k in ("engine_frame_ms","pre_exposure","camera_near","camera_far","vertical_fov_rad","viewspace_to_meters","sharpness")},
            "jitter_x":scalar([p["jitter"][0] for p in t]),"jitter_y":scalar([p["jitter"][1] for p in t]),
            "gpu_contents_verified":False}
    return result
