"""Read-only extended interface catalog. No shader extraction or binary loading.

Names are a bounded allowlist of public API entry points and known game paths.
COM methods, engine semantics, and dynamic API use cannot be proved by PE tables.
"""
import os,stat,struct,re
from pathlib import Path
from adapter_discovery import inspect_witcher
from native_abi import inspect_file,MAX_TABLE,InvalidPE
from render_inventory import fixed_name_map
API={
"ffx":("ffxCreateContext","ffxDestroyContext","ffxConfigure","ffxQuery","ffxDispatch"),
"fsr2":("ffxFsr2ContextCreate","ffxFsr2ContextDispatch","ffxFsr2ContextDestroy"),
"xess":("xessD3D12CreateContext","xessD3D12Init","xessD3D12Execute","xessGetVersion","xessGetInputResolution","xessD3D12GetResourcesToDump","xessDestroyContext"),
"xefg":("xefgSwapChainD3D12CreateContext","xefgSwapChainD3D12InitFromSwapChain","xefgSwapChainD3D12TagFrameResource","xefgSwapChainTagFrameConstants","xefgSwapChainGetLastPresentStatus","xefgSwapChainDestroy"),
"streamline":("slInit","slShutdown","slSetConstants","slSetTag","slSetTagForFrame","slEvaluateFeature","slGetFeatureFunction","slIsFeatureSupported","slSetD3DDevice","slGetNativeInterface","slUpgradeInterface"),
"ngx":("NVSDK_NGX_D3D12_Init","NVSDK_NGX_D3D12_Init_Ext","NVSDK_NGX_D3D12_CreateFeature","NVSDK_NGX_D3D12_EvaluateFeature","NVSDK_NGX_D3D12_GetCapabilityParameters","NVSDK_NGX_D3D12_ReleaseFeature"),
"d3d":("D3D12CreateDevice","D3D12GetInterface","D3D12GetDebugInterface","D3D12SerializeRootSignature","D3D12SerializeVersionedRootSignature","D3D11CreateDevice","D3D11CreateDeviceAndSwapChain"),
"dxgi":("CreateDXGIFactory","CreateDXGIFactory1","CreateDXGIFactory2","DXGIGetDebugInterface1"),
"shader":("DxcCreateInstance","DxcCreateInstance2","D3DCompile","D3DReflect","D3DDisassemble"),
"vulkan":("vkGetInstanceProcAddr","vkGetDeviceProcAddr","vkCreateInstance","vkCreateDevice","vkQueueSubmit","vkQueueSubmit2","vkQueuePresentKHR","vkCmdWriteTimestamp","vkCmdWriteTimestamp2","vkGetQueryPoolResults","vkGetPhysicalDeviceProperties2","vkGetPhysicalDeviceFeatures2","vkEnumerateDeviceExtensionProperties"),
"ags":("agsInitialize","agsDeInitialize","agsDriverExtensionsDX12_CreateDevice","agsDriverExtensionsDX12_DestroyDevice"),
"dynamic":("LoadLibraryA","LoadLibraryW","LoadLibraryExA","LoadLibraryExW","GetProcAddress")
}
SYMBOLS=frozenset(s for group in API.values() for s in group)
LIBRARIES=frozenset(("kernel32.dll","kernelbase.dll","d3d12.dll","d3d12core.dll","d3d11.dll","dxgi.dll","dxcompiler.dll","d3dcompiler_47.dll","dxil.dll","vulkan-1.dll","nvapi64.dll","libxess.dll","libxess_fg.dll","libxell.dll","xefx.dll","xefx_loader.dll","sl.interposer.dll","sl.common.dll","sl.dlss.dll","sl.dlss_d.dll","sl.dlss_g.dll","sl.reflex.dll","nvngx_dlss.dll","nvngx_dlssd.dll","nvngx_dlssg.dll","amd_ags_x64.dll","amd_fidelityfx_loader_dx12.dll","amd_fidelityfx_upscaler_dx12.dll","amd_fidelityfx_framegeneration_dx12.dll","amd_fidelityfx_dx12.dll","ffx_fsr2_api_dx12_x64.dll","ffx_fsr2_api_x64.dll"))
# Explicit game-relative candidates; no recursive walk through user or save folders.
ASSETS={
"engine_ini":"bin/config/base/engine.ini",
"render_base":"bin/config/base/rendering.ini",
"render_pc":"bin/config/platform/pc/rendering.ini",
"graphics_matrix":"bin/config/r4game/user_config_matrix/pc/rendering.xml",
"dx12_matrix":"bin/config/r4game/user_config_matrix/pc/dx12filelist.txt",
"shader_cache_dx12":"content/content0/shaderDx12_0.cachecutted",
"shader_cache_legacy":"content/content1/shaderdx12.cache",
"shader_sources":"bin/shaders",
"shader_include":"bin/shaders/include",
"rt_shader_dir":"bin/shaders/rt/dx12",
"redscripts_ini":"bin/redscripts.ini"
}
DIR_ASSETS={"shader_sources","shader_include","rt_shader_dir"}
SENSORS={
"gpu_busy":"gpu_busy_percent","memory_busy":"mem_busy_percent",
"gpu_metrics_header":"gpu_metrics","gpu_clock":"pp_dpm_sclk","memory_clock":"pp_dpm_mclk",
"vram_total":"mem_info_vram_total","vram_used":"mem_info_vram_used",
"vram_visible_total":"mem_info_vis_vram_total","vram_visible_used":"mem_info_vis_vram_used",
"gtt_total":"mem_info_gtt_total","gtt_used":"mem_info_gtt_used",
"pcie_bandwidth":"pcie_bw","pcie_replay":"pcie_replay_count"}
PMUS=("amdgpu","cpu","power","amd_df","amd_l3","amd_ibs_fetch","amd_ibs_op","ibs_fetch","ibs_op")
def require(ok):
    if not ok:raise ValueError("invalid interface catalog")
def selected_imports(pe,delay=False):
    r,n=pe.directory(13 if delay else 1)
    if not r and not n:return []
    stride=32 if delay else 20
    if not r or n<stride or n>MAX_TABLE*stride:raise InvalidPE("table")
    out=[];budget=8192
    for i in range(n//stride):
        row=struct.unpack("<"+("8I" if delay else "5I"),pe.at(r+i*stride,stride))
        if not any(row):return sorted(out,key=lambda x:x["library"])
        if delay and row[0]!=1:raise InvalidPE("delay")
        library=pe.name(row[1] if delay else row[3]).lower()
        if library not in LIBRARIES:continue
        table=row[4] if delay else row[0] or row[4]
        if not table:raise InvalidPE("thunk")
        selected=set();ordinal=0
        for j in range(MAX_TABLE):
            budget-=1
            if budget<0:raise InvalidPE("budget")
            v=struct.unpack("<Q",pe.at(table+j*8,8))[0]
            if not v:break
            if v&(1<<63):ordinal+=1;continue
            if v>0xffffffff-2:raise InvalidPE("thunk")
            name=pe.name(v+2)
            if name in SYMBOLS:selected.add(name)
        else:raise InvalidPE("limit")
        # No raw ordinal values or arbitrary function names.
        out.append({"library":library,"symbols":sorted(selected),"ordinal_count":ordinal})
    raise InvalidPE("terminator")
def assets(root):
    result=[]
    for label,rel in ASSETS.items():
        p=root/rel
        try:
            if p.resolve()!=p or not (p.is_dir() if label in DIR_ASSETS else p.is_file()):continue
            result.append(label)
        except (OSError,RuntimeError):continue
    return sorted(result)
def read_small(p,n=64):
    try:
        with p.open("rb") as f:v=f.read(n+1)
        return v if len(v)<=n else None
    except OSError:return None
def driver(root=Path("/")):
    root=Path(root);base=root/"sys/class/drm";cards=[]
    try:
        for i,p in enumerate(base.iterdir()):
            if i>=128:break
            if re.fullmatch(r"card\d+",p.name) and read_small(p/"device/vendor")==b"0x1002\n":cards.append(p/"device")
    except OSError:pass
    pmus=[]
    for k in PMUS:
        if (root/"sys/bus/event_source/devices"/k/"type").is_file():pmus.append(k)
    result={"amd_device":"unique" if len(cards)==1 else "ambiguous" if cards else "unavailable","endpoints":[],"memory_busy_pct":None,"gpu_metrics_revision":None,"pmu_candidates":sorted(pmus)}
    if len(cards)!=1:return result
    p=cards[0]
    for label,rel in SENSORS.items():
        if (p/rel).is_file():result["endpoints"].append(label)
    result["endpoints"].sort()
    raw=read_small(p/"mem_busy_percent")
    try:
        if raw is not None and 0<=int(raw)<=100:result["memory_busy_pct"]=int(raw)
    except ValueError:pass
    # Public common metrics header only: structure_size, format/content rev.
    try:
        with (p/"gpu_metrics").open("rb") as f:raw=f.read(4)
        if len(raw)==4:
            size,fmt,rev=struct.unpack("<HBB",raw)
            if 4<=size<=65535 and 0<fmt<=32:result["gpu_metrics_revision"]=[fmt,rev]
    except OSError:pass
    return result
def scan(home,root=Path("/")):
    result={"installation":"unknown","assets":[],"entry_points":[],"driver":driver(root)}
    info=inspect_witcher(home,include_paths=True)
    targets=[t for t in info.get("targets",[]) if t.get("mode")=="DX12"]
    if info.get("state")!="found" or len(targets)!=1:return result
    folder=Path(targets[0]["folder"])
    try:paths=fixed_name_map(folder)
    except (OSError,ValueError):return result
    result["installation"]="dx12_found";result["assets"]=assets(folder.parent.parent)
    for name,p in sorted(paths.items()):
        if name!="witcher3.exe" and name.rsplit("/",1)[-1] not in LIBRARIES:continue
        row={"file":name,"imports_status":"unavailable","exports_status":"unavailable","direct":[],"delay":[],"exports":[]}
        try:
            row["direct"],row["delay"]=inspect_file(p,lambda pe:(selected_imports(pe),selected_imports(pe,True)))
            # Duplicate library descriptors are not silently merged.
            for k in ("direct","delay"):
                if len({v["library"] for v in row[k]})!=len(row[k]):raise InvalidPE("duplicate")
            row["imports_status"]="read"
        except (OSError,ValueError,TypeError,struct.error):row["direct"]=[];row["delay"]=[]
        if name!="witcher3.exe":
            try:
                row["exports"]=sorted(inspect_file(p,lambda pe:pe.named_exports())&SYMBOLS)
                row["exports_status"]="read"
            except (OSError,ValueError,TypeError,struct.error):pass
        result["entry_points"].append(row)
    return canonical(result)
def canonical(d):
    from render_inventory import FILES
    require(type(d) is dict and set(d)=={"installation","assets","entry_points","driver"})
    require(d["installation"] in ("unknown","dx12_found"))
    def enums(v,allowed):
        require(type(v) is list and all(type(x) is str and x in allowed for x in v) and v==sorted(set(v)))
    enums(d["assets"],ASSETS)
    require(type(d["entry_points"]) is list and len(d["entry_points"])<=len(FILES))
    names=[]
    for r in d["entry_points"]:
        require(type(r) is dict and set(r)=={"file","imports_status","exports_status","direct","delay","exports"})
        require(r["file"] in FILES);names.append(r["file"])
        for k in ("imports_status","exports_status"):require(r[k] in ("read","unavailable"))
        for k in ("direct","delay"):
            require(type(r[k]) is list and len(r[k])<=len(LIBRARIES))
            libs=[]
            for e in r[k]:
                require(type(e) is dict and set(e)=={"library","symbols","ordinal_count"} and e["library"] in LIBRARIES)
                libs.append(e["library"]);enums(e["symbols"],SYMBOLS)
                require(type(e["ordinal_count"]) is int and 0<=e["ordinal_count"]<=MAX_TABLE)
            require(libs==sorted(set(libs)))
        enums(r["exports"],SYMBOLS)
        if r["imports_status"]=="unavailable":require(not r["direct"] and not r["delay"])
        if r["exports_status"]=="unavailable":require(not r["exports"])
    require(names==sorted(set(names)))
    if d["installation"]=="unknown":require(not names and not d["assets"])
    v=d["driver"];require(type(v) is dict and set(v)=={"amd_device","endpoints","memory_busy_pct","gpu_metrics_revision","pmu_candidates"})
    require(v["amd_device"] in ("unique","ambiguous","unavailable"));enums(v["endpoints"],SENSORS);enums(v["pmu_candidates"],PMUS)
    n=v["memory_busy_pct"];require(n is None or type(n) is int and 0<=n<=100)
    rev=v["gpu_metrics_revision"];require(rev is None or type(rev) is list and len(rev)==2 and type(rev[0]) is int and 1<=rev[0]<=32 and type(rev[1]) is int and 0<=rev[1]<=255)
    if v["amd_device"]!="unique":require(not v["endpoints"] and n is None and rev is None)
    return d
