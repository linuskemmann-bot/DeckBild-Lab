"""Run the separately SHA-pinned timing binary only after compatibility passed.
Each resolution has isolated scratch data; no game access or configuration changes."""
import hashlib,shutil,time
from pathlib import Path
from fsr_gpu_timing import TARGETS,MODES,inputs,rows,compare
from fsr_full_test import verify_mode
from fsr_launch_matrix import full_launch,win
from fsr_timing_report import canonical_timing
def stage_timing(src,dst):
    import re
    # Manifest of the compatibility payload remains exactly the original.
    exe=src/"timed-fsr.exe";digest=src/"timed-fsr.sha256"
    if any(p.is_symlink() or not p.is_file() for p in (exe,digest)):raise ValueError("timing missing")
    if digest.stat().st_size>128 or exe.stat().st_size>16*1024*1024:raise ValueError("timing size")
    expected=digest.read_text().strip()
    if not re.fullmatch(r"[a-f0-9]{64}",expected):raise ValueError("timing hash")
    data=exe.read_bytes()
    if hashlib.sha256(data).hexdigest()!=expected:raise ValueError("timing hash")
    dst.write_bytes(data)
def run_timing(root,payload,sdk,route,idle,adapter,source):
    out={"revision":"gpu-timing-v1","status":"failed","cases":[]}
    def fail(code,extent=None):
        out["failure_code"]=code
        if extent is not None:out["failed_extent"]=list(extent)
        return canonical_timing(out)
    root.mkdir(mode=0o700)
    try:stage_timing(source,root/"timed-fsr.exe")
    except (OSError,ValueError):return fail("payload_invalid",TARGETS[0])
    base,steam,exe,strategy,probe,e=route
    deadline=time.monotonic()+1200
    for w,h in TARGETS:
        extent=(w,h)
        if not idle():return fail("idle_or_memory",extent)
        if time.monotonic()>deadline:return fail("timeout",extent)
        if shutil.disk_usage(root).free<512*1024*1024:return fail("disk_space",extent)
        target=root/f"{w}x{h}";target.mkdir(mode=0o700)
        try:
            inputs(target/"input",w,h)
            results={}
            for mode in MODES:
                if not idle():return fail("idle_or_memory",extent)
                if time.monotonic()>deadline:return fail("timeout",extent)
                print(f"fsr_progress=timing:{2*w}x{2*h}:{mode}",flush=True)
                weights=payload/"data/weights.f32" if mode=="same-on" else target/"absent-weights.f32"
                args=[win(root/"timed-fsr.exe"),win(target/"input/frame"),win(weights),win(target/mode),str(w),str(h),"1","pooled","1","4","guard-compact-texture-queued",win(sdk/"amd_fidelityfx_loader_dx12.dll"),mode,"6"]
                env=e.copy();env["DECKBILD_FSR_PHYSICAL_AMD"]="1";env["DECKBILD_FSR_TIMING"]="1";env.pop("DECKBILD_SHADER_PROFILE",None)
                rc,raw,actual=full_launch(payload,steam,exe,strategy,probe,env,args,target/(mode+".log"))
                if rc==-124 or actual==24:return fail("timeout",extent)
                if any(x in raw for x in (b"D3D12 HRESULT 2289696773",b"D3D12 HRESULT 2289696774",b"D3D12 HRESULT 2289696775",b"DXGI_ERROR_DEVICE_REMOVED",b"DXGI_ERROR_DEVICE_HUNG")):return fail("device_lost",extent)
                if rc!=0 or actual!=0:return fail("process_failed",extent)
                if verify_mode(mode,raw)!=adapter:return fail("adapter_changed",extent)
                results[mode]=rows(raw,mode)
            if not idle():return fail("idle_or_memory",extent)
            changed=compare(target,target,w,h)
            out["cases"].append(dict(extent=[w,h],output_extent=[2*w,2*h],modes=results,changed_pixels=changed))
        except (OSError,ValueError,TypeError,KeyError):return fail("invalid_result",extent)
        finally:shutil.rmtree(target,ignore_errors=True)
    out["status"]="passed";return canonical_timing(out)
