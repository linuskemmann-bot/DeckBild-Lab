"""Synthetic timing-only inputs and strict GPU timestamp validation.
No game access. Physical measurements are a separate future device experiment."""
import array,math,re,sys,json,statistics,os,subprocess
from pathlib import Path
from fsr_full_test import verify_mode
TARGETS=((640,400),(560,540),(800,450))
SIZES={(96,64),(320,200),*TARGETS}
MODES=("bypass","same-on")
def write(p,values):
    a=array.array("f",values)
    if a.itemsize!=4:raise ValueError("float32")
    if sys.byteorder!="little":a.byteswap()
    with p.open("wb") as f:a.tofile(f)
def inputs(root,w,h):
    if (w,h) not in SIZES:raise ValueError("extent")
    root.mkdir()
    # Analytic moving HDR scene with protected dark/HDR rows and known depth.
    # No interpolation of recorded game frames; deterministic, no random data.
    near,far=.1,100.;a=1-far/(far-near);b=far*near/(far-near)
    for i in range(6):
        shift=i%3;scene=i//3;reset=shift==0
        color=array.array("f");depth=array.array("f");motion=array.array("f")
        for y in range(h):
            cy=.15+.28*(.5+.5*math.cos(y/h*15+scene))
            for x in range(w):
                q=(x-shift)/w
                r=.12+.40*(.5+.5*math.sin(q*18+scene*2))
                z=.08+.22*(.5+.5*math.sin((q+y/h)*10))
                c=(0.,0.,0.) if y<2 else (4.,4.,4.) if y<4 else (r,cy,z)
                color.extend((c[0]*2,c[1]*2,c[2]*2,1.))
                depth.append(a+b/(5. if x-shift>w//2 else 3.))
                motion.extend((0. if reset else .5,0.))
        write(root/f"frame-{i}-color.f32",color);write(root/f"frame-{i}-depth.f32",depth);write(root/f"frame-{i}-motion.f32",motion)
        if i==0:
            old=array.array("f",(v*.25 if j%4!=3 else v for j,v in enumerate(color)))
            write(root/"frame-0-old-color.f32",old);write(root/"frame-0-old-depth.f32",depth)
def rows(raw,mode):
    pattern=rb"(?m)^gpu_timing_frame=([0-5]) frequency=(\d+) model_ticks=(\d+) fsr_ticks=(\d+) readback_ticks=(\d+) total_ticks=(\d+)\r?$"
    out=[]
    for frame,f,model,fsr,readback,total in re.findall(pattern,raw):
        i,f,m,s,r,t=map(int,(frame,f,model,fsr,readback,total))
        if i!=len(out) or not 1<=f<=10**12 or t!=m+s+r or s<=0 or not 0<t<=f*60 or (mode=="same-on" and m<=0):raise ValueError("invalid timestamps")
        if out and f!=out[0]["frequency"]:raise ValueError("frequency changed")
        out.append(dict(frame=i,frequency=f,model_ticks=m,fsr_ticks=s,readback_ticks=r,total_ticks=t))
    if len(out)!=6:raise ValueError("missing timestamp")
    cache=re.findall(rb"(?m)^gpu_timing_cache_entries=(\d+)\r?$",raw)
    if len(cache)!=1 or int(cache[0])!=(1 if mode=="bypass" else 4):raise ValueError("PSO cache")
    return out
def load(path,w,h):
    count=w*h*16
    if path.stat().st_size!=count*4:raise ValueError("output size")
    a=array.array("f")
    with path.open("rb") as f:a.fromfile(f,count)
    if sys.byteorder!="little":a.byteswap()
    if not all(map(math.isfinite,a)):raise ValueError("nonfinite")
    return a
def compare(base,corrected,w,h):
    changed=[]
    for i in range(6):
        a=load(base/f"bypass-{i}-bypass.f32",w,h)
        b=load(corrected/f"same-on-{i}-queued-upscale.f32",w,h)
        n=sum(any(abs(a[j+k]-b[j+k])>2e-5 for k in range(3)) for j in range(0,len(a),4))
        if n<=0:raise ValueError("no correction")
        changed.append(n)
    return changed
def smoke(probe,exe,payload,sdk,out,w,h):
    if (w,h) not in SIZES:raise ValueError("extent")
    out.mkdir();source=payload/"data" if (w,h)==(96,64) else out/"input"
    if source!=payload/"data":inputs(source,w,h)
    env=os.environ.copy();env.pop("DECKBILD_FSR_PHYSICAL_AMD",None);env["DECKBILD_FSR_TIMING"]="1";env["DECKBILD_SHADER_PROFILE"]="sm51"
    results={}
    for mode in MODES:
        weights=payload/"data/weights.f32" if mode=="same-on" else out/"absent-weights.f32"
        args=[str(exe),str(source/"frame"),str(weights),str(out/mode),str(w),str(h),"1","pooled","1","4","guard-compact-texture-queued",str(sdk/"amd_fidelityfx_loader_dx12.dll"),mode,"6"]
        log=out/(mode+".txt")
        r=subprocess.run([str(probe),"exec",str(log),*args],cwd=payload,env=env,capture_output=True,timeout=290)
        raw=log.read_bytes()
        if r.returncode or b"probe_child_exit=0" not in raw:
            print(raw.decode("utf8","replace")[-8000:]);raise RuntimeError("timed fixture failed")
        verify_mode(mode,raw,physical=False);results[mode]=rows(raw,mode)
    changed=compare(out,out,w,h)
    report=dict(status="passed",backend="D3D12 WARP",physical_gpu_measurement=False,runtime_approved=False,actual_game_route=False,extent=[w,h],output_extent=[w*2,h*2],modes=results,changed_pixels=changed)
    (out/"timing-report.json").write_text(json.dumps(report,indent=2))
    print("TIMING_STRUCTURAL_PASS",w,h,"12 frames, query order and cached PSOs verified; no physical performance claim")
if __name__=="__main__":
    probe,exe,payload,sdk,out=map(lambda p:Path(p).resolve(),sys.argv[1:6])
    w,h=map(int,sys.argv[6:8])
    smoke(probe,exe,payload,sdk,out,w,h)
