"""Immutable private Contents transport. No credentials outside api.github.com."""
import base64,hashlib,json,os,re,ssl,stat,time,urllib.error,urllib.request
from pathlib import Path
from observation_sync import REPO,NoRedirect
from native_alpha_probe_package import ARCHIVE_SHA,ARCHIVE_SIZE
from native_alpha_private_fetch import fetch as release_fetch
REF="8acdcc8a539152306c008af0029710a0e04d8e18"
MANIFEST_SHA="515874353e2532fdc86849db2053efcb31e1556660196f140fdd810946a5d1ce"
API="https://api.github.com/repos/"+REPO
PREFIX="/contents/native-alpha-payload-v1/"
STAGES={"directory","connection","repository","manifest","chunk","final","release"}
REASONS={"http","timeout","network","filesystem","integrity","cancelled","other"}
def check(ok):
    if not ok:raise ValueError("private contents integrity")
def canonical_download(d):
    check(type(d) is dict and set(d)=={"stage","reason","http_status","chunk","release_reason","release_http_status"})
    check(d["stage"] in STAGES and d["reason"] in REASONS)
    check(d["release_reason"] in REASONS|{"not_attempted"})
    check(type(d["chunk"]) is int and -1<=d["chunk"]<=14)
    for k in ("http_status","release_http_status"):check(type(d[k]) is int and (d[k]==0 or 100<=d[k]<=599))
    return dict(d)
def reason(e):
    if isinstance(e,urllib.error.HTTPError):return "http",e.code if 100<=e.code<=599 else 0
    if isinstance(e,TimeoutError):return "timeout",0
    if isinstance(e,urllib.error.URLError):return "network",0
    if isinstance(e,OSError):return "filesystem",0
    if isinstance(e,(ValueError,TypeError,KeyError)):return "integrity",0
    return "other",0
class DownloadFailure(ValueError):
    def __init__(self,diagnostic):
        self.diagnostic=canonical_download(diagnostic)
        super().__init__("private download failed")
def opener():
    context=ssl.create_default_context()
    for path in ("/etc/ssl/certs/ca-certificates.crt","/etc/ssl/cert.pem","/etc/pki/tls/certs/ca-bundle.crt"):
        if os.path.isfile(path):
            context.load_verify_locations(cafile=path);break
    return urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),urllib.request.HTTPSHandler(context=context))
def manifest(raw):
    check(hashlib.sha256(raw).hexdigest()==MANIFEST_SHA)
    m=json.loads(raw)
    check(type(m) is dict and set(m)=={"schema","sha256","size","chunks"})
    check(m["schema"]=="native-alpha-private-contents-v1" and m["sha256"]==ARCHIVE_SHA and m["size"]==ARCHIVE_SIZE)
    chunks=m["chunks"]
    check(type(chunks) is list and len(chunks)==15)
    for i,c in enumerate(chunks):
        check(type(c) is dict and set(c)=={"name","size","sha256","blob"})
        check(c["name"]==f"part-{i:02d}.bin" and c["size"]==(8388608 if i<14 else ARCHIVE_SIZE-14*8388608))
        check(re.fullmatch(r"[a-f0-9]{64}",c["sha256"]) and re.fullmatch(r"[a-f0-9]{40}",c["blob"]))
    return chunks
def fetch_contents(sync,root,cancelled):
    root=Path(root);phase="directory";index=-1;tmp=root/"contents.part"
    deadline=time.monotonic()+300
    try:
        st=root.lstat()
        check(stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and not st.st_mode&0o022)
        phase="connection";cfg=sync.config();check(cfg is not None and not cancelled.is_set())
        phase="repository";sync.verify_private(cfg)
        phase="manifest";reply=sync.request(cfg,"GET",PREFIX+"manifest.json?ref="+REF)
        check(reply.get("type")=="file" and reply.get("encoding")=="base64")
        raw=base64.b64decode(reply["content"].replace("\n",""),validate=True)
        chunks=manifest(raw)
        op=opener();h=hashlib.sha256();n=0
        fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"wb") as out:
            for index,c in enumerate(chunks):
                phase="chunk";check(not cancelled.is_set() and sync.config()==cfg and time.monotonic()<deadline)
                req=urllib.request.Request(API+PREFIX+c["name"]+"?ref="+REF,headers={"Authorization":"Bearer "+cfg["token"],"Accept":"application/vnd.github.raw+json","X-GitHub-Api-Version":"2022-11-28","User-Agent":"DeckBild-LAB-Private-Probe"})
                part=hashlib.sha256();blob=hashlib.sha1(b"blob "+str(c["size"]).encode()+b"\0");size=0
                with op.open(req,timeout=15) as response:
                    check(response.status==200)
                    while True:
                        check(not cancelled.is_set() and time.monotonic()<deadline)
                        b=response.read(1024*1024)
                        if not b:break
                        size+=len(b);n+=len(b);check(size<=c["size"] and n<=ARCHIVE_SIZE)
                        part.update(b);blob.update(b);h.update(b);out.write(b)
                check(size==c["size"] and part.hexdigest()==c["sha256"] and blob.hexdigest()==c["blob"])
            phase="final";check(n==ARCHIVE_SIZE and h.hexdigest()==ARCHIVE_SHA and not cancelled.is_set())
            out.flush();os.fsync(out.fileno());os.fchmod(out.fileno(),0o644)
        dest=root/"hardware-review.zip";check(not dest.exists() and not dest.is_symlink())
        os.replace(tmp,dest);return dest
    except Exception as e:
        why,http=reason(e)
        if cancelled.is_set():why,http="cancelled",0
        raise DownloadFailure(dict(stage=phase,reason=why,http_status=http,chunk=index,release_reason="not_attempted",release_http_status=0)) from None
    finally:tmp.unlink(missing_ok=True)
def fetch_any(sync,root,cancelled):
    try:return fetch_contents(sync,root,cancelled)
    except DownloadFailure as e:
        d=e.diagnostic
        # Never route around a failed repository/credential/directory guard.
        if cancelled.is_set() or d["stage"] in ("directory","connection","repository"):raise
        try:return release_fetch(sync,root,cancelled)
        except Exception as other:
            why,http=reason(other)
            if cancelled.is_set():why,http="cancelled",0
            raise DownloadFailure(dict(d,release_reason=why,release_http_status=http)) from None
