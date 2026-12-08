"""Fetch only the explicitly pinned next-review overlays, same private Contents route."""
import hashlib,os,stat,time,urllib.request
from pathlib import Path
from native_alpha_contents_fetch import API,opener,reason,check,DownloadFailure
from native_alpha_next_review import VARIANTS
from native_alpha_specialization_fetch import fetch_specialized
_PINS={
    "profile":("3ce4c23f53ea78d99a0e22e0bcd2dad74f32650c","5403df23a15af82303315359613d455ccfca2bde",VARIANTS["profile"]["size"],VARIANTS["profile"]["sha256"],"native-alpha-specialized-profile-overlay-v1/specialized-profile-overlay.zip"),
    "tile":("3d936cbf70874a44f1f60c55f0bb1d653a49b9c0","8ced2da9d270effac5b3fddb4b3a3a9f94322bd5",VARIANTS["tile"]["size"],VARIANTS["tile"]["sha256"],"native-alpha-residual-tile-overlay-v1/residual-tile-overlay.zip"),
    "pack-stem":("01869a759818f0c7f991c010455557e6d17379be","c7ad7b0ced7f35bd7c3c8c60927b4988f06f87b2",VARIANTS["pack_stem"]["size"],VARIANTS["pack_stem"]["sha256"],"native-alpha-pack-stem-overlay-v1/pack-stem-overlay.zip"),
}
def fetch_next(sync,root,cancelled,variant):
    ref,blob,size,sha,path=_PINS[variant]
    filename=path.rsplit("/",1)[1]
    check(any(spec["fetch_key"]==variant and spec["file"]==filename and spec["size"]==size and spec["sha256"]==sha for spec in VARIANTS.values()))
    root=Path(root);tmp=root/(filename+".part");phase="directory";owned=False
    try:
        st=root.lstat()
        check(stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and not st.st_mode&0o022)
        phase="connection";cfg=sync.config();check(cfg is not None and not cancelled.is_set())
        phase="repository";sync.verify_private(cfg)
        phase="chunk";check(sync.config()==cfg and not cancelled.is_set())
        req=urllib.request.Request(API+"/contents/"+path+"?ref="+ref,headers={"Authorization":"Bearer "+cfg["token"],"Accept":"application/vnd.github.raw+json","X-GitHub-Api-Version":"2022-11-28","User-Agent":"DeckBild-LAB-Private-Probe"})
        h=hashlib.sha256();b=hashlib.sha1(b"blob "+str(size).encode()+b"\0");n=0;deadline=time.monotonic()+90
        with opener().open(req,timeout=15) as response:
            check(response.status==200)
            fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600);owned=True
            with os.fdopen(fd,"wb") as out:
                while True:
                    check(not cancelled.is_set() and time.monotonic()<deadline)
                    chunk=response.read(1024*1024)
                    if not chunk:break
                    n+=len(chunk);check(n<=size)
                    h.update(chunk);b.update(chunk);out.write(chunk)
                phase="final";check(n==size and h.hexdigest()==sha and b.hexdigest()==blob and not cancelled.is_set() and sync.config()==cfg)
                out.flush();os.fsync(out.fileno());os.fchmod(out.fileno(),0o644)
        dest=root/filename;check(not dest.exists() and not dest.is_symlink())
        os.replace(tmp,dest);owned=False;return dest
    except Exception as e:
        why,http=reason(e)
        if cancelled.is_set():why,http="cancelled",0
        raise DownloadFailure(dict(stage=phase,reason=why,http_status=http,chunk=0 if phase=="chunk" else -1,release_reason="not_attempted",release_http_status=0)) from None
    finally:
        if owned:tmp.unlink(missing_ok=True)
