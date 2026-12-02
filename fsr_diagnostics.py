"""Bounded, allowlisted diagnosis of the pinned FSR subprocess. No raw log upload."""
import re
from pathlib import Path
MODES=("same-off","same-on","on","bypass")
STAGES={"launch","adapter","sdk_query","context","dispatch","frame","complete"}
SIGNALS={"wine_loader","wine_dll","wine_exception","vulkan_init","vkd3d_init","sdk_loader","sdk_exports","sdk_context","sdk_dispatch","shader_compile","fixture_input","gpu_fence","gpu_device","host_slot","proton_runtime","missing_runtime","no_marker"}
PATTERNS=(
 ("sdk_loader",rb"official loader could not be loaded|DLL search policy|SDK directory"),
 ("sdk_exports",rb"official API exports missing"),
 ("sdk_context",rb"actual FSR context creation rejected|provider identity mismatch"),
 ("sdk_dispatch",rb"actual SDK dispatch rejected|bypass FSR dispatch failed"),
 ("host_slot",rb"host slot denied|host receipt rejected|history not retired|host slot retirement failed"),
 ("gpu_fence",rb"(?m)^timeout\r?$|consumer retirement failed"),
 ("gpu_device",rb"no AMD hardware adapter|DXGI_ERROR_DEVICE_REMOVED|DXGI_ERROR_DEVICE_HUNG"),
 ("fixture_input",rb"(?m)^(file size|read|save|valid FFX descriptor denied|half fixture not exactly representable)\r?$"),
 ("wine_dll",rb"err:module:import_dll|c0000135|Library .* not found"),
 ("wine_exception",rb"Unhandled exception|unhandled page fault|c0000005"),
 ("wine_loader",rb"wine: could not load|wine: failed to open|wine: cannot find"),
 ("vulkan_init",rb"VK_ERROR_INCOMPATIBLE_DRIVER|VK_ERROR_INITIALIZATION_FAILED|Failed to create Vulkan instance|no Vulkan devices|Failed to create instance|Failed to enumerate physical devices"),
 ("vkd3d_init",rb"Failed to create.*[Dd]3[Dd]12|vkd3d.*[Ff]ailed to initialize"),
 ("shader_compile",rb"error X[0-9]{4}|D3DCompile.*failed"),
 ("proton_runtime",rb"pressure-vessel.*[Ee]rror|Proton:.*[Ee]rror|Traceback.*proton"),
 ("missing_runtime",rb"No such file or directory|Permission denied|STEAM_COMPAT_DATA_PATH.*not set"),
)
def sample(path):
    if not path.is_file() or path.is_symlink():return b""
    with path.open("rb") as f:
        first=f.read(131072)
        if path.stat().st_size<=131072:return first
        f.seek(max(131072,path.stat().st_size-131072))
        return first+b"\n"+f.read(131072)
def diagnose(out,raw,outer_rc,proton_kind):
    d={"proton":proton_kind,"outer_exit":outer_rc,"completed_modes":sum(m in raw.get("modes",{}) for m in MODES)}
    for mode in MODES:
        log=out/(mode+".log")
        if not log.is_file() or mode in raw.get("modes",{}):continue
        s=sample(log);d["mode"]=mode;d["stage"]="launch"
        # Explicit markers only. Report latest completed stage, not assumed cause.
        a=re.findall(rb"(?m)^adapter_vendor=(\d+) adapter_device=(\d+) physical_amd_requested=1\r?$",s)
        if a:
            v,dev=map(int,a[-1])
            if v==4098 and 0<dev<=65535:d["adapter"]=[v,dev,1];d["stage"]="adapter"
        for key,marker,stage in (("query_rc",b"version_query_rc=","sdk_query"),("create_rc",b"create_rc=","context"),("dispatch_rc",b"direct_fsr_dispatch_rc=","dispatch")):
            matches=re.findall(rb"(?m)^"+marker+rb"(\d{1,10})(?:\s|$)",s)
            if matches and int(matches[-1])<=4294967295:d[key]=int(matches[-1]);d["stage"]=stage
        frames=re.findall(rb"(?m)^(?:same_list_fsr=1 frame=|sequence_frame=|bypass_frame=)([0-5])(?:\s|$)",s)
        if frames:d["frames_seen"]=len(set(frames));d["stage"]="frame"
        if b"sequence_contexts=1 completed_frames=6" in s:d["stage"]="complete"
        ce=re.findall(rb"(?m)^probe_child_create_error=(\\d{1,10})\\r?$",s)
        if ce and int(ce[-1])<=4294967295:d["child_create_error"]=int(ce[-1])
        h=re.findall(rb"D3D12 HRESULT (\d{1,10})(?:\s|$)",s)
        if h and int(h[-1])<=4294967295:d["hresult"]=int(h[-1])
        d["signals"]=[name for name,pattern in PATTERNS if re.search(pattern,s,re.I|re.S)]
        if not d["signals"]:d["signals"]=["no_marker"]
        break
    if "stage" not in d:
        d["stage"]="launch"
        # Python/Proton launch failures may occur before a mode log exists.
        s=sample(out.parent/"run.log")
        d["signals"]=[name for name,pattern in PATTERNS if re.search(pattern,s,re.I|re.S)] or ["no_marker"]
    return d

def canonical_diagnostic(d):
    if not isinstance(d,dict):raise ValueError("diagnostic")
    out={}
    for k,values in (("proton",{"ge_10_32","experimental","proton_10","unknown"}),("mode",set(MODES)),("stage",STAGES)):
        if k in d:
            if d[k] not in values:raise ValueError(k)
            out[k]=d[k]
    for k,lo,hi in (("outer_exit",-2147483648,4294967295),("child_exit",0,4294967295),("child_create_error",0,4294967295),("completed_modes",0,4),("frames_seen",0,6),("query_rc",0,4294967295),("create_rc",0,4294967295),("dispatch_rc",0,4294967295),("hresult",0,4294967295)):
        if k in d:
            if type(d[k]) is not int or not lo<=d[k]<=hi:raise ValueError(k)
            out[k]=d[k]
    if "adapter" in d:
        a=d["adapter"]
        if not isinstance(a,list) or len(a)!=3 or any(type(x) is not int for x in a) or a[0]!=4098 or a[2]!=1 or not 0<a[1]<=65535:raise ValueError("adapter")
        out["adapter"]=a
    if "signals" in d:
        a=d["signals"]
        if not isinstance(a,list) or len(a)>len(SIGNALS) or any(x not in SIGNALS for x in a) or len(set(a))!=len(a):raise ValueError("signals")
        out["signals"]=a
    return out
