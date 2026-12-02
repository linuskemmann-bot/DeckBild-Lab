"""Finite automatic launch matrix. Only existing Proton installations, private prefixes.
No game prefix, no downloads of alternative runtimes, no raw logs uploaded."""
import json,os,re,subprocess,sys,time
from pathlib import Path
from fsr_preflight import parse,stage_probe,fetch_sdk,canonical_preflight
from fsr_diagnostics import sample
from fsr_graphics_env import graphics_env,prefix_dlls,canonical_graphics
ORDER=("ge_10_32","experimental","proton_10")
STRATEGIES=("direct","runtime")
def win(path):
    return "Z:"+str(Path(path).resolve()).replace("/","\\")
def candidates(home):
    seen=set()
    for kind,rel in (("ge_10_32","compatibilitytools.d/GE-Proton10-32/proton"),("experimental","steamapps/common/Proton - Experimental/proton"),("proton_10","steamapps/common/Proton 10.0/proton")):
        for root in (home/".local/share/Steam",home/".steam/steam"):
            exe=root/rel
            if exe.is_file() and exe.resolve() not in seen:
                seen.add(exe.resolve());yield kind,root.resolve(),exe.resolve();break
def command(steam,exe,strategy,probe,args):
    if strategy=="direct":return [str(exe),"runinprefix",win(probe),*args]
    runtime=steam/"steamapps/common/SteamLinuxRuntime_sniper/_v2-entry-point"
    if not runtime.is_file() or not os.access(runtime,os.X_OK):return None
    return [str(runtime),"--verb=run","--",str(exe),"runinprefix",win(probe),*args]
def context(base,steam,exe,strategy,env):
    prefix=base/"prefix";prefix.mkdir(mode=0o700)
    log=base/"proton-log";log.mkdir(mode=0o700)
    e=env.copy();e.update(STEAM_COMPAT_DATA_PATH=str(prefix),STEAM_COMPAT_CLIENT_INSTALL_PATH=str(steam),SteamAppId="0",SteamGameId="0",STEAM_COMPAT_APP_ID="0",PROTON_LOG="1",PROTON_LOG_DIR=str(log),WINEDEBUG="-all")
    # runinprefix does not initialize/update the Proton prefix. Initialize first
    # using the documented run verb in the same context. No reliance on its stdout.
    return e
def init_command(steam,exe,strategy,probe):
    cmd=command(steam,exe,strategy,probe,["hello"])
    if cmd is None:return None
    cmd=list(cmd);i=cmd.index("runinprefix");cmd[i]="run";return cmd
def launch(cmd,cwd,env,log,timeout):
    if cmd is None:return None
    try:
        with log.open("wb") as f:r=subprocess.run(cmd,cwd=cwd,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=timeout)
        return r.returncode
    except subprocess.TimeoutExpired:return -124
    except OSError:return -125
def stage_run(base,steam,exe,strategy,probe,e,mode,sdk=None):
    receipt=base/(mode+".receipt");env=e.copy();env["DECKBILD_PROBE_RECEIPT"]=win(receipt)
    args=[mode]
    if mode=="fsr":args.append(win(sdk/"amd_fidelityfx_loader_dx12.dll"))
    log=base/(mode+".log")
    rc=launch(command(steam,exe,strategy,probe,args),base,env,log,80)
    if rc is None:return dict(stage=mode,passed=False,signals=["spawn_error"])
    # Authoritative receipt written by the executable, not by Wine/Steam.
    raw=sample(receipt)
    row=parse(mode,rc,raw)
    if rc==-124:row["signals"]=["timeout"]
    if rc==-125:row["signals"]=["spawn_error"]
    if not row["passed"] and rc not in (-124,-125):
        diagnostic=parse(mode,rc,sample(log)+b"\n"+sample(base/"proton-log/steam-0.log"))
        row["signals"]=list(dict.fromkeys([s for s in row["signals"]+diagnostic["signals"] if s!="no_marker"])) or ["no_marker"]
        # Never pass solely on console markers.
    row["receipt"]=bool(raw)
    return row
def canonical_matrix(rows):
    if not isinstance(rows,list) or not 1<=len(rows)<=6:raise ValueError("matrix size")
    clean=[];seen=set()
    for row in rows:
        kind,strategy=row.get("proton"),row.get("strategy")
        if kind not in ORDER or strategy not in STRATEGIES or (kind,strategy) in seen:raise ValueError("matrix identity")
        seen.add((kind,strategy))
        init=row.get("init_exit")
        if type(init) is not int or not -2147483648<=init<=4294967295:raise ValueError("init exit")
        stages=row["stages"];base=canonical_preflight(stages)
        for a,b in zip(stages,base):
            if "receipt" in a:
                if type(a["receipt"]) is not bool:raise ValueError("receipt")
                b["receipt"]=a["receipt"]
            if b["passed"] and b["stage"]!="sdk_download":
                m=b.get("markers",{})
                required={"hello":"hello","d3d12":"d3d12","fsr":"fsr316"}[b["stage"]]
                if b.get("receipt") is not True or b.get("exit")!=0 or m.get("entered")!=1 or m.get(required)!=1:raise ValueError("missing independent receipt")
                if b["stage"]!="hello" and (m.get("adapter_vendor")!=4098 or not 0<m.get("adapter_device",0)<=65535):raise ValueError("missing AMD adapter")
        result=dict(proton=kind,strategy=strategy,init_exit=init,stages=base)
        if "graphics" in row:result["graphics"]=canonical_graphics(row["graphics"])
        clean.append(result)
    return clean
def matrix(root,source,home,env,idle):
    probe=root/"matrix-probe.exe";stage_probe(source,probe)
    sdk=root/"sdk";attempts=[]
    deadline=time.monotonic()+540
    for kind,steam,exe in candidates(home):
        for strategy in STRATEGIES:
            if command(steam,exe,strategy,probe,["hello"]) is None:continue
            if not idle() or time.monotonic()>deadline:return attempts,None,sdk
            base=root/(kind+"-"+strategy);base.mkdir(mode=0o700)
            local,graphics=graphics_env(env,steam,home,os.geteuid())
            e=context(base,steam,exe,strategy,local)
            init=launch(init_command(steam,exe,strategy,probe),base,e,base/"init.log",80)
            if init==-124:
                attempts.append(dict(proton=kind,strategy=strategy,init_exit=init,stages=[dict(stage="hello",passed=False,signals=["timeout"])]));return attempts,None,sdk
            if init is None:init=-125
            try:graphics.update(prefix_dlls(base/"prefix",exe))
            except OSError:pass
            stages=[]
            for mode in ("hello","d3d12","sdk_download","fsr"):
                if not idle() or time.monotonic()>deadline:break
                if mode=="sdk_download":
                    try:
                        if not sdk.exists():fetch_sdk(sdk)
                        # Reverify every reuse after a previous attempt.
                        from fsr_preflight import DLLS
                        import hashlib
                        for n,h in DLLS.items():
                            with (sdk/n).open("rb") as f:
                                digest=hashlib.sha256()
                                for chunk in iter(lambda:f.read(1024*1024),b""):digest.update(chunk)
                            if digest.hexdigest()!=h:raise ValueError("SDK hash")
                        row=dict(stage=mode,passed=True)
                    except (OSError,ValueError):row=dict(stage=mode,passed=False,signals=["sdk_download"])
                else:row=stage_run(base,steam,exe,strategy,probe,e,mode,sdk)
                stages.append(row)
                if not row["passed"]:break
            if not stages:break
            attempts.append(dict(proton=kind,strategy=strategy,init_exit=init,stages=stages,graphics=graphics))
            if len(stages)==4 and all(s["passed"] for s in stages):return attempts,(base,steam,exe,strategy,probe,e),sdk
            if any((s["stage"]=="sdk_download" and not s["passed"]) or "timeout" in s.get("signals",[]) for s in stages):return attempts,None,sdk
    return attempts,None,sdk
def full_launch(base,steam,exe,strategy,probe,e,args,log):
    # Execute the immutable original PE via a dedicated Windows child process.
    # No shell; actual exit and stdout are in a fresh file independent of Proton.
    receipt=log.with_suffix(".receipt")
    cmd=command(steam,exe,strategy,probe,["exec",win(receipt),*args])
    rc=launch(cmd,base,e,log,320)
    raw=sample(receipt)
    actual=re.findall(rb"(?m)^probe_child_exit=(\d{1,10})\r?$",raw)
    if not raw:raw=sample(log)
    return (rc,raw,int(actual[-1]) if len(actual)==1 else None)
