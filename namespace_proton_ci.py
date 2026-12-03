"""CI-only exact GE-Proton startup and private mount forwarding fixture.

Synthetic Windows binaries and a disposable fake Steam directory only.
No physical GPU, real game, actual Steam account, or user files. Never package
this runner in Lab. A failure is an experimental compatibility blocker.
"""
import json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
from types import SimpleNamespace
from namespace_wine_fixture import compile_fixture,hashfile,environment,sandbox,capture
from namespace_view_fixture import ORIGINAL,BACKUP,MARKER,snapshot
from private_dx12_stage import stage,EXE,PROVIDER
from fsr_launch_matrix import context,win

def run_proton(proton,steam,game,view,runtime,kind,mode):
    env=context(runtime,steam,proton,"direct",environment(runtime))
    # App ID 0, no installed game, no host game prefix.
    env.update(PROTON_LOG="0",PROTON_NO_ESYNC="1",PROTON_NO_FSYNC="1",
               PROTON_NO_NTSYNC="1",PROTONFIXES_DISABLE="1")
    if mode=="private":
        # The host-side initialization must see only the synthetic stock DLL.
        init_mode="stock"
    else:init_mode=mode
    init=[str(proton),"run",win(game/EXE),init_mode]
    ok,rc,diag=capture(init,env,game,timeout=160)
    if not ok:return {"passed":False,"phase":"prefix_init","exit":rc,"diagnostic":diag}
    outer=sandbox("/usr/bin/bwrap",game,view,runtime,kind)
    ok,rc,diag=capture(outer+["/usr/bin/true"],env,game,timeout=12)
    if not ok:return {"passed":False,"phase":"namespace_start","exit":rc,"diagnostic":diag}
    marker=("windows_private_forwarding_passed" if mode=="private" else "windows_stock_loading_passed").encode()
    ok,rc,diag=capture(outer+[str(proton),"runinprefix",win(game/EXE),mode],env,game,marker,timeout=160)
    return {"passed":ok,"phase":"complete" if ok else "proton_start","exit":rc,"diagnostic":diag}

def probe(proton):
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.geteuid()==0:
        raise ValueError("disposable CI runner only")
    proton=Path(proton).resolve(strict=True)
    if proton.name!="proton" or proton.parent.name!="GE-Proton10-32":
        raise ValueError("unexpected runtime")
    r=dict(schema="synthetic-ge-proton-private-view-v1",proton="GE-Proton10-32",
           status="failed",stock_before=False,private_forwarding=False,stock_after=False,
           host_unchanged=False,private_marker=False,staging_removed=False,
           physical_gpu=False,actual_game_route=False,installation_authorized=False,runtime_approved=False)
    with tempfile.TemporaryDirectory(prefix="deckbild-ge-fixture-",dir=Path.home()) as tmp:
        root=Path(tmp);scratch=root/"scratch";scratch.mkdir(mode=0o700)
        steam=root/"synthetic-steam";steam.mkdir(mode=0o700)
        game,candidate=compile_fixture(shutil.which("x86_64-w64-mingw32-gcc"),root)
        before=snapshot(game)
        plan=SimpleNamespace(folder=game,candidate=candidate,exe_sha=hashfile(game/EXE),
                loader_sha=hashfile(game/ORIGINAL),provider_sha=hashfile(game/PROVIDER),candidate_sha=hashfile(candidate))
        evidence=dict(status="matched",isolated_device_parity=True,runtime_approved=False,
                      installation_authorized=False,exe_sha256=plan.exe_sha,report_sha256="a"*64)
        def run(mode,view=None):
            runtime=root/("runtime-"+mode);runtime.mkdir(mode=0o700)
            return run_proton(proton,steam,game,view,runtime,"strict","private" if mode=="private" else "stock")
        try:
            r["before"]=run("before");r["stock_before"]=r["before"]["passed"]
            if r["stock_before"]:
                with stage(plan,scratch,evidence) as view:
                    r["private"]=run("private",view);r["private_forwarding"]=r["private"]["passed"]
                    r["private_marker"]=(view/MARKER).is_file() and (view/MARKER).read_bytes()==b"fixture"
                    r["private_forwarding"] &= hashfile(view/ORIGINAL)==plan.candidate_sha and hashfile(view/BACKUP)==plan.loader_sha
                r["staging_removed"]=not any(scratch.iterdir())
                if r["private_forwarding"] and r["private_marker"] and r["staging_removed"]:
                    r["after"]=run("after");r["stock_after"]=r["after"]["passed"]
        except (OSError,ValueError,TypeError,RuntimeError,subprocess.TimeoutExpired):
            r["fixture_error"]=True
        r["host_unchanged"]=before==snapshot(game) and not (game/MARKER).exists() and not (game/BACKUP).exists()
        if all(r[k] for k in ("stock_before","private_forwarding","stock_after","host_unchanged","private_marker","staging_removed")):
            r["status"]="passed"
    return r
if __name__=="__main__":
    r=probe(sys.argv[1]);print(json.dumps(r,sort_keys=True));sys.exit(0 if r["status"]=="passed" else 1)
