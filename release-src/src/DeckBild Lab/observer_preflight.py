"""Read-only comparison of the installed AMD graphics libraries to our pinned
SDK observer fixture. Only public binary fingerprints and allowlisted FFX
ordinal metadata enter the private report; no paths or file bytes. Never
loads a DLL, installs an observer or qualifies a live game.
"""
import os,stat,hashlib,struct,re
from pathlib import Path
from adapter_discovery import inspect_witcher
from native_abi import PE,EXPORTS,MAX_FILE
from forwarder_abi import export_surface
SDK_LOADER="e2191d3c0828be45eb8affd4e3ec0378f2293adc345b772a7170edcf3b021ecb"
SDK_PROVIDER="aad4fccccb29084a655f9a4f9f613bd22c8c03fb4a0f8840148cc6543b4ccace"
SDK_ORDINALS={"ffxConfigure":1,"ffxCreateContext":2,"ffxDestroyContext":3,"ffxDispatch":4,"ffxQuery":5}
LOADER="amd_fidelityfx_loader_dx12.dll"
PROVIDER="amd_fidelityfx_upscaler_dx12.dll"
def req(ok):
    if not ok:raise ValueError("invalid observer preflight")
def file_empty():
    return {"status":"unavailable","sha256":None}
def empty():
    return {"installation":"unavailable","loader":file_empty(),"upscaler":file_empty(),"export_status":"unavailable","ordinals":{},"export_count":None,"abi_match":False,"sdk_exact":False,"game_qualified":False}
def read_library(p,uid,with_exports=False):
    row=file_empty();surface=None
    try:
        fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as f:
            s=os.fstat(f.fileno())
            req(stat.S_ISREG(s.st_mode) and s.st_uid==uid and 0<s.st_size<=MAX_FILE)
            h=hashlib.sha256();remaining=s.st_size
            while remaining:
                data=f.read(min(remaining,1024*1024));req(bool(data));h.update(data);remaining-=len(data)
            req(not f.read(1))
            if with_exports:
                try:surface=export_surface(PE(f))
                except (ValueError,struct.error):pass
            after=os.fstat(f.fileno());latest=p.lstat()
            def identity(t):return t.st_dev,t.st_ino,t.st_size,t.st_mtime_ns,t.st_ctime_ns
            req(identity(s)==identity(after)==identity(latest))
            row={"status":"read","sha256":h.hexdigest()}
    except FileNotFoundError:row={"status":"missing","sha256":None}
    except (OSError,ValueError,TypeError,struct.error):pass
    if row["status"]!="read":surface=None
    return row,surface
def scan(home,uid):
    d=empty()
    try:
        info=inspect_witcher(home,include_paths=True)
        targets=[t for t in info.get("targets",[]) if t["mode"]=="DX12"]
        if info.get("state")!="found" or len(targets)!=1:return d
        folder=Path(targets[0]["folder"])
        if folder.resolve()!=folder:return d
        d["installation"]="dx12_found"
        d["loader"],surface=read_library(folder/LOADER,uid,True)
        d["upscaler"],_=read_library(folder/PROVIDER,uid)
        if surface is not None:
            d["export_count"]=len(surface)
            d["ordinals"]={n:i for i,row in surface.items() for n in row["names"] if n in EXPORTS and not row["forwarded"]}
            exact=len(surface)==5 and all(len(r["names"])==1 and not r["forwarded"] for r in surface.values()) and set(d["ordinals"])==EXPORTS
            d["export_status"]="exact_five" if exact else "different"
        d["abi_match"]=d["export_status"]=="exact_five" and d["ordinals"]==SDK_ORDINALS
        d["sdk_exact"]=d["abi_match"] and d["loader"]["sha256"]==SDK_LOADER and d["upscaler"]["sha256"]==SDK_PROVIDER
        return canonical(d)
    except (OSError,ValueError,TypeError,KeyError):return empty()
def canonical(d):
    req(type(d) is dict and set(d)==set(empty()))
    req(d["installation"] in ("unavailable","dx12_found") and d["game_qualified"] is False)
    for k in ("loader","upscaler"):
        r=d[k];req(type(r) is dict and set(r)==set(file_empty()) and r["status"] in ("read","missing","unavailable"))
        if r["status"]=="read":req(type(r["sha256"]) is str and re.fullmatch(r"[a-f0-9]{64}",r["sha256"]))
        else:req(r["sha256"] is None)
    s=d["export_status"];req(s in ("unavailable","exact_five","different"))
    o=d["ordinals"];req(type(o) is dict and set(o)<=EXPORTS and all(type(v) is int and 1<=v<=65535 for v in o.values()))
    c=d["export_count"]
    if s=="unavailable":req(c is None and not o)
    else:req(d["loader"]["status"]=="read" and type(c) is int and 1<=c<=4096 and len(set(o.values()))<=c)
    if s=="exact_five":req(c==5 and set(o)==EXPORTS and len(set(o.values()))==5)
    req(type(d["abi_match"]) is bool and d["abi_match"]==(s=="exact_five" and o==SDK_ORDINALS))
    req(type(d["sdk_exact"]) is bool and d["sdk_exact"]==(d["abi_match"] and d["loader"]["sha256"]==SDK_LOADER and d["upscaler"]["sha256"]==SDK_PROVIDER))
    if d["installation"]=="unavailable":req(d==empty())
    return d
