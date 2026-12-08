"""Restore only local graphics session values for the same non-root Steam user.
Never copy the entire Steam process environment or transmit session paths."""
import os,re,stat,hashlib
from pathlib import Path
KEYS={"DISPLAY","WAYLAND_DISPLAY","XAUTHORITY"}
def session_env(home,steam,uid,runtime,proc=Path("/proc")):
    # Decky supplies a deliberately minimal environment. Look only at the
    # installed Steam executable owned by the same UID.
    allowed={(steam/"ubuntu12_32/steam").resolve(),(steam/"ubuntu12_64/steam").resolve()}
    for p in proc.iterdir():
        if not p.name.isdigit():continue
        try:
            if p.stat().st_uid!=uid or (p/"exe").resolve(strict=True) not in allowed:continue
            with (p/"environ").open("rb") as f:raw=f.read(131072)
            values={}
            for item in raw.split(b"\0"):
                k,sep,v=item.partition(b"=")
                if sep and k in (b"DISPLAY",b"WAYLAND_DISPLAY",b"XAUTHORITY") and len(v)<=4096:
                    values[k.decode()]=v.decode("utf-8","strict")
            result={}
            display=values.get("DISPLAY","")
            match=re.fullmatch(r":([0-9]{1,3})(?:\.[0-9]{1,2})?",display)
            if match:
                x=Path("/tmp/.X11-unix")/("X"+match.group(1))
                if x.is_socket():result["DISPLAY"]=display
            wayland=values.get("WAYLAND_DISPLAY","")
            if re.fullmatch(r"wayland-[0-9]{1,3}",wayland) and runtime.is_dir():
                w=runtime/wayland
                if w.is_socket() and w.stat().st_uid==uid:result["WAYLAND_DISPLAY"]=wayland
            auth=values.get("XAUTHORITY","")
            if auth and "DISPLAY" in result:
                a=Path(auth)
                if a.is_absolute() and a.is_file() and a.stat().st_uid==uid and stat.S_ISREG(a.stat().st_mode):
                    resolved=a.resolve()
                    if resolved.is_relative_to(home) or resolved.is_relative_to(runtime) or resolved.is_relative_to(Path("/tmp")):
                        result["XAUTHORITY"]=str(resolved)
            if result:return result
        except (OSError,ValueError,UnicodeError):continue
    return {}
def graphics_env(env,steam,home,uid):
    out=env.copy();runtime=Path("/run/user")/str(uid)
    session=session_env(home,steam,uid,runtime)
    for k in KEYS:out.pop(k,None)
    out.update(session)
    # Native-only; no silent builtin/WineD3D fallback. The selected Proton
    # distribution supplies these DLLs through its own private prefix setup.
    out["WINEDLLOVERRIDES"]="dxgi,d3d12,d3d12core=n"
    out["DXVK_LOG_LEVEL"]="info"
    out["VKD3D_DEBUG"]="warn"
    return out,{"display": "DISPLAY" in session,"wayland":"WAYLAND_DISPLAY" in session,"xauthority":"XAUTHORITY" in session,"native_only":True}
def prefix_dlls(prefix,proton):
    """Check that private prefix DLLs match that Proton's native files.
    Hash comparison stays local; report only true/false per DLL."""
    root=proton.parent
    out={}
    for name,folder in (("dxgi","dxvk"),("d3d12","vkd3d-proton"),("d3d12core","vkd3d-proton")):
        dest=prefix/"pfx/drive_c/windows/system32"/(name+".dll")
        def hash_file(p):
            if not p.is_file() or p.stat().st_size>64*1024*1024:return None
            h=hashlib.sha256()
            with p.open("rb") as f:
                for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
            return h.digest()
        expected=None
        for lib in ("files/lib64","files/lib","dist/lib64","dist/lib"):
            p=root/lib/"wine"/folder/(name+".dll")
            # Newer layouts use architecture directories.
            for c in (p,p.parent/"x86_64-windows"/p.name):
                if c.is_file():
                    expected=hash_file(c);break
            if expected:break
        actual=hash_file(dest)
        out[name+"_match"]=bool(expected and actual==expected)
    return out
def canonical_graphics(g):
    if not isinstance(g,dict):raise ValueError("graphics")
    out={}
    for k in ("display","wayland","xauthority","native_only","dxgi_match","d3d12_match","d3d12core_match"):
        if k in g:
            if type(g[k]) is not bool:raise ValueError(k)
            out[k]=g[k]
    return out
