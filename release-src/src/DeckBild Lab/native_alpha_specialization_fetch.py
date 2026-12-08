"""Read the pinned private specialization overlay via the existing Contents route."""
import hashlib,os,stat,time,urllib.request
from pathlib import Path
from native_alpha_contents_fetch import API,opener,reason,check,DownloadFailure
from native_alpha_specialization import OVERLAY_SIZE,OVERLAY_SHA
REF="e635f44e821282f88be5d627dedb63ae3a8cc016"
BLOB="9bd71523bc564cee97647210d9d061dde721c225"
PATH="/contents/native-alpha-specialization-overlay-v1/specialization-overlay.zip"
def fetch_specialized(sync,root,cancelled):
    root=Path(root);tmp=root/"specialization-overlay.part";phase="directory";owned=False
    try:
        st=root.lstat()
        check(stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and not st.st_mode&0o022)
        phase="connection";cfg=sync.config();check(cfg is not None and not cancelled.is_set())
        phase="repository";sync.verify_private(cfg)
        phase="chunk";check(sync.config()==cfg and not cancelled.is_set())
        req=urllib.request.Request(API+PATH+"?ref="+REF,headers={"Authorization":"Bearer "+cfg["token"],"Accept":"application/vnd.github.raw+json","X-GitHub-Api-Version":"2022-11-28","User-Agent":"DeckBild-LAB-Private-Probe"})
        h=hashlib.sha256();b=hashlib.sha1(b"blob "+str(OVERLAY_SIZE).encode()+b"\0");n=0;deadline=time.monotonic()+90
        with opener().open(req,timeout=15) as response:
            check(response.status==200)
            fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600);owned=True
            with os.fdopen(fd,"wb") as out:
                while True:
                    check(not cancelled.is_set() and time.monotonic()<deadline)
                    chunk=response.read(1024*1024)
                    if not chunk:break
                    n+=len(chunk);check(n<=OVERLAY_SIZE)
                    h.update(chunk);b.update(chunk);out.write(chunk)
                phase="final";check(n==OVERLAY_SIZE and h.hexdigest()==OVERLAY_SHA and b.hexdigest()==BLOB and not cancelled.is_set() and sync.config()==cfg)
                out.flush();os.fsync(out.fileno());os.fchmod(out.fileno(),0o644)
        dest=root/"specialization-overlay.zip";check(not dest.exists() and not dest.is_symlink())
        os.replace(tmp,dest);owned=False;return dest
    except Exception as e:
        why,http=reason(e)
        if cancelled.is_set():why,http="cancelled",0
        raise DownloadFailure(dict(stage=phase,reason=why,http_status=http,chunk=0 if phase=="chunk" else -1,release_reason="not_attempted",release_http_status=0)) from None
    finally:
        if owned:tmp.unlink(missing_ok=True)
