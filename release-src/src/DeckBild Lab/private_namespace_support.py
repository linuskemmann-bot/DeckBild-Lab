"""Private Wine socket directory; no host runtime write access."""
import os
from pathlib import Path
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

