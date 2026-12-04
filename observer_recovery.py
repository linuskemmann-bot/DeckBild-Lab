"""Advisory, read-only recovery classification for a pinned observer plan.

No lock creation, no mutation and no claim of exclusive Steam ownership.
A snapshot can become stale; the actual rollback must revalidate under a
real external launch/install lease. All results are fixed status codes.
"""
import os,stat
from pathlib import Path
from native_loader_transaction import Transaction,Conflict,valid_hash,ORIGINAL,BACKUP,TEMP,JOURNAL
from native_session_host import MARKER

def classify(active,backup,temp,journal,expected_original,expected_proxy,marker=False):
    if not (valid_hash(expected_original) and valid_hash(expected_proxy) and expected_original!=expected_proxy):
        raise ValueError("invalid expected identities")
    out={"status":"conflict","reason":"unknown_files","mutation_allowed":False,
         "requires_exclusive_lease":True,"original_restored":False}
    if marker:
        out["reason"]="session_marker_present";return out
    if journal is None:
        if active==expected_original and backup is None and temp is None:
            out.update(status="clean",reason="original_present",original_restored=True)
        return out
    if journal!={"schema":1,"original":expected_original,"proxy":expected_proxy}:
        out["reason"]="journal_identity_mismatch";return out
    if active==expected_original:
        if backup not in (None,expected_original) or temp not in (None,expected_proxy):
            return out
        if temp is not None and backup is None:
            out["reason"]="unexpected_staging_order";return out
        out.update(status="recovery_required",
                   reason="staged" if temp is not None else "backup_ready" if backup is not None else "journal_only",
                   original_restored=True)
        return out
    if active==expected_proxy and backup==expected_original and temp is None:
        out.update(status="recovery_required",reason="observer_installed")
        return out
    if active is None:
        out["reason"]="original_missing"
    elif active==expected_proxy:
        out["reason"]="backup_missing_or_changed"
    return out

def inspect(folder,original,proxy):
    # This function deliberately does not call Transaction.__enter__: even a
    # read-only scan must not create the transaction lock in the game folder.
    p=Path(folder)
    t=Transaction(p,None)
    try:
        if not p.is_absolute() or p.resolve()!=p:raise Conflict("unsafe folder")
        t.fd=os.open(p,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        st=os.fstat(t.fd)
        if st.st_uid!=os.geteuid() or st.st_mode&0o022:raise Conflict("unsafe folder")
        def snapshot():
            try:os.stat(MARKER,dir_fd=t.fd,follow_symlinks=False);marker=True
            except FileNotFoundError:marker=False
            return (t.digest(ORIGINAL),t.digest(BACKUP),t.digest(TEMP),t.record(),marker)
        a=snapshot();b=snapshot()
        now=p.stat()
        if a!=b or (now.st_dev,now.st_ino)!=(st.st_dev,st.st_ino):
            raise Conflict("unstable snapshot")
        return classify(*a[:4],original,proxy,marker=a[4])
    except (OSError,ValueError,TypeError,Conflict):
        return {"status":"conflict","reason":"unreadable_or_unstable",
                "mutation_allowed":False,"requires_exclusive_lease":True,"original_restored":False}
    finally:
        if t.fd is not None:os.close(t.fd);t.fd=None

def restore_verified(folder,original,proxy,exclusive):
    # No consent to install is implied; this restores a known prior transaction
    # only. Caller must supply a trusted, externally enforced lease, never an
    # idle-process predicate. No such production caller is registered.
    verdict=inspect(folder,original,proxy)
    if verdict["status"]=="clean":return "absent"
    if verdict["status"]!="recovery_required":raise Conflict("recovery blocked")
    if not callable(exclusive) or exclusive() is not True:raise Conflict("lease required")
    with Transaction(folder,exclusive) as t:
        j=t.record()
        if j!={"schema":1,"original":original,"proxy":proxy}:raise Conflict("journal changed")
        try:os.stat(MARKER,dir_fd=t.fd,follow_symlinks=False)
        except FileNotFoundError:pass
        else:raise Conflict("session marker present")
        state=classify(t.digest(ORIGINAL),t.digest(BACKUP),t.digest(TEMP),j,original,proxy)
        if state["status"]!="recovery_required":raise Conflict("recovery changed")
        return t.restore()
