"""Strict local reader for sampled FSR dispatch descriptors.

Metadata only: a successful provider call does not prove GPU execution,
valid texture contents, or a particular provider version. No binary pointers,
paths, raw images or arbitrary strings are exported.
"""
import json,math,os,re,stat
SCHEMA="native-dispatch-metadata-v1"
LIMIT=64*768
FIELDS={"schema","run_id","sequence","depth_size","motion_size","depth_format","motion_format","depth_state","motion_state","motion_scale","provider_rc"}
def require(ok):
    if not ok:raise ValueError("invalid native dispatch receipt")
def canonical(row,run):
    require(type(run) is str and re.fullmatch(r"[a-f0-9]{32}",run))
    require(type(row) is dict and set(row)==FIELDS and row["schema"]==SCHEMA and row["run_id"]==run)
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
        require(0<len(line)<=767)
        row=canonical(json.loads(line),run);require(row["sequence"]==i)
        result.append(row)
    return result
