"""Run the unchanged, hash-verified full FSR executable using a proven launch path."""
import array,math,re,time,sys
from pathlib import Path
from fsr_launch_matrix import full_launch,win
from fsr_render_diag import evidence,canonical_attempts,REVISION,REASONS
MODES=("same-off","same-on","on","bypass")
def data(p):
    x=array.array("f")
    if x.itemsize!=4 or p.stat().st_size!=192*128*4*4:raise ValueError("output_size")
    with p.open("rb") as f:x.fromfile(f,192*128*4)
    if sys.byteorder!="little":x.byteswap()
    if not all(map(math.isfinite,x)) or not any(v>0 for i,v in enumerate(x) if i%4!=3):raise ValueError("output_values")
    return x
def verify_mode(mode,raw,physical=True):
    if b"sequence_contexts=1 completed_frames=6" not in raw:raise ValueError("missing_sequence")
    a=re.findall(rb"(?m)^adapter_vendor=(\d+) adapter_device=(\d+) physical_amd_requested=([01])\r?$",raw)
    if len(a)!=1:raise ValueError("missing_adapter")
    v,d,flag=map(int,a[0])
    if v!=(4098 if physical else 5140) or flag!=int(physical) or not 0<d<=65535:raise ValueError("wrong_adapter")
    if b"available_provider=3.1.6 id=17700776140660019206" not in raw:raise ValueError("missing_provider")
    for i in range(6):
        reset=int(i in (0,3))
        if mode.startswith("same-"):
            marker=f"same_list_fsr=1 frame={i} reset={reset} on={int(mode=='same-on')} fence={i+1} submissions=1 intermediate_cpu_wait=0"
            if f"host_slot_frame={i} exact_owner_receipt=1 retired=1".encode() not in raw:raise ValueError("missing_owner")
        elif mode=="bypass":marker=f"bypass_frame={i} reset={reset} fence={i+1} model_dispatches=0 model_allocations=0"
        else:marker=f"producer_fence={2*i+1} consumer_fence={2*i+2} intermediate_readbacks=0 intermediate_uploads=0 no_intermediate_cpu_wait=1"
        if marker.encode() not in raw:raise ValueError("missing_dispatch")
    return [v,d,flag]
def run_full(root,payload,sdk,route,idle):
    root.mkdir(mode=0o700)
    base,steam,exe,strategy,probe,e=route
    report={"modes":{},"status":"failed","error":"failed mode","render_attempts":[]}
    deadline=time.monotonic()+660;outputs={};identity=None
    # True bypass is the most useful independent control. If a normal, clean
    # process failure occurs, collect the other mode results in this same run.
    # Abort on timeout, GPU loss or changed device, never reuse failed resources.
    for mode in ("bypass","same-off","same-on","on"):
        if not idle():report["error"]="idle_or_memory";return report
        if time.monotonic()>deadline:report["error"]="timed out";return report
        target=root/mode;weights=payload/"data/weights.f32" if mode!="bypass" else root/"absent-weights.f32"
        if mode=="bypass" and weights.exists():raise ValueError("unexpected_weights")
        args=[win(payload/"direct-fsr.exe"),win(payload/"data/frame"),win(weights),win(target),"96","64","1","pooled","1","4","guard-compact-texture-queued",win(sdk/"amd_fidelityfx_loader_dx12.dll"),mode,"6"]
        env=e.copy();env["DECKBILD_FSR_PHYSICAL_AMD"]="1";env.pop("DECKBILD_SHADER_PROFILE",None)
        rc,raw,actual=full_launch(payload,steam,exe,strategy,probe,env,args,root/(mode+".log"))
        (root/(mode+".log")).write_bytes(raw)
        report["child_exit"]=actual;report["launch_exit"]=rc
        reason="process_failed"
        if rc==-124 or actual==24:reason="timeout"
        elif any(x in raw for x in (b"D3D12 HRESULT 2289696773",b"D3D12 HRESULT 2289696774",b"D3D12 HRESULT 2289696775",b"DXGI_ERROR_DEVICE_REMOVED",b"DXGI_ERROR_DEVICE_HUNG")):reason="device_lost"
        elif rc==0 and actual==0:
            try:
                if ("fixture_revision="+REVISION).encode() not in raw:raise ValueError("missing_revision")
                a=verify_mode(mode,raw)
                if identity is not None and a!=identity:raise ValueError("adapter_changed")
                identity=a
                suffix="bypass" if mode=="bypass" else "queued-upscale"
                outputs[mode]=[data(Path(str(target)+f"-{i}-{suffix}.f32")) for i in range(6)]
                report["modes"][mode]={"frames":6,"adapter":a}
                reason="passed"
            except (OSError,ValueError) as ex:reason=str(ex) if isinstance(ex,ValueError) and str(ex) in REASONS else "output_missing"
        report["render_attempts"].append(evidence(mode,raw,rc,actual,reason))
        if reason in ("timeout","device_lost","adapter_changed"):
            report["error"]="timed out" if reason=="timeout" else "failed mode"
            return report
        if rc in (-124,-125) or actual is None:return report
    if set(outputs)!=set(MODES):return report
    parity=[];changes=[]
    for i in range(6):
        a,b,c,d=[outputs[m][i] for m in MODES]
        off=max(abs(x-y) for x,y in zip(a,d));on=max(abs(x-y) for x,y in zip(b,c))
        if max(off,on)>2e-5:report["error"]="on/off route mismatch";return report
        n=sum(any(abs(a[j+k]-b[j+k])>2e-5 for k in range(3)) for j in range(0,len(a),4))
        if not n:report["error"]="no model correction detected";return report
        parity.append(dict(frame=i,off_vs_bypass_max=off,same_vs_two_list_max=on));changes.append(n)
    report.update(status="passed",adapter=identity,physical_device_reported=True,parity=parity,changed_pixels=changes)
    return report
