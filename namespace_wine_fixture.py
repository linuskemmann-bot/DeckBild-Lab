"""Real Wine + Linux namespace fixture on synthetic PE binaries only.

No Steam path, game assets, Proton prefix, external command input or device
configuration. Wine results never qualify the actual game or Proton route.
"""
import hashlib,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
from types import SimpleNamespace
from private_dx12_stage import stage,EXE,PROVIDER
from namespace_view_fixture import ORIGINAL,BACKUP,MARKER,snapshot

def hashfile(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def compile_fixture(cc,root):
    source=Path(__file__).resolve().parent/"experiments"/"namespace-wine-fixture"
    game=root/"game"/"bin"/"x64_dx12";game.mkdir(parents=True,mode=0o700)
    candidate=root/"candidate.dll"
    commands=[["-shared",str(source/"original.c"),"-o",str(game/ORIGINAL)],
              ["-shared",str(source/"proxy.c"),"-o",str(candidate)],
              [str(source/"consumer.c"),"-o",str(game/EXE)]]
    for args in commands:
        subprocess.run([cc,"-O2","-Wall",*args],check=True,timeout=60)
    # The third fingerprint is an inert synthetic resource, not AMD code.
    (game/PROVIDER).write_bytes(b"synthetic provider")
    return game,candidate

def launch(bwrap,wine,game,view,runtime,mode):
    args=[bwrap,"--unshare-user","--unshare-pid","--unshare-net","--die-with-parent",
          "--new-session","--cap-drop","ALL","--ro-bind","/","/","--dev","/dev",
          "--proc","/proc","--tmpfs","/tmp","--bind",str(runtime),str(runtime)]
    if view is not None:args+=["--bind",str(view),str(game)]
    args+=["--setenv","HOME",str(runtime),"--setenv","WINEPREFIX",str(runtime/"prefix"),
           "--setenv","WINEARCH","win64","--setenv","WINEDEBUG","-all",
           "--setenv","WINEDLLOVERRIDES","mscoree,mshtml=","--unsetenv","DISPLAY",
           "--unsetenv","WAYLAND_DISPLAY","--chdir",str(game),"--",wine,str(game/EXE),mode]
    # Keep diagnostic output local; publish only fixed markers and exit codes.
    with tempfile.TemporaryFile() as output:
        p=subprocess.run(args,stdout=output,stderr=subprocess.STDOUT,timeout=120,check=False)
        output.seek(0)
        data=output.read(65537)
    marker=("windows_private_forwarding_passed" if mode=="private" else "windows_stock_loading_passed").encode()
    return p.returncode==0 and len(data)<=65536 and marker in data.splitlines(),p.returncode

def probe():
    r=dict(schema="namespace-wine-fixture-v1",status="blocked",reason="tools_missing",
           stock_before=False,private_forwarding=False,stock_after=False,private_marker=False,
           host_unchanged=False,staging_removed=False,actual_game_route=False,proton_verified=False,
           installation_authorized=False,runtime_approved=False)
    bwrap,wine,cc=(shutil.which(n) for n in ("bwrap","wine","x86_64-w64-mingw32-gcc"))
    if not all((bwrap,wine,cc)) or os.geteuid()==0:return r
    with tempfile.TemporaryDirectory(prefix="deckbild-wine-fixture-",dir=Path.home()) as tmp:
        root=Path(tmp);scratch=root/"scratch";scratch.mkdir(mode=0o700)
        runtime=root/"runtime";runtime.mkdir(mode=0o700)
        game,candidate=compile_fixture(cc,root);before=snapshot(game)
        plan=SimpleNamespace(folder=game,candidate=candidate,exe_sha=hashfile(game/EXE),
                loader_sha=hashfile(game/ORIGINAL),provider_sha=hashfile(game/PROVIDER),candidate_sha=hashfile(candidate))
        evidence=dict(status="matched",isolated_device_parity=True,runtime_approved=False,
                      installation_authorized=False,exe_sha256=plan.exe_sha,report_sha256="a"*64)
        r.update(status="failed",reason="stock_before_failed")
        try:
            r["stock_before"],r["stock_before_exit"]=launch(bwrap,wine,game,None,runtime,"stock")
            if r["stock_before"]:
                r["reason"]="private_forwarding_failed"
                with stage(plan,scratch,evidence) as view:
                    r["private_forwarding"],r["private_exit"]=launch(bwrap,wine,game,view,runtime,"private")
                    r["private_marker"]=(view/MARKER).is_file() and (view/MARKER).read_bytes()==b"fixture"
                    # Verify both staged DLL identities after Wine execution.
                    r["private_forwarding"] &= hashfile(view/ORIGINAL)==plan.candidate_sha and hashfile(view/BACKUP)==plan.loader_sha
                r["staging_removed"]=not any(scratch.iterdir())
                if r["private_forwarding"] and r["private_marker"] and r["staging_removed"]:
                    r["reason"]="stock_after_failed"
                    r["stock_after"],r["stock_after_exit"]=launch(bwrap,wine,game,None,runtime,"stock")
        except subprocess.TimeoutExpired:r["reason"]="timeout"
        except (OSError,ValueError,RuntimeError):r["reason"]="fixture_error"
        r["host_unchanged"]=before==snapshot(game) and not (game/MARKER).exists() and not (game/BACKUP).exists()
        if not r["host_unchanged"]:r["reason"]="host_changed"
        elif all(r[k] for k in ("stock_before","private_forwarding","stock_after","private_marker","staging_removed")):
            r.update(status="passed",reason="synthetic_windows_forwarding_verified")
        return r

if __name__=="__main__":
    r=probe();print(json.dumps(r,sort_keys=True));sys.exit(1 if r["status"]!="passed" else 0)
