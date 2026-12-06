"""Fetch only the immutable owner-private hardware archive after explicit probe start."""
import hashlib,os,ssl,stat,time,urllib.error,urllib.parse,urllib.request
from pathlib import Path
from observation_sync import REPO,REPO_ID,NoRedirect
from native_alpha_probe_package import ARCHIVE_SHA,ARCHIVE_SIZE
RELEASE_ID=471562335
ASSET_ID=842675258
TAG="native-alpha-hardware-review-v1"
API="https://api.github.com/repos/"+REPO
ALLOWED_HOSTS={"release-assets.githubusercontent.com","objects.githubusercontent.com"}
def require(ok):
    if not ok:raise ValueError("private native archive verification failed")
def redirect_url(url):
    u=urllib.parse.urlsplit(url)
    require(u.scheme=="https" and u.hostname in ALLOWED_HOSTS and u.netloc==u.hostname and not u.fragment and u.path.startswith("/"))
    return url
def opener():
    return urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
def fetch(sync,root,cancelled):
    root=Path(root)
    st=root.lstat()
    require(stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and not st.st_mode&0o022)
    require(not cancelled.is_set())
    cfg=sync.config();require(cfg is not None)
    sync.verify_private(cfg)
    rel=sync.request(cfg,"GET","/releases/"+str(RELEASE_ID))
    require(rel.get("id")==RELEASE_ID and rel.get("tag_name")==TAG and rel.get("draft") is False and rel.get("prerelease") is True)
    assets=rel.get("assets");require(type(assets) is list and len(assets)==1)
    a=assets[0];require(a.get("id")==ASSET_ID and a.get("name")=="hardware-review.zip" and a.get("size")==ARCHIVE_SIZE and a.get("digest")=="sha256:"+ARCHIVE_SHA and a.get("state")=="uploaded")
    require(sync.config()==cfg and not cancelled.is_set())
    req=urllib.request.Request(API+"/releases/assets/"+str(ASSET_ID),headers={"Authorization":"Bearer "+cfg["token"],"Accept":"application/octet-stream","X-GitHub-Api-Version":"2022-11-28","User-Agent":"DeckBild-LAB-Private-Probe"})
    op=opener()
    try:response=op.open(req,timeout=10)
    except urllib.error.HTTPError as e:
        try:
            require(e.code in (301,302,303,307,308))
            url=redirect_url(e.headers.get("Location",""))
        finally:e.close()
        # A signed URL is a short-lived bearer credential. Never store/log it
        # and never forward the GitHub token to another origin.
        require(not cancelled.is_set())
        response=op.open(urllib.request.Request(url,headers={"Accept":"application/octet-stream","User-Agent":"DeckBild-LAB-Private-Probe"}),timeout=10)
    tmp=root/"download.part";dest=root/"hardware-review.zip"
    start=time.monotonic();n=0;h=hashlib.sha256()
    try:
        with response:
            require(response.status==200)
            length=response.headers.get("Content-Length")
            if length is not None:require(length.isdecimal() and int(length)==ARCHIVE_SIZE)
            fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
            with os.fdopen(fd,"wb") as out:
                while True:
                    require(not cancelled.is_set() and time.monotonic()-start<180)
                    chunk=response.read(1024*1024)
                    if not chunk:break
                    n+=len(chunk);require(n<=ARCHIVE_SIZE)
                    h.update(chunk);out.write(chunk)
                require(n==ARCHIVE_SIZE and h.hexdigest()==ARCHIVE_SHA and not cancelled.is_set())
                out.flush();os.fsync(out.fileno());os.fchmod(out.fileno(),0o644)
        require(not dest.exists() and not dest.is_symlink())
        os.replace(tmp,dest)
        return dest
    finally:tmp.unlink(missing_ok=True)
