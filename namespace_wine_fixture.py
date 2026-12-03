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

# These are distinct research configurations, not security-equivalent modes.
# Minimal tests only mount visibility; strict also isolates PID and network.
MODES=("strict","mount_only")
DIAGNOSTICS={"namespace_denied","mount_denied","wine_prefix","wine_loader","wine_missing","no_marker","ok","timeout"}

def diagnostic(data,ok=False):
    if ok:return "ok"
    raw=data.lower()
    if b"bwrap:" in raw and any(x in raw for x in (b"namespace",b"permission denied",b"operation not permitted")):return "namespace_denied"
    if b"bwrap:" in raw:return "mount_denied"
    if any(x in raw for x in (b"wineprefix",b"wine server",b"wineserver",b"configuration directory")):return "wine_prefix"
    if any(x in raw for x in (b"could not load",b"failed to load",b"c0000135",b"kernel32.dll")):return "wine_loader"
    if any(x in raw for x in (b"wine32 is missing",b"wine64",b"not found")):return "wine_missing"
    return "no_marker"

def environment(runtime):
    e=os.environ.copy()
    for k in ("DISPLAY","WAYLAND_DISPLAY","WINELOADER","WINESERVER","WINEPREFIX","WINEARCH","WINEDLLOVERRIDES","DBUS_SESSION_BUS_ADDRESS","PULSE_SERVER","SSH_AUTH_SOCK"):
        e.pop(k,None)
    e.update(HOME=str(runtime),WINEPREFIX=str(runtime/"prefix"),WINEARCH="win64",
             WINEDEBUG="-all",WINEDLLOVERRIDES="mscoree,mshtml=",XDG_CACHE_HOME=str(runtime/"cache"),
             XDG_CONFIG_HOME=str(runtime/"config"),XDG_DATA_HOME=str(runtime/"data"),
             XDG_RUNTIME_DIR=str(runtime/"xdg-runtime"))
    (runtime/"xdg-runtime").mkdir(mode=0o700,exist_ok=True)
    return e

def server_socket_mount(runtime):
    """Wine 6 uses /run/user/UID/wine independent of XDG_RUNTIME_DIR.

    Give only this synthetic child an empty private runtime directory. The
    actual host /run/user tree is never writable or used for Wine sockets.
    """
    uid=os.geteuid()
    if uid==0:raise ValueError("non-root fixture required")
    target=Path("/run/user")/str(uid)
    if not target.is_dir() or target.is_symlink() or target.stat().st_uid!=uid:
        raise ValueError("runtime target unavailable")
    private=runtime/"wine-server-runtime"
    private.mkdir(mode=0o700,exist_ok=True)
    if private.is_symlink() or private.stat().st_uid!=uid or private.stat().st_mode&0o077:
        raise ValueError("unsafe runtime")
    return ["--bind",str(private),str(target)]

def sandbox(bwrap,game,view,runtime,kind):
    if kind not in MODES:raise ValueError("unknown fixture mode")
    args=[bwrap,"--unshare-user","--die-with-parent","--new-session","--cap-drop","ALL",
          "--ro-bind","/","/"]
    if kind=="strict":
        args+=["--unshare-pid","--unshare-net","--dev","/dev","--proc","/proc","--tmpfs","/tmp"]
    # mount_only deliberately uses the already verified basic mount layout.
    args+=["--bind",str(runtime),str(runtime)]
    args+=server_socket_mount(runtime)
    if view is not None:args+=["--bind",str(view),str(game)]
    return args+["--chdir",str(game),"--"]

def capture(args,env,cwd,marker=None,timeout=120):
    with tempfile.TemporaryFile() as output:
        p=subprocess.run(args,env=env,cwd=cwd,stdout=output,stderr=subprocess.STDOUT,timeout=timeout,check=False)
        output.seek(0)
        data=output.read(65537)
    ok=p.returncode==0 and len(data)<=65536 and (marker is None or marker in data.splitlines())
    code=diagnostic(data,ok)
    # This fixture contains synthetic files only, and the detailed output is
    # enabled exclusively on disposable CI. No device log is collected.
    if not ok and os.environ.get("GITHUB_ACTIONS")=="true":
        print("synthetic_ci_diagnostic:",data[:4096].decode("utf-8",errors="replace"),file=sys.stderr)
    return ok,p.returncode,code

def launch(bwrap,wine,game,view,runtime,mode,kind):
    args=[wine,str(game/EXE),mode]
    if kind!="host":args=sandbox(bwrap,game,view,runtime,kind)+args
    marker=("windows_private_forwarding_passed" if mode=="private" else "windows_stock_loading_passed").encode()
    return capture(args,environment(runtime),game,marker)

def capability(bwrap,game,runtime,kind):
    return capture(sandbox(bwrap,game,None,runtime,kind)+["/usr/bin/true"],environment(runtime),game,timeout=12)

def probe():
    r=dict(schema="namespace-wine-fixture-v1",status="blocked",reason="tools_missing",
           stock_before=False,private_forwarding=False,stock_after=False,private_marker=False,
           host_unchanged=False,staging_removed=False,actual_game_route=False,proton_verified=False,
           installation_authorized=False,runtime_approved=False)
    bwrap,wine,cc=(shutil.which(n) for n in ("bwrap","wine","x86_64-w64-mingw32-gcc"))
    # Debian/Ubuntu expose the 64-bit loader directly; avoid wrapper ambiguity.
    if Path("/usr/lib/wine/wine64").is_file():wine="/usr/lib/wine/wine64"
    if not all((bwrap,wine,cc)) or os.geteuid()==0:return r
    with tempfile.TemporaryDirectory(prefix="deckbild-wine-fixture-",dir=Path.home()) as tmp:
        root=Path(tmp);scratch=root/"scratch";scratch.mkdir(mode=0o700)
        runtime=root/"runtime";runtime.mkdir(mode=0o700)
        host=root/"host-runtime";host.mkdir(mode=0o700)
        game,candidate=compile_fixture(cc,root);before=snapshot(game)
        plan=SimpleNamespace(folder=game,candidate=candidate,exe_sha=hashfile(game/EXE),
                loader_sha=hashfile(game/ORIGINAL),provider_sha=hashfile(game/PROVIDER),candidate_sha=hashfile(candidate))
        evidence=dict(status="matched",isolated_device_parity=True,runtime_approved=False,
                      installation_authorized=False,exe_sha256=plan.exe_sha,report_sha256="a"*64)
        r.update(status="failed",reason="host_wine_failed",host_baseline=False,namespace_mode=None)
        try:
            r["host_baseline"],r["host_exit"],r["host_diagnostic"]=launch(bwrap,wine,game,None,host,"stock","host")
            if not r["host_baseline"]:return dict(r,host_unchanged=before==snapshot(game))
            r["capabilities"]={}
            for kind in MODES:
                ok,rc,diag=capability(bwrap,game,runtime,kind)
                r["capabilities"][kind]={"passed":ok,"exit":rc,"diagnostic":diag}
            for kind in MODES:
                if not r["capabilities"][kind]["passed"]:continue
                # Each candidate gets a separate fresh prefix. Never reuse a
                # wineserver or prefix across different namespace modes.
                selected=root/("runtime-"+kind);selected.mkdir(mode=0o700)
                ok,rc,diag=launch(bwrap,wine,game,None,selected,"stock",kind)
                r["capabilities"][kind].update(stock_passed=ok,stock_exit=rc,stock_diagnostic=diag)
                if ok:r["namespace_mode"]=kind;runtime=selected;break
            if r["namespace_mode"] is None:return dict(r,reason="namespace_wine_failed",host_unchanged=before==snapshot(game))
            kind=r["namespace_mode"];r["stock_before"]=True
            if r["stock_before"]:
                r["reason"]="private_forwarding_failed"
                with stage(plan,scratch,evidence) as view:
                    private_runtime=root/"private-runtime";private_runtime.mkdir(mode=0o700)
                    r["private_forwarding"],r["private_exit"],r["private_diagnostic"]=launch(bwrap,wine,game,view,private_runtime,"private",kind)
                    r["private_marker"]=(view/MARKER).is_file() and (view/MARKER).read_bytes()==b"fixture"
                    # Verify both staged DLL identities after Wine execution.
                    r["private_forwarding"] &= hashfile(view/ORIGINAL)==plan.candidate_sha and hashfile(view/BACKUP)==plan.loader_sha
                r["staging_removed"]=not any(scratch.iterdir())
                if r["private_forwarding"] and r["private_marker"] and r["staging_removed"]:
                    r["reason"]="stock_after_failed"
                    after_runtime=root/"after-runtime";after_runtime.mkdir(mode=0o700)
                    r["stock_after"],r["stock_after_exit"],r["stock_after_diagnostic"]=launch(bwrap,wine,game,None,after_runtime,"stock",kind)
        except subprocess.TimeoutExpired:r["reason"]="timeout"
        except (OSError,ValueError,RuntimeError):r["reason"]="fixture_error"
        r["host_unchanged"]=before==snapshot(game) and not (game/MARKER).exists() and not (game/BACKUP).exists()
        if not r["host_unchanged"]:r["reason"]="host_changed"
        elif all(r[k] for k in ("stock_before","private_forwarding","stock_after","private_marker","staging_removed")):
            r.update(status="passed",reason="synthetic_windows_forwarding_verified")
        return r

if __name__=="__main__":
    r=probe();print(json.dumps(r,sort_keys=True));sys.exit(1 if r["status"]!="passed" else 0)
