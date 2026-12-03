"""Research-only identity guard for a process in a private DX12 mount view.

No scanning by process name, no marker creation, no launch and no permission
grant. The caller must own the child PID and provide the pinned staging plan.
If procfs namespace visibility is denied, refuse observation, not fallback.
"""
import os,stat
from dataclasses import dataclass
from pathlib import Path
from native_route import MAX_MAP,file_identity
from qualified_ffx_producer import NAMES,digest,mapped_ids,fingerprint
from render_inventory import process_start

@dataclass(frozen=True)
class Identity:
    pid:int
    start:int
    namespace:str

def namespace(p):
    value=os.readlink(p/"ns"/"mnt")
    if not value.startswith("mnt:[") or not value.endswith("]") or not value[5:-1].isdigit():
        raise ValueError("namespace identity")
    return value

def capture(pid,view,visible,hashes,proc=Path("/proc"),host_namespace=None):
    """Return a local opaque identity or None; never expose paths via reports."""
    try:
        uid=os.geteuid()
        if type(pid) is not int or pid<=1 or set(hashes)!=set(NAMES):return None
        view,visible,proc=map(Path,(view,visible,proc))
        if not (view.is_absolute() and visible.is_absolute() and view.resolve()==view
                and visible.resolve()==visible and view!=visible):return None
        if host_namespace is None:host_namespace=namespace(proc/"self")
        p=proc/str(pid)
        if p.stat().st_uid!=uid:return None
        start=process_start(p);ns=namespace(p)
        if start is None or start<=0 or ns==host_namespace:return None
        expected={};files={}
        for name in NAMES:
            source=view/name
            h,fp=digest(source,uid)
            if h!=hashes[name]:return None
            expected[name]=file_identity(source);files[name]=fp
            if expected[name] is None:return None
            # Verify what the child can actually see, not merely a path string
            # in /proc/maps. Private file copies must match by device/inode.
            visible_file=p/"root"/visible.relative_to("/")/name
            if file_identity(visible_file)!=expected[name]:return None
        if len(set(expected.values()))!=len(NAMES):return None
        with (p/"maps").open("rb") as f:raw=f.read(MAX_MAP+1)
        if len(raw)>MAX_MAP or not set(expected.values())<=mapped_ids(raw):return None
        if p.stat().st_uid!=uid or process_start(p)!=start or namespace(p)!=ns:return None
        for name in NAMES:
            if fingerprint(view/name,uid)!=files[name]:return None
            if file_identity(p/"root"/visible.relative_to("/")/name)!=expected[name]:return None
        return Identity(pid,start,ns)
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,AttributeError):return None

def still_owned(identity,view,visible,hashes,proc=Path("/proc"),host_namespace=None):
    return isinstance(identity,Identity) and capture(identity.pid,view,visible,hashes,proc,host_namespace)==identity
