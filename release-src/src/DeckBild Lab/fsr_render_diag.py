"""Allowlist-only operation evidence for independent full-render attempts."""
import re
MODES=("bypass","same-off","same-on","on")
REVISION="precompiled-dxbc-v1"
STAGES={"create_device","create_context","reset_list","upload_color","upload_depth","upload_motion","history","descriptor_validation","model_resources","bypass_resources","serialize_root","create_root","create_pso","pack_dispatch","cnn_dispatch","texture_format","output_resources","compose_dispatch","fsr_dispatch","submit_wait","readback","destroy_context"}
SHADERS={"pack","cnn","compose","read"}
PROFILES={"sm51","sm50"}
OPS={"CreateDXGIFactory1","D3D12CreateDevice","CreateCommandQueue","CreateCommandAllocator","CreateCommandList","CreateFence","CreateDescriptorHeap","CreateCommittedResource","Map","D3D12SerializeRootSignature","CreateRootSignature","CreateComputePipelineState","Close","Reset","Signal","SetEventOnCompletion","GetDeviceRemovedReason","CheckFeatureSupport","GetDesc","GetDesc1","GetMessage"}
REASONS={"passed","process_failed","timeout","device_lost","missing_revision","missing_sequence","missing_adapter","wrong_adapter","missing_provider","missing_owner","missing_dispatch","adapter_changed","output_size","output_values","output_missing","unexpected_weights","invalid_result"}
def evidence(mode,raw,launch_exit,child_exit,reason):
    out={"mode":mode,"reason":reason}
    if type(launch_exit) is int:out["launch_exit"]=launch_exit
    if type(child_exit) is int:out["child_exit"]=child_exit
    for key,pattern,allowed in (("stage",rb"(?m)^fixture_stage=([a-z_]+)\r?$",STAGES),("shader",rb"(?m)^fixture_shader=([a-z]+)\r?$",SHADERS)):
        matches=re.findall(pattern,raw)
        if matches and matches[-1].decode() in allowed:out[key]=matches[-1].decode()
    match=re.findall(rb"(?m)^fixture_fail_line=(\d{1,5}) expression=([^\r\n]{1,512})\r?$",raw)
    if match:
        out["line"]=int(match[-1][0])
        expr=match[-1][1].decode("ascii","ignore")
        for op in sorted(OPS,key=len,reverse=True):
            if re.search(r"\b"+op+r"\s*\(",expr):out["operation"]=op;break
        if "operation" not in out and out.get("stage")=="create_pso":out["operation"]="CreateComputePipelineState"
    for key,pattern in (("hresult",rb"D3D12 HRESULT (\d{1,10})(?:\s|$)"),("frame",rb"(?m)^fixture_frame_begin=([0-5])\r?$")):
        m=re.findall(pattern,raw)
        if m and int(m[-1])<=4294967295:out[key]=int(m[-1])
    # Record the last observed result per shader/profile. Never upload arbitrary text.
    pso={}
    for m in re.finditer(rb"(?m)^fixture_shader=([a-z]+)\r?$|^fixture_pso_profile=(sm51|sm50) hr=(\d{1,10})\r?$",raw):
        if m.group(1):shader=m.group(1).decode()
        elif 'shader' in locals() and shader in SHADERS:
            rc=int(m.group(3))
            if rc<=4294967295:pso[(shader,m.group(2).decode())]=rc
    if pso:out["pso"]=[dict(shader=k[0],profile=k[1],hr=v) for k,v in sorted(pso.items())]
    frames=set(re.findall(rb"(?m)^(?:same_list_fsr=1 frame=|sequence_frame=|bypass_frame=)([0-5])(?:\s|$)",raw))
    out["frames_seen"]=len(frames)
    return out
def canonical_attempts(rows):
    if not isinstance(rows,list) or not 1<=len(rows)<=4:raise ValueError("render attempts")
    out=[];seen=set()
    for r in rows:
        mode=r.get("mode");reason=r.get("reason")
        if mode not in MODES or mode in seen or reason not in REASONS:raise ValueError("render attempt")
        seen.add(mode);q=dict(mode=mode,reason=reason)
        for k,values in (("stage",STAGES),("shader",SHADERS),("operation",OPS)):
            if k in r:
                if r[k] not in values:raise ValueError(k)
                q[k]=r[k]
        for k,lo,hi in (("launch_exit",-2147483648,4294967295),("child_exit",0,4294967295),("hresult",0,4294967295),("frame",0,5),("line",1,65535),("frames_seen",0,6)):
            if k in r:
                if type(r[k]) is not int or not lo<=r[k]<=hi:raise ValueError(k)
                q[k]=r[k]
        if "pso" in r:
            p=r["pso"];keys=set();q["pso"]=[]
            if not isinstance(p,list) or len(p)>8:raise ValueError("pso")
            for x in p:
                key=(x.get("shader"),x.get("profile"));hr=x.get("hr")
                if key[0] not in SHADERS or key[1] not in PROFILES or key in keys or type(hr) is not int or not 0<=hr<=4294967295:raise ValueError("pso")
                keys.add(key);q["pso"].append(dict(shader=key[0],profile=key[1],hr=hr))
        if reason=="passed" and (q.get("child_exit")!=0 or q.get("frames_seen")!=6):raise ValueError("incomplete pass")
        out.append(q)
    return out
