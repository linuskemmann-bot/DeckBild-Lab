"""Isolated staged compatibility check; only fixed evidence leaves the device."""
import hashlib,json,os,re,subprocess,urllib.request
from pathlib import Path
from fsr_diagnostics import sample,PATTERNS
SDK_PIN="7539ae8b6568ad29ed78a753404351daf3b5cca7"
DLLS={"amd_fidelityfx_loader_dx12.dll":"e2191d3c0828be45eb8affd4e3ec0378f2293adc345b772a7170edcf3b021ecb",
      "amd_fidelityfx_upscaler_dx12.dll":"aad4fccccb29084a655f9a4f9f613bd22c8c03fb4a0f8840148cc6543b4ccace"}
ORDER=("hello","d3d12","sdk_download","fsr")
NUMERIC={"factory_hr","factory2_hr","default_device_hr","device_hr","loader_error","query_rc","vk_instance_rc","vk_enum_rc","vk_devices","vk_device"}
BOOL={"entered","hello","dxgi_loaded","d3d12_loaded","d3d12","sdk_loaded","fsr316","vk_loaded","vk_amd"}
def canonical_preflight(rows):
    if not isinstance(rows,list) or not 1<=len(rows)<=len(ORDER):raise ValueError("preflight length")
    clean=[]
    for i,r in enumerate(rows):
        if not isinstance(r,dict) or r.get("stage")!=ORDER[i] or type(r.get("passed")) is not bool:raise ValueError("preflight order")
        if i<len(rows)-1 and not r["passed"]:raise ValueError("preflight continued after failure")
        q={"stage":r["stage"],"passed":r["passed"]}
        if "exit" in r:
            x=r["exit"]
            if type(x) is not int or not -2147483648<=x<=4294967295:raise ValueError("exit")
            q["exit"]=x
        if "markers" in r:
            m=r["markers"];q["markers"]={}
            if not isinstance(m,dict):raise ValueError("markers")
            for k in NUMERIC|BOOL|{"adapter_vendor","adapter_device"}:
                if k not in m:continue
                x=m[k];hi=1 if k in BOOL else 65535 if k.startswith("adapter_") else 4294967295
                if type(x) is not int or not 0<=x<=hi:raise ValueError(k)
                q["markers"][k]=x
        if "signals" in r:
            allowed={n for n,_ in PATTERNS}|{"no_marker","timeout","spawn_error","sdk_download"}
            v=r["signals"]
            if not isinstance(v,list) or len(v)>len(allowed) or any(x not in allowed for x in v) or len(set(v))!=len(v):raise ValueError("signals")
            q["signals"]=v
        clean.append(q)
    return clean
def parse(stage,code,raw):
    m={}
    for k in NUMERIC|BOOL|{"adapter_vendor","adapter_device"}:
        a=re.findall(rb"(?:^|\s)probe_"+k.encode()+rb"=(\d{1,10})(?:\s|$)",raw)
        if a:
            v=int(a[-1]);hi=1 if k in BOOL else 65535 if k.startswith("adapter_") else 4294967295
            if v<=hi:m[k]=v
    required={"hello":"hello","d3d12":"d3d12","fsr":"fsr316"}[stage]
    passed=code==0 and m.get("entered")==1 and m.get(required)==1
    if stage!="hello":passed=passed and m.get("adapter_vendor")==4098 and 0<m.get("adapter_device",0)<=65535
    signals=[name for name,pattern in PATTERNS if re.search(pattern,raw,re.I|re.S)]
    if not passed and not signals:signals=["no_marker"]
    return dict(stage=stage,passed=bool(passed),exit=code,markers=m,signals=signals)
def fetch_sdk(dst):
    dst.mkdir(mode=0o700)
    for n,h in DLLS.items():
        url=f"https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/{SDK_PIN}/Kits/FidelityFX/signedbin/{n}"
        digest=hashlib.sha256();size=0
        with urllib.request.urlopen(url,timeout=45) as r,(dst/n).open("xb") as f:
            while True:
                b=r.read(1024*1024)
                if not b:break
                size+=len(b)
                if size>256*1024*1024:raise ValueError("SDK size")
                digest.update(b);f.write(b)
        if digest.hexdigest()!=h:raise ValueError("SDK hash")
def stage_probe(src,dst):
    if src.is_symlink() or not src.is_file():raise ValueError("probe missing")
    manifest=src.with_suffix(".sha256")
    if manifest.is_symlink() or not manifest.is_file() or manifest.stat().st_size>128:raise ValueError("probe hash missing")
    expected=manifest.read_text().strip()
    if not re.fullmatch(r"[a-f0-9]{64}",expected) or src.stat().st_size>4*1024*1024:raise ValueError("probe hash")
    data=src.read_bytes()
    if hashlib.sha256(data).hexdigest()!=expected:raise ValueError("probe integrity")
    dst.write_bytes(data)
def run(root,source,steam,proton,env):
    probe=root/"preflight.exe";stage_probe(source,probe)
    compat=root/"preflight-prefix";compat.mkdir(mode=0o700)
    e=env.copy();e.update(STEAM_COMPAT_DATA_PATH=str(compat),STEAM_COMPAT_CLIENT_INSTALL_PATH=str(steam))
    sdk=root/"sdk";rows=[]
    for mode in ORDER:
        if mode=="sdk_download":
            try:fetch_sdk(sdk);rows.append(dict(stage=mode,passed=True))
            except (OSError,ValueError):rows.append(dict(stage=mode,passed=False,signals=["sdk_download"]));break
            continue
        cmd=[str(proton),"run",str(probe),mode]
        if mode=="fsr":cmd.append("Z:"+str(sdk/"amd_fidelityfx_loader_dx12.dll").replace("/","\\"))
        log=root/("preflight-"+mode+".log")
        try:
            with log.open("wb") as f:r=subprocess.run(cmd,cwd=root,env=e,stdout=f,stderr=subprocess.STDOUT,timeout=90)
            row=parse(mode,r.returncode,sample(log))
        except subprocess.TimeoutExpired:row=dict(stage=mode,passed=False,signals=["timeout"])
        except OSError:row=dict(stage=mode,passed=False,signals=["spawn_error"])
        rows.append(row)
        if not row["passed"]:break
    return canonical_preflight(rows),sdk
