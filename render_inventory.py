"""Read-only graphics interface inventory for a verified Witcher install.

Fixed relative filenames, selected PE import tables, no binary loading or shader
inspection. Runtime names are candidates, not proof of API use. No paths, PIDs,
addresses, client identifiers, raw counters outside the allowlist or file bytes.
"""
import os,re,stat,struct,time
from pathlib import Path
from native_abi import inspect_file
from adapter_discovery import inspect_witcher
# Names corroborated by the Steam binary depot, plus API/runtime candidates.
FILES=tuple(sorted({
"witcher3.exe","amd_fidelityfx_loader_dx12.dll","amd_fidelityfx_upscaler_dx12.dll",
"amd_fidelityfx_framegeneration_dx12.dll","amd_fidelityfx_dx12.dll","ffx_fsr2_api_dx12_x64.dll",
"ffx_fsr2_api_x64.dll","libxess.dll","libxess_fg.dll","igxess.dll","libxell.dll",
"xefx.dll","xefx_loader.dll","sl.interposer.dll","sl.common.dll","sl.dlss.dll",
"sl.dlss_d.dll","sl.dlss_g.dll","sl.reflex.dll","sl.pcl.dll","nvngx_dlss.dll",
"nvngx_dlssd.dll","nvngx_dlssg.dll","nvperf_grfx_host.dll","amd_ags_x64.dll",
"gfsdk_ssao_d3d12.win64.dll","d3d12.dll","d3d12_0/d3d12core.dll","dxgi.dll",
"d3d11.dll","dxcompiler.dll","dxil.dll","d3dcompiler_47.dll","optiscaler.dll"}))
IMPORTS=frozenset(FILES)|{"vulkan-1.dll","d3d12core.dll","nvapi64.dll","kernel32.dll"}
PE_SOURCES=frozenset(("witcher3.exe","amd_fidelityfx_loader_dx12.dll","amd_fidelityfx_upscaler_dx12.dll",
"amd_fidelityfx_framegeneration_dx12.dll","sl.interposer.dll","sl.common.dll",
"libxess.dll","libxess_fg.dll","gfsdk_ssao_d3d12.win64.dll","amd_ags_x64.dll"))
RUNTIME=frozenset(n.rsplit("/",1)[-1] for n in FILES)|{"vulkan-1.dll","libvulkan.so.1",
"libvulkan_radeon.so","winevulkan.dll","winevulkan.so","d3d12core.dll","nvapi64.dll","dxvk.dll","vkd3d-proton.dll"}
ENGINES=("gfx","compute","dma","enc","dec","jpeg","vcn","vpe")
REGIONS=("vram","gtt","cpu")
MAX_FDS=4096
MAX_FDINFO=16384
def require(ok):
    if not ok:raise ValueError("invalid render inventory")
def bounded_entries(folder):
    entries={}
    for i,p in enumerate(folder.iterdir()):
        if i>=4096:raise ValueError("directory limit")
        entries.setdefault(p.name.lower(),[]).append(p)
    return entries
def fixed_name_map(folder):
    # Case-insensitive Windows names, no recursive traversal, no symlinks.
    out={};entries=bounded_entries(folder);subdirs={}
    for rel in FILES:
        parts=rel.split("/")
        parent_entries=entries
        if len(parts)==2:
            key=parts[0];matches=entries.get(key,[])
            if len(matches)!=1 or matches[0].is_symlink() or not matches[0].is_dir():continue
            if key not in subdirs:subdirs[key]=bounded_entries(matches[0])
            parent_entries=subdirs[key]
        matches=parent_entries.get(parts[-1],[])
        if len(matches)==1:
            p=matches[0]
            try:
                if not p.is_symlink() and stat.S_ISREG(p.stat().st_mode):out[rel]=p
            except OSError:continue
    return out
def static_inventory(home):
    info=inspect_witcher(home,include_paths=True)
    targets=[t for t in info.get("targets",[]) if t.get("mode")=="DX12"]
    result={"installation":"unknown","files":[],"imports":[]}
    if info.get("state")!="found" or len(targets)!=1:return result
    try:paths=fixed_name_map(Path(targets[0]["folder"]))
    except (OSError,ValueError):return result
    result["installation"]="dx12_found";result["files"]=sorted(paths)
    for name in sorted(PE_SOURCES&paths.keys()):
        try:
            direct,delay=inspect_file(paths[name],lambda p:(p.imported_libraries(),p.imported_libraries(True)))
            result["imports"].append({"file":name,"status":"read","direct":sorted(direct&IMPORTS),"delay":sorted(delay&IMPORTS)})
        except (OSError,ValueError,TypeError,struct.error):
            result["imports"].append({"file":name,"status":"unavailable","direct":[],"delay":[]})
    return result
def runtime_names(raw):
    names=set()
    for line in raw.decode("utf-8","replace").splitlines():
        p=line.split(None,5)
        if len(p)==6 and p[5].startswith("/") and not p[5].endswith(" (deleted)"):
            name=p[5].rsplit("/",1)[-1].lower()
            if name in RUNTIME:names.add(name)
    return sorted(names)
def parse_fdinfo(raw):
    # Linux DRM usage-stats ABI. Reject duplicate fields and unknown units.
    if type(raw) is not bytes or len(raw)>MAX_FDINFO:return None
    d={}
    for line in raw.decode("ascii","replace").splitlines():
        key,sep,val=line.partition(":")
        if not sep or not key.startswith("drm-"):continue
        if key in d:return None
        d[key]=val.strip()
    if d.get("drm-driver")!="amdgpu":return None
    client=d.get("drm-client-id","");device=d.get("drm-pdev","")
    if not re.fullmatch(r"[0-9]{1,20}",client) or not re.fullmatch(r"[a-fA-F0-9]{4}:[a-fA-F0-9]{2}:[a-fA-F0-9]{2}\.[0-7]",device):return None
    def quantity(key,units):
        m=re.fullmatch(r"([0-9]{1,20})\s+([A-Za-z]+)",d.get(key,""))
        if not m or m[2] not in units:return None
        n=int(m[1])*units[m[2]]
        return n if n<=2**63-1 else None
    engines={}
    for k in ENGINES:
        n=quantity("drm-engine-"+k,{"ns":1})
        if n is not None:engines[k]=n
    memory={}
    for region in REGIONS:
        for kind in ("total","resident","shared","active"):
            n=quantity("drm-"+kind+"-"+region,{"KiB":1,"MiB":1024})
            if n is None and kind=="resident" and "drm-resident-"+region not in d:
                n=quantity("drm-memory-"+region,{"KiB":1,"MiB":1024})
            if n is not None:memory[kind+"_"+region]=n
    return (device.lower(),int(client)),{"engine_ns":engines,"memory_kib":memory}
def process_start(p):
    # Field 22, after the last ')' of the process comm field.
    try:
        with (p/"stat").open("rb") as f:raw=f.read(4097)
        if len(raw)>4096:return None
        return int(raw.rsplit(b")",1)[1].split()[19])
    except (OSError,ValueError,IndexError):return None
def process_counters(p,uid):
    start=process_start(p)
    if start is None:return None
    try:
        if p.stat().st_uid!=uid:return None
        clients={}
        for i,entry in enumerate((p/"fdinfo").iterdir()):
            if i>=MAX_FDS:return None
            if not entry.name.isdigit():continue
            try:
                with entry.open("rb") as f:raw=f.read(MAX_FDINFO+1)
            except FileNotFoundError:continue
            except OSError:return None
            row=parse_fdinfo(raw)
            if row:
                key,value=row
                # Duplicate FD references to the same DRM client must not add
                # the counters again. Use the latest monotonic values.
                clients[key]=value
                if len(clients)>8:return None
        if process_start(p)!=start or p.stat().st_uid!=uid:return None
        return (p.name,start),clients
    except OSError:return None
class Profiler:
    def __init__(self):
        self.previous=None
    def capture(self,p,raw,uid):
        now=time.monotonic_ns();current=process_counters(p,uid)
        result={"runtime_candidates":runtime_names(raw),"drm":{"status":"unavailable","clients":0,"engine_keys":[],"memory_max_kib":{},"interval_ms":None,"engine_busy_ms":{}}}
        if current is None or not current[1]:
            self.previous=None;return result
        identity,clients=current
        # Max per client is NOT total process allocation; clients can share buffers.
        mem={}
        engines=set()
        for row in clients.values():
            engines.update(row["engine_ns"])
            for k,v in row["memory_kib"].items():mem[k]=max(mem.get(k,0),v)
        drm={"status":"observed","clients":len(clients),"engine_keys":sorted(engines),"memory_max_kib":mem,"interval_ms":None,"engine_busy_ms":{}}
        prev=self.previous
        if prev and prev[0]==identity and set(prev[2])==set(clients) and 0<now-prev[1]<=3600*10**9:
            sums={};coverage={}
            for key in engines:
                # A client without a reported engine counter is not a zero.
                # Preserve the count of eligible contributors, and never
                # bridge a reset/disappearance or a counter that became visible.
                deltas=[]
                for c in clients:
                    before=prev[2][c]["engine_ns"].get(key)
                    after=clients[c]["engine_ns"].get(key)
                    if before is not None and after is not None and after>=before:
                        deltas.append(after-before)
                if deltas:
                    sums[key]=round(sum(deltas)/1e6,3)
                    coverage[key]=len(deltas)
            if sums and round((now-prev[1])/1e6,3)>0:
                drm["interval_ms"]=round((now-prev[1])/1e6,3);drm["engine_busy_ms"]=sums
                drm["engine_contributors"]=coverage
        self.previous=(identity,now,clients)
        result["drm"]=drm;return result
def canonical(data):
    require(type(data) is dict and set(data)=={"installation","files","imports","runtime_samples"})
    require(data["installation"] in ("unknown","dx12_found"))
    def enumlist(v,allowed):
        require(type(v) is list and all(type(x) is str and x in allowed for x in v) and v==sorted(set(v)))
    enumlist(data["files"],FILES)
    require(type(data["imports"]) is list and len(data["imports"])<=len(PE_SOURCES))
    names=[]
    for row in data["imports"]:
        require(type(row) is dict and set(row)=={"file","status","direct","delay"} and row["file"] in PE_SOURCES and row["file"] in data["files"] and row["status"] in ("read","unavailable"))
        names.append(row["file"])
        for k in ("direct","delay"):enumlist(row[k],IMPORTS)
        if row["status"]=="unavailable":require(not row["direct"] and not row["delay"])
    require(names==sorted(set(names)))
    if data["installation"]=="unknown":require(not data["files"] and not data["imports"])
    require(type(data["runtime_samples"]) is list and len(data["runtime_samples"])<=5)
    for row in data["runtime_samples"]:
        require(type(row) is dict and set(row)=={"runtime_candidates","drm"})
        enumlist(row["runtime_candidates"],RUNTIME)
        d=row["drm"];require(type(d) is dict and set(d)==({"status","clients","engine_keys","memory_max_kib","interval_ms","engine_busy_ms"}|({"engine_contributors"} if "engine_contributors" in d else set())))
        require(d["status"] in ("observed","unavailable") and type(d["clients"]) is int and 0<=d["clients"]<=8)
        enumlist(d["engine_keys"],ENGINES)
        require(type(d["memory_max_kib"]) is dict and set(d["memory_max_kib"])<={k+"_"+r for k in ("total","resident","shared","active") for r in REGIONS})
        require(all(type(v) is int and 0<=v<=2**63-1 for v in d["memory_max_kib"].values()))
        require(type(d["engine_busy_ms"]) is dict and set(d["engine_busy_ms"])<=set(d["engine_keys"]))
        require(all(type(v) in (float,int) and 0<=v<=8*2**63/1e6 for v in d["engine_busy_ms"].values()))
        require((d["interval_ms"] is None and not d["engine_busy_ms"]) or (type(d["interval_ms"]) in (int,float) and 0<d["interval_ms"]<=3600000 and bool(d["engine_busy_ms"])))
        if "engine_contributors" in d:
            c=d["engine_contributors"]
            require(type(c) is dict and set(c)==set(d["engine_busy_ms"]) and all(type(v) is int and 1<=v<=d["clients"] for v in c.values()))
        require((d["status"]=="observed")==bool(d["clients"]))
        if not d["clients"]:require(not d["engine_keys"] and not d["memory_max_kib"] and d["interval_ms"] is None)
    return data
