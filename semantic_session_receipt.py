"""Bounded line protocol for the future host-owned semantic interval producer."""
import json,re
from semantic_evidence import interval,req
LIMIT=384*1024
MAX_LINE=24*1024
def unique(pairs):
    out={}
    for k,v in pairs:
        req(k not in out);out[k]=v
    return out
def parse(data,run):
    req(type(run) is str and re.fullmatch(r"[a-f0-9]{32}",run))
    req(type(data) is bytes and len(data)<=LIMIT)
    lines=data.split(b"\n")[:-1]
    req(len(lines)<=64)
    result=[];previous=-1
    for i,line in enumerate(lines,1):
        req(0<len(line)<=MAX_LINE)
        r=json.loads(line,object_pairs_hook=unique)
        req(type(r) is dict and set(r)=={"schema","run_id","sequence","offset_ms","sample"} and r["schema"]=="native-semantic-session-v1" and r["run_id"]==run)
        req(type(r["sequence"]) is int and r["sequence"]==i)
        t=r["offset_ms"];req(type(t) is int and previous<t<=3600000);previous=t
        result.append({"offset_ms":t,"sample":interval(r["sample"])})
    return result
