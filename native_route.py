"""Read-only native-route evidence; no injection, memory access, paths or hashes exported.
Only same-user Witcher processes whose executable mapping belongs to the discovered
Steam installation are eligible. A loaded module is not proof of dispatch/version.
"""
import os,stat
from pathlib import Path
from adapter_discovery import inspect_witcher
MAX_MAP=8*1024*1024
MODULES={
    "ffx_fsr2_api_x64.dll":"fsr2_api",
    "ffx_fsr2_api_dx12_x64.dll":"fsr2_dx12",
    "ffx_fsr2_api_vk_x64.dll":"fsr2_vk",
    "amd_fidelityfx_dx12.dll":"ffx_dx12",
    "amd_fidelityfx_loader_dx12.dll":"ffx_loader_dx12",
    "amd_fidelityfx_loader_vk.dll":"ffx_loader_vk",
    "amd_fidelityfx_vk.dll":"ffx_vk",
    "amd_fidelityfx_upscaler_dx12.dll":"ffx_upscaler_dx12",
    "amd_fidelityfx_upscaler_vk.dll":"ffx_upscaler_vk",
    "optiscaler.dll":"optiscaler"
}
def file_identity(path):
    try:
        s=path.stat()
        if path.is_symlink() or not stat.S_ISREG(s.st_mode):return None
        return (os.major(s.st_dev),os.minor(s.st_dev),s.st_ino)
    except OSError:return None
def parse_maps(raw,folders,identities=None):
    if type(raw) is not bytes or len(raw)>MAX_MAP:return None
    # Paths are compared locally only; never included in the output.
    paths=set();mapped_ids=set()
    for line in raw.decode("utf-8","replace").splitlines():
        p=line.split(None,5)
        if len(p)==6 and p[5].startswith("/") and not p[5].endswith(" (deleted)"):
            paths.add(p[5])
            try:
                major,minor=(int(v,16) for v in p[3].split(":"))
                inode=int(p[4])
                if inode>0:mapped_ids.add((major,minor,inode))
            except (ValueError,TypeError):continue
    matched=[]
    for mode,folder in folders:
        if identities is None:
            if str(folder/"witcher3.exe") not in paths:continue
        elif identities.get(folder/"witcher3.exe") not in mapped_ids:continue
        matched.append((mode,folder))
    if len(matched)!=1:return None
    mode,folder=matched[0]
    modules=set()
    for p in paths:
        path=Path(p)
        if path.parent==folder and path.name.lower() in MODULES:
            modules.add(MODULES[path.name.lower()])
    if identities is not None:
        modules={label for name,label in MODULES.items() if identities.get(folder/name) in mapped_ids}
    return {"state":"mapped_game","api":mode.lower(),"modules":sorted(modules)}
def process_candidate(comm,cmdline):
    # Proton/Wine may rename the process or its main thread; never rely solely on comm.
    if comm.strip().lower()==b"witcher3.exe":return True
    for part in cmdline.split(b"\0"):
        name=part.replace(b"\\",b"/").rsplit(b"/",1)[-1].lower()
        if name==b"witcher3.exe":return True
    return False
def probe(home,proc=Path("/proc"),uid=None,on_match=None):
    uid=os.geteuid() if uid is None else uid
    fallback={"state":"unavailable","api":"unknown","modules":[]}
    try:
        info=inspect_witcher(home,include_paths=True)
        if info["state"]!="found":return fallback
        folders=[(t["mode"],Path(t["folder"])) for t in info["targets"]]
        identities={p:file_identity(p) for _,folder in folders for p in (folder/"witcher3.exe",*(folder/n for n in MODULES))}
        found=[];denied=False
        for i,p in enumerate(proc.iterdir()):
            if i>=8192:return fallback
            if not p.name.isdigit():continue
            try:
                if p.stat().st_uid!=uid:continue
                with (p/"comm").open("rb") as f:comm=f.read(64)
                with (p/"cmdline").open("rb") as f:cmdline=f.read(32769)
                if len(cmdline)>32768 or not process_candidate(comm,cmdline):continue
                with (p/"maps").open("rb") as f:raw=f.read(MAX_MAP+1)
                result=parse_maps(raw,folders,identities)
                if result:found.append((result,p,raw))
            except PermissionError:denied=True
            except (OSError,ValueError):continue
        if len(found)==1:
            result,p,raw=found[0]
            if on_match is not None:
                try:on_match(p,raw,uid)
                except (OSError,ValueError,TypeError):pass
            return result
        if len(found)>1:return {"state":"ambiguous","api":"unknown","modules":[]}
        return {"state":"unavailable" if denied else "not_observed","api":"unknown","modules":[]}
    except (OSError,ValueError,TypeError,KeyError):return fallback

def evidence(home,uid,on_match=None):
    # File evidence is independent from process mapping. Exactly one DX12 install.
    from native_abi import preflight
    route=probe(home,uid=uid,on_match=on_match)
    info=inspect_witcher(home,include_paths=True)
    targets=[t for t in info.get("targets",[]) if t["mode"]=="DX12"]
    abi=preflight(Path(targets[0]["folder"])) if info["state"]=="found" and len(targets)==1 else {"loader_import":"unknown","loader_exports":"unknown","dispatch_verified":False,"imported_symbols":[],"exported_symbols":[]}
    return route,abi
