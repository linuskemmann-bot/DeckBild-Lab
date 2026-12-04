"""Read-only source inventory and private DX12 staging, research only.

No game launch, mount, production registration or writes to the original tree.
An isolated device receipt and current exact file hashes are prerequisites.
Copy only the selected directory; all other game paths stay outside this module.
"""
import contextlib,hashlib,os,stat,tempfile
from pathlib import Path
from native_loader_transaction import ORIGINAL,BACKUP,JOURNAL,TEMP,LOCK,valid_hash
from native_session_host import MARKER
MAX_FILES=4096
MAX_BYTES=4*1024**3
MAX_DEPTH=12
BLOCKED={BACKUP,JOURNAL,TEMP,LOCK,MARKER}
EXE="witcher3.exe"
PROVIDER="amd_fidelityfx_upscaler_dx12.dll"
class StageConflict(RuntimeError):pass

def require(v):
    if not v:raise StageConflict("private view staging conflict")

def identity(s):
    return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns,s.st_mode,s.st_nlink,s.st_uid)

def directory(fd):
    s=os.fstat(fd)
    require(stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and not s.st_mode&0o022)
    return s

def safe_name(n):
    return n not in (".","..") and n not in BLOCKED and not n.startswith(".deckbild-") and len(os.fsencode(n))<=255 and not any(ord(c)<32 or c in "\\:" for c in n)

def regular(fd):
    s=os.fstat(fd)
    require(stat.S_ISREG(s.st_mode) and s.st_uid==os.geteuid() and s.st_nlink==1 and not s.st_mode&0o7022)
    return s

def copy_file(fd,dest,limit):
    before=regular(fd);require(0<=before.st_size<=limit)
    h=hashlib.sha256();n=0
    with os.fdopen(os.dup(fd),"rb") as src:
        with dest.open("xb") if dest is not None else contextlib.nullcontext(None) as out:
            while True:
                data=src.read(1024*1024)
                if not data:break
                n+=len(data);require(n<=before.st_size)
                h.update(data)
                if out is not None:out.write(data)
    require(n==before.st_size and identity(regular(fd))==identity(before))
    if dest is not None:
        dest.chmod(0o600|(before.st_mode&0o100))
    return h.hexdigest(),n,identity(before)

def inventory(fd,dest=None):
    rows={};budget=[0,0]
    def walk(parent,relative,output,depth):
        require(depth<=MAX_DEPTH)
        initial=identity(directory(parent))
        names=sorted(os.listdir(parent))
        require(len(names)<=MAX_FILES)
        folded=set()
        for name in names:
            require(safe_name(name) and name.casefold() not in folded)
            folded.add(name.casefold())
            budget[0]+=1;require(budget[0]<=MAX_FILES)
            s=os.stat(name,dir_fd=parent,follow_symlinks=False)
            key=relative+(name,)
            if stat.S_ISDIR(s.st_mode):
                child=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=parent)
                try:
                    require(identity(directory(child))==identity(s))
                    out=output/name if output is not None else None
                    if out is not None:out.mkdir(mode=0o700)
                    rows[key]=("dir",identity(s))
                    walk(child,key,out,depth+1)
                finally:os.close(child)
            elif stat.S_ISREG(s.st_mode):
                child=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
                try:
                    require(identity(regular(child))==identity(s))
                    h,n,ident=copy_file(child,output/name if output is not None else None,MAX_BYTES-budget[1])
                    budget[1]+=n;rows[key]=("file",h,n,ident)
                finally:os.close(child)
            else:raise StageConflict("nonregular source")
            require(identity(os.stat(name,dir_fd=parent,follow_symlinks=False))==identity(s))
        require(identity(directory(parent))==initial and sorted(os.listdir(parent))==names)
    walk(fd,(),dest,0)
    return rows

@contextlib.contextmanager
def stage(plan,scratch,evidence):
    """Yield a private temporary directory; never register a live observer.

    Evidence is an advisory result of the trusted local receipt validator, not
    authorization. No game files are modified, even on a failed or stale plan.
    """
    require(type(evidence) is dict and evidence.get("status")=="matched" and evidence.get("isolated_device_parity") is True
            and evidence.get("runtime_approved") is False and evidence.get("installation_authorized") is False
            and evidence.get("exe_sha256")==plan.exe_sha and valid_hash(evidence.get("report_sha256")))
    folder=Path(plan.folder);scratch=Path(scratch);candidate=Path(plan.candidate)
    require(all(p.is_absolute() and p.resolve()==p for p in (folder,scratch,candidate)))
    require(scratch!=folder and folder not in scratch.parents and candidate.parent!=folder and folder not in candidate.parents)
    st=scratch.stat()
    require(stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and not st.st_mode&0o077)
    expected={EXE:plan.exe_sha,ORIGINAL:plan.loader_sha,PROVIDER:plan.provider_sha}
    require(all(valid_hash(h) for h in (*expected.values(),plan.candidate_sha)))
    fd=os.open(folder,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        initial=identity(directory(fd))
        with tempfile.TemporaryDirectory(prefix="private-dx12-",dir=scratch) as tmp:
            view=Path(tmp)/"view";view.mkdir(mode=0o700)
            rows=inventory(fd,view)
            for name,h in expected.items():
                row=rows.get((name,))
                require(row is not None and row[0]=="file" and row[1]==h)
            # Original loader is now exclusively a copied file in the view.
            (view/ORIGINAL).rename(view/BACKUP)
            source=os.open(candidate,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
            try:h,_,_=copy_file(source,view/ORIGINAL,128*1024**2)
            finally:os.close(source)
            require(h==plan.candidate_sha)
            require(rows==inventory(fd) and identity(directory(fd))==initial and identity(folder.stat())==initial)
            # Verify output bytes independently, including copied resources.
            for key,row in rows.items():
                if row[0]!="file":continue
                target=view.joinpath(*key) if key!=(ORIGINAL,) else view/BACKUP
                check=os.open(target,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
                try:actual,_,_=copy_file(check,None,row[2])
                finally:os.close(check)
                require(actual==row[1])
            yield view
    finally:os.close(fd)
