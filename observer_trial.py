"""Opt-in FFX trial preparation, research only.

No CLI mutator, no automatic plugin registration, no game launch. The owning
host must serialize game launch/install and provide a live exclusive lease.
A cooperating lock cannot prevent Steam itself from updating/launching a game.
An ABI match alone never qualifies an unknown original or provider binary.
"""
import os,stat,hashlib
from dataclasses import dataclass
from pathlib import Path
from adapter_discovery import inspect_witcher
from native_route import probe
from qualified_ffx_producer import QualifiedFFXProducer,digest
from qualify_ffx_forwarder import qualify
from native_loader_transaction import Transaction,Conflict,valid_hash,ORIGINAL,BACKUP,JOURNAL,TEMP,LIMIT
from native_session_host import MARKER

EXE="witcher3.exe"
PROVIDER="amd_fidelityfx_upscaler_dx12.dll"
CANDIDATE_SCHEMA="ffx-observer-sdk-candidate-v1"
@dataclass(frozen=True)
class Plan:
    home:Path
    folder:Path
    candidate:Path
    exe_sha:str
    loader_sha:str
    provider_sha:str
    candidate_sha:str
    sdk_exact:bool

def require(ok):
    if not ok:raise Conflict("FFX trial qualification conflict")
def exists(p):return p.exists() or p.is_symlink()
def candidate_manifest(m):
    require(type(m) is dict and set(m)=={"schema","candidate_sha256","original_sha256","provider_sha256","qualification_run"} and m["schema"]==CANDIDATE_SCHEMA)
    require(all(valid_hash(m[k]) for k in ("candidate_sha256","original_sha256","provider_sha256")))
    require(type(m["qualification_run"]) is int and m["qualification_run"]>0)
    return dict(m)
def selected_folder(home):
    info=inspect_witcher(home,include_paths=True)
    require(info.get("state")=="found")
    targets=[t for t in info.get("targets",[]) if t["mode"]=="DX12"]
    require(len(targets)==1)
    target=targets[0]
    # Do not qualify unknown proxy/mod combinations automatically.
    require(not target.get("proxies") and not target.get("addon_present"))
    folder=Path(target["folder"])
    s=folder.lstat()
    require(folder.resolve()==folder and stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and not s.st_mode&0o022)
    return folder
def preflight(home,candidate,manifest):
    """Read-only; safe while game running. Local hashes never uploaded here."""
    m=candidate_manifest(manifest);home=Path(home);candidate=Path(candidate)
    folder=selected_folder(home)
    require(candidate.is_absolute() and candidate.resolve()==candidate and candidate.parent!=folder)
    require(not any(exists(folder/n) for n in (BACKUP,JOURNAL,TEMP,MARKER)))
    uid=os.geteuid()
    exe=digest(folder/EXE,uid)[0]
    loader=digest(folder/ORIGINAL,uid)[0]
    provider=digest(folder/PROVIDER,uid)[0]
    cand=digest(candidate,uid)[0]
    require(cand==m["candidate_sha256"])
    q=qualify(folder/ORIGINAL,candidate)
    require(q["candidate_sha256"]==cand and q["original_sha256"]==loader)
    return Plan(home,folder,candidate,exe,loader,provider,cand,
                loader==m["original_sha256"] and provider==m["provider_sha256"])
def status(plan):
    return {"abi_equal":True,"sdk_exact":plan.sdk_exact,
            "game_qualified":False,"physical_test_needed":True}
def safe_idle(plan,exclusive,proc):
    # A true external launch/install lease is mandatory. /proc absence alone
    # does not authorize file changes. Unavailable/ambiguous is not idle.
    try:
        return (callable(exclusive) and exclusive() is True and selected_folder(plan.home)==plan.folder
                and probe(plan.home,proc=proc,uid=os.geteuid())["state"]=="not_observed")
    except (OSError,ValueError,TypeError,Conflict):return False
def read_candidate(path,expected):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        s=os.fstat(f.fileno())
        require(stat.S_ISREG(s.st_mode) and s.st_uid==os.geteuid() and s.st_nlink==1 and not s.st_mode&0o022 and 0<s.st_size<=LIMIT)
        data=f.read(LIMIT+1)
        require(len(data)==s.st_size and hashlib.sha256(data).hexdigest()==expected)
        return data
def install(plan,manifest,authorized,exclusive,proc=Path("/proc")):
    """Only explicit authorized owner with a tested original/provider pair.

    Unknown game build remains read-only. The caller must persist the plan in
    its durable private journal before installation and keep launch lease held.
    """
    require(callable(authorized) and authorized() is True and plan.sdk_exact)
    guard=lambda:authorized() is True and safe_idle(plan,exclusive,proc)
    require(guard())
    with Transaction(plan.folder,guard) as t:
        require(preflight(plan.home,plan.candidate,manifest)==plan)
        raw=read_candidate(plan.candidate,plan.candidate_sha)
        return t.install(raw,plan.loader_sha,plan.candidate_sha,consent=True)
def restore(plan,exclusive,proc=Path("/proc")):
    """Revocation/restore does not depend on continued measurement consent."""
    guard=lambda:safe_idle(plan,exclusive,proc)
    require(guard())
    with Transaction(plan.folder,guard) as t:
        r=t.record()
        if r is not None:require(r["original"]==plan.loader_sha and r["proxy"]==plan.candidate_sha)
        require(not exists(plan.folder/MARKER))
        return t.restore()
def producer(plan,authorized,proc=Path("/proc")):
    # Called only by trusted host construction after explicit installation.
    # No producer is created for the unqualified or original stock path.
    require(plan.sdk_exact and callable(authorized) and authorized() is True)
    def guard():
        if authorized() is not True:return False
        # Read the durable transaction identity, never acquire a mutation lock
        # or write anything on the running-game path.
        try:
            p=plan.folder/JOURNAL
            fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
            import json
            with os.fdopen(fd,"rb") as f:
                s=os.fstat(f.fileno())
                if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.geteuid() or s.st_nlink!=1 or s.st_size>1024:return False
                raw=f.read(1025)
            if len(raw)>1024:return False
            r=json.loads(raw)
            return r=={"schema":1,"original":plan.loader_sha,"proxy":plan.candidate_sha}
        except (OSError,ValueError,TypeError):return False
    require(guard())
    hashes={EXE:plan.exe_sha,ORIGINAL:plan.candidate_sha,BACKUP:plan.loader_sha,PROVIDER:plan.provider_sha}
    return QualifiedFFXProducer(plan.home,plan.folder,hashes,guard,proc)
