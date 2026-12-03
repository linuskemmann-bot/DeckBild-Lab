"""Explicitly authorized, metadata-only FFX observer host for research.

Requires a trusted local qualification manifest and a previously installed
candidate. This module cannot install or change a DLL, or enable a renderer.
No production constructor registers this producer. Same-user cooperating
host only; no protection against a malicious same-user process is claimed.
"""
import os,stat,re,hashlib
from pathlib import Path
from native_route import probe,file_identity,MAX_MAP
from render_inventory import process_start
from adapter_discovery import inspect_witcher
from qualify_ffx_forwarder import qualify
from native_session_host import HostSession,Conflict
LOADER="amd_fidelityfx_loader_dx12.dll"
ORIGINAL="DeckBildNativeOriginal.dll"
PROVIDER="amd_fidelityfx_upscaler_dx12.dll"
NAMES=("witcher3.exe",LOADER,ORIGINAL,PROVIDER)
def require(ok):
    if not ok:raise Conflict("qualified FFX host unavailable")
def fingerprint(path,uid):
    s=path.lstat()
    require(stat.S_ISREG(s.st_mode) and s.st_uid==uid and s.st_nlink==1 and not s.st_mode&0o022)
    return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
def digest(path,uid):
    a=fingerprint(path,uid)
    require(0<a[2]<=512*1024*1024)
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        s=os.fstat(f.fileno())
        require((s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)==a)
        h=hashlib.sha256()
        remaining=a[2]
        while remaining:
            data=f.read(min(remaining,1024*1024));require(bool(data));h.update(data);remaining-=len(data)
        require(not f.read(1))
    require(fingerprint(path,uid)==a)
    return h.hexdigest(),a
def mapped_ids(raw):
    require(type(raw) is bytes and len(raw)<=MAX_MAP)
    ids=set()
    for line in raw.splitlines():
        p=line.split(None,5)
        if len(p)!=6 or not p[5].startswith(b"/") or p[5].endswith(b" (deleted)"):continue
        try:
            major,minor=(int(v,16) for v in p[3].split(b":"))
            inode=int(p[4])
            if inode>0:ids.add((major,minor,inode))
        except (ValueError,TypeError):continue
    return ids
class QualifiedFFXProducer:
    def __init__(self,home,folder,hashes,authorized,proc=Path("/proc")):
        self.home=Path(home);self.folder=Path(folder);self.proc=Path(proc);self.uid=os.geteuid()
        require(type(hashes) is dict and set(hashes)==set(NAMES) and
                all(type(v) is str and re.fullmatch(r"[a-f0-9]{64}",v) for v in hashes.values()))
        require(callable(authorized))
        self.hashes=dict(hashes);self.authorized=authorized
        self.session=None;self.identity=None;self.fingerprints=None;self.run=None
    def allowed(self):
        return self.authorized() is True
    def files_unchanged(self):
        return self.fingerprints is not None and all(fingerprint(self.folder/n,self.uid)==self.fingerprints[n] for n in NAMES)
    def runtime(self):
        matches=[]
        def capture(p,raw,owner):
            if owner!=self.uid:return
            start=process_start(p)
            if start is None:return
            ids=mapped_ids(raw)
            if all(file_identity(self.folder/n) in ids for n in NAMES) and process_start(p)==start:
                matches.append((p.name,start))
        route=probe(self.home,proc=self.proc,uid=self.uid,on_match=capture)
        if route["state"]!="mapped_game" or route["api"]!="dx12" or len(matches)!=1:return None
        return matches[0]
    def guard(self):
        try:return self.allowed() and self.files_unchanged() and self.runtime()==self.identity and self.identity is not None
        except (OSError,ValueError,TypeError,Conflict):return False
    def final_guard(self):
        # After exit the old process can no longer write. Refuse an observed
        # different game process or a PID reused with different start time.
        try:
            if not self.allowed() or not self.files_unchanged() or self.identity is None:return False
            if self.runtime()==self.identity:return True
            return not (self.proc/self.identity[0]).exists() and probe(self.home,proc=self.proc,uid=self.uid)["state"]=="not_observed"
        except (OSError,ValueError,TypeError,Conflict):return False
    def begin(self,run,selection):
        if self.session is not None:return None
        if not self.allowed() or selection.get("app_id")!=292030 or selection.get("scale")!="stock":return None
        info=inspect_witcher(self.home,include_paths=True)
        targets=[Path(t["folder"]) for t in info.get("targets",[]) if t["mode"]=="DX12"]
        if info.get("state")!="found" or targets!=[self.folder] or self.folder.resolve()!=self.folder:return None
        try:
            # Hash local files only. A matching export surface is necessary,
            # never sufficient for game ABI / graphics parity qualification.
            identity=self.runtime()
            if identity is None:return None
            self.fingerprints={}
            for n in NAMES:
                h,f=digest(self.folder/n,self.uid)
                require(h==self.hashes[n]);self.fingerprints[n]=f
            q=qualify(self.folder/ORIGINAL,self.folder/LOADER)
            require(q["original_sha256"]==self.hashes[ORIGINAL] and q["candidate_sha256"]==self.hashes[LOADER])
            self.identity=identity;require(self.guard())
            s=HostSession(self.folder,run,self.uid,self.guard)
            s.__enter__()
            try:s.begin(True)
            except BaseException:
                try:
                    if s.marker_identity is not None:s.revoke()
                finally:s.__exit__(None,None,None)
                raise
            self.session=s;self.run=run
            return s
        except (OSError,ValueError,TypeError,Conflict):return None
    def freeze(self,lease):
        require(lease is self.session and self.session is not None)
        if not self.final_guard():
            lease.revoke()
            raise Conflict("runtime identity lost")
        lease.verify=self.final_guard
        return lease.stop()
    def close(self,lease):
        require(lease is self.session and self.session is not None)
        lease.revoke();lease.__exit__(None,None,None)
        self.session=None;self.identity=None;self.fingerprints=None;self.run=None
