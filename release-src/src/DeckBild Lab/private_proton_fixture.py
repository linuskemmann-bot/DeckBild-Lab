"""Research-only physical provider trial inside a private Linux namespace.

Reuse the exact copied-binary FFX parity/receipt test. No actual game launch,
game prefix, launch-option changes, or original game directory mount.
Only the existing trusted direct Proton route is eligible. No automatic
fallback to a less isolated mode. This is not registered in stock Lab.
"""
import hashlib,os,re,stat,subprocess,tempfile
from pathlib import Path
from game_provider_trial import trial,TrialError,launch_diagnostic,LOADER,PROVIDER
from provider_trial_receipt import CANDIDATE,LOADER_HASH,PROVIDER_HASH
from fsr_launch_matrix import context,command,init_command,win
from fsr_diagnostics import sample
from private_namespace_support import server_socket_mount

class Blocked(ValueError):pass

class NamespaceFailure(TrialError):
    def __init__(self,mode,stage,outer=None,child=None,category="unknown"):
        super().__init__(mode,stage,outer,child)
        self.category=category

def classify_start(raw):
    raw=raw.lower()
    if b"bwrap:" in raw:
        if any(x in raw for x in (b"namespace",b"operation not permitted",b"permission denied")):return "namespace_denied"
        return "mount_failed"
    if b"read-only file system" in raw or b"errno 30" in raw:return "readonly_path"
    if b"wineserver" in raw or b"wineprefix" in raw:return "wine_runtime"
    if b"traceback" in raw:return "proton_exception"
    if b"could not load" in raw or b"kernel32.dll" in raw:return "wine_loader"
    return "unknown"

def start_failure(mode,stage,rc,log):
    category="timeout" if rc==-124 else "spawn_error" if rc==-125 else classify_start(sample(log))
    return NamespaceFailure(mode,stage,rc,None,category)

def trusted_bwrap():
    p=Path("/usr/bin/bwrap")
    try:
        s=p.stat()
        if p.resolve()!=p or not stat.S_ISREG(s.st_mode) or s.st_uid!=0 or s.st_mode&0o6022 or not os.access(p,os.X_OK):return None
        return p
    except OSError:return None

def file_set(folder):
    result={}
    for p in sorted(folder.iterdir()):
        s=p.lstat()
        if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or s.st_size>256*1024**2:raise ValueError("unexpected fixture file")
        with p.open("rb") as f:
            h=hashlib.sha256()
            for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
        result[p.name]=h.hexdigest()
    return result

def render_nodes():
    return [n for n in sorted(Path("/dev/dri").glob("renderD*")) if re.fullmatch(r"renderD[0-9]{1,4}",n.name) and not n.is_symlink() and stat.S_ISCHR(n.stat().st_mode)]

def layout(bwrap,runtime,visible,backing):
    # All arguments are generated private paths; never bind over a Steam
    # installation. Require siblings named direct and forwarded.
    if (visible.name!="direct" or backing.name not in ("direct","forwarded")
        or visible.parent!=backing.parent or runtime.parent!=visible.parent.parent
        or not all(p.is_absolute() and p.resolve()==p and p.is_dir() for p in (runtime,visible,backing))
        or any(p.stat().st_uid!=os.geteuid() for p in (runtime,visible,backing))):
        raise Blocked("invalid fixture layout")
    args=[str(bwrap),"--unshare-user","--unshare-pid","--unshare-net",
          "--die-with-parent","--new-session","--cap-drop","ALL",
          "--ro-bind","/","/","--dev","/dev","--proc","/proc","--tmpfs","/tmp",
          "--tmpfs","/dev/shm","--dir","/dev/dri",
          "--bind",str(runtime),str(runtime)]
    nodes=render_nodes()
    if not nodes or len(nodes)>8:raise Blocked("render nodes unavailable")
    for node in nodes:args+=["--dev-bind",str(node),str(node)]
    args+=server_socket_mount(runtime)
    args+=["--bind",str(backing),str(visible),"--chdir",str(runtime),"--"]
    return args

def invoke(args,env,log,timeout):
    try:
        with log.open("xb") as f:
            return subprocess.run(args,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=timeout,check=False).returncode
    except subprocess.TimeoutExpired:return -124
    except OSError:return -125

def qualify(game,candidate,fixture,shader,route,home,idle):
    """Call only from a future authorized research-device qualification.

    Existing FSR route has already verified the physical GPU. This repeats
    exact provider parity under a stricter namespace, with fresh prefixes.
    The original game is read only by the existing isolated trial.
    """
    if not callable(idle) or not idle():raise Blocked("game active")
    if os.geteuid()==0:raise Blocked("non-root required")
    bwrap=trusted_bwrap()
    if bwrap is None or not Path("/dev/dri").is_dir():raise Blocked("namespace prerequisites")
    _,steam,exe,strategy,probe,environment=route
    if strategy!="direct":raise Blocked("nested runtime unqualified")
    home=Path(home)
    if not home.is_absolute() or home.resolve()!=home:raise Blocked("invalid home")
    hashes={LOADER:LOADER_HASH,PROVIDER:PROVIDER_HASH,"candidate":CANDIDATE}
    with tempfile.TemporaryDirectory(prefix=".deckbild-private-proton-",dir=home) as tmp:
        root=Path(tmp);baseline=None
        def run(fixture_path,shader_path,dll,prefix,extra):
            nonlocal baseline
            if not idle():raise Blocked("game active")
            backing=dll.parent;visible=backing.parent/"direct"
            if backing.parent.parent!=root:raise Blocked("unexpected trial directory")
            mode=backing.name
            if mode not in ("direct","forwarded"):raise Blocked("invalid trial mode")
            runtime=root/("runtime-"+mode);runtime.mkdir(mode=0o700)
            env=environment.copy()
            for k in ("DISPLAY","WAYLAND_DISPLAY","XAUTHORITY","DBUS_SESSION_BUS_ADDRESS",
                      "PULSE_SERVER","SSH_AUTH_SOCK","WINEPREFIX","WINESERVER","WINELOADER"):
                env.pop(k,None)
            env=context(runtime,steam,exe,strategy,env)
            env.update(HOME=str(runtime),XDG_CACHE_HOME=str(runtime/"cache"),
                       XDG_CONFIG_HOME=str(runtime/"config"),XDG_DATA_HOME=str(runtime/"data"),
                       XDG_RUNTIME_DIR=str(runtime/"xdg"))
            (runtime/"xdg").mkdir(mode=0o700)
            env.update({k:extra[k] for k in ("DECKBILD_PROVIDER_VERSION","DECKBILD_PHYSICAL_D3D12","DECKBILD_SESSION_FIXTURE","DECKBILD_METADATA_ONLY")})
            outer=layout(bwrap,runtime,visible,backing)
            init=init_command(steam,exe,strategy,probe)
            if init is None:raise Blocked("invalid Proton route")
            # Initialize ONLY the new AppId=0 private prefix via the already
            # qualified direct Proton path, before applying the read-only view.
            # Never grant a writable mount to the installed Proton distribution.
            rc=invoke(init,env,runtime/"init.log",80)
            if rc!=0:raise start_failure(mode,"prefix_init",rc,runtime/"init.log")
            if not idle():raise Blocked("game active")
            rc=invoke(outer+["/usr/bin/true"],env,runtime/"namespace.log",12)
            if rc!=0:raise start_failure(mode,"namespace_start",rc,runtime/"namespace.log")
            if not idle():raise Blocked("game active")
            receipt=runtime/"dispatch.receipt"
            args=["exec",win(receipt),win(fixture_path),win(shader_path),
                  win(visible/LOADER),win(visible/"output")]
            cmd=command(steam,exe,strategy,probe,args)
            if cmd is None:raise Blocked("invalid Proton command")
            rc=invoke(outer+cmd,env,runtime/"dispatch.log",90)
            raw=sample(receipt)
            exits=re.findall(rb"(?m)^probe_child_exit=(\d{1,10})\r?$",raw)
            actual=int(exits[0]) if len(exits)==1 else None
            if rc!=0 or actual!=0:
                if actual is None:raise start_failure(mode,"proton_start",rc,runtime/"dispatch.log")
                e=launch_diagnostic(mode,raw,rc,actual)
                raise NamespaceFailure(mode,e.diagnostic["stage"],rc,actual,"child_failed")
            if not idle():raise Blocked("game active")
            if mode=="direct":baseline=file_set(visible)
            elif baseline is None or baseline!=file_set(visible):raise TrialError(mode,"identity")
            return 0
        result=trial(game,candidate,fixture,shader,hashes,"auto",run,root)
        return {**result,"schema":"private-namespace-provider-research-v1",
                "scope":"copied_game_binaries_private_namespace_physical_d3d12",
                "original_fixture_unchanged":True,"actual_game_route":False,
                "installation_authorized":False,"runtime_approved":False}
