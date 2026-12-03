"""Research-only host session lifecycle for an already qualified passive FFX producer.

This is not invoked by stock Lab. A DeckBild-owned host must supply its verified
installation/runtime lease and explicit authorization. Never install a DLL or
select an upscaler here. All filenames are fixed and data remain local until the
canonical Lab envelope is persisted. Same-user cooperating host is the trust
boundary, not an attacker-resistant sandbox.
"""
import os,re,stat
from pathlib import Path
from native_dispatch_receipt import parse,LIMIT
from native_render_evidence import empty,canonical
from semantic_session_receipt import parse as parse_semantic,LIMIT as SEMANTIC_LIMIT
MARKER=".deckbild-native-session"
class Conflict(RuntimeError):pass
def require(ok):
    if not ok:raise Conflict("native session ownership conflict")
class HostSession:
    def __init__(self,folder,run,uid,verified_host):
        require(type(run) is str and re.fullmatch(r"[a-f0-9]{32}",run))
        require(type(uid) is int and uid==os.geteuid() and callable(verified_host))
        self.folder=Path(folder);self.run=run;self.uid=uid;self.verify=verified_host
        self.fd=None;self.marker_identity=None;self.frozen=None
        self.filename=".deckbild-native-"+run+".jsonl"
        self.semantic_filename=".deckbild-semantic-"+run+".jsonl"
    def __enter__(self):
        self.fd=os.open(self.folder,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        st=os.fstat(self.fd)
        try:require(st.st_uid==self.uid and not st.st_mode&0o022)
        except BaseException:self.__exit__(None,None,None);raise
        return self
    def __exit__(self,*_):
        # Never silently remove a marker after an ambiguous failure. A host
        # can explicitly recover the owned run using its durable journal.
        if self.fd is not None:os.close(self.fd);self.fd=None
    def guard(self):
        require(self.fd is not None and self.verify() is True)
    def read(self,name,limit):
        try:fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=self.fd)
        except FileNotFoundError:return None,None
        with os.fdopen(fd,"rb") as f:
            s=os.fstat(f.fileno())
            require(stat.S_ISREG(s.st_mode) and s.st_uid==self.uid and s.st_nlink==1 and s.st_size<=limit)
            raw=f.read(s.st_size)
            after=os.fstat(f.fileno())
            require(len(raw)==s.st_size and after.st_size>=s.st_size and (s.st_dev,s.st_ino)==(after.st_dev,after.st_ino))
            latest=os.stat(name,dir_fd=self.fd,follow_symlinks=False)
            require((latest.st_dev,latest.st_ino)==(s.st_dev,s.st_ino))
            return raw,(s.st_dev,s.st_ino)
    def begin(self,authorized=False):
        self.guard();require(authorized is True and self.marker_identity is None and self.frozen is None)
        require(self.read(self.filename,LIMIT)==(None,None) and self.read(self.semantic_filename,SEMANTIC_LIMIT)==(None,None))
        raw=(self.run+"\n").encode("ascii")
        fd=os.open(MARKER,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=self.fd)
        with os.fdopen(fd,"wb") as f:
            f.write(raw);f.flush();os.fsync(f.fileno())
            s=os.fstat(f.fileno());self.marker_identity=(s.st_dev,s.st_ino)
        os.fsync(self.fd)
        self.guard();require(self.read(MARKER,33)==(raw,self.marker_identity))
        return self.marker_identity
    def recover(self,identity,authorized=False):
        # Caller must recover the exact durable run + identity, not merely a
        # matching name. Do not recover a foreign or replaced marker.
        self.guard();require(authorized is True and self.marker_identity is None)
        require(type(identity) is tuple and len(identity)==2 and all(type(v) is int and v>=0 for v in identity))
        require(self.read(MARKER,33)==((self.run+"\n").encode(),identity))
        self.marker_identity=identity
    def snapshot(self):
        if self.frozen is not None:return self.frozen
        self.guard();require(self.marker_identity is not None)
        require(self.read(MARKER,33)==((self.run+"\n").encode(),self.marker_identity))
        return self.read_evidence()
    def read_evidence(self):
        data=empty(self.run)
        status={}
        for name,path,limit,parser,key in (("ffx",self.filename,LIMIT,parse,"ffx"),("semantic",self.semantic_filename,SEMANTIC_LIMIT,parse_semantic,"intervals")):
            try:
                raw,_=self.read(path,limit)
                if raw is None:status[name]="missing";continue
                data[key]=parser(raw,self.run)
                status[name]="reported" if data[key] else "empty"
            except (OSError,ValueError,TypeError,Conflict):
                status[name]="invalid"
        data["stream_status"]=status
        return canonical(data,self.run)
    def revoke(self):
        # Cleanup is allowed even after runtime qualification is lost. Never
        # remove a foreign marker; only the exact inode and bytes we created.
        require(self.fd is not None and self.marker_identity is not None)
        raw,identity=self.read(MARKER,33)
        if raw is None:return
        require((raw,identity)==((self.run+"\n").encode(),self.marker_identity))
        os.unlink(MARKER,dir_fd=self.fd);os.fsync(self.fd)
    def stop(self):
        if self.frozen is not None:return self.frozen
        self.guard();require(self.marker_identity is not None)
        require(self.read(MARKER,33)==((self.run+"\n").encode(),self.marker_identity))
        # Retain a validated prefix before closing the session. A malformed
        # producer must never prevent stopping the owned marker.
        try:before=self.read_evidence()
        except (OSError,ValueError,TypeError,Conflict):before=None
        os.unlink(MARKER,dir_fd=self.fd);os.fsync(self.fd)
        # A writer already past its marker check may finish afterwards. Freeze
        # a bounded complete-line prefix now; do not claim exact final-frame
        # coverage or wait synchronously for the render process.
        try:self.frozen=self.read_evidence()
        except (OSError,ValueError,TypeError,Conflict):
            if before is None:raise
            self.frozen=before
        if before is not None:
            for name,key in (("ffx","ffx"),("semantic","intervals")):
                old=before.get(key,[])
                new=self.frozen.get(key,[])
                if old and new[:len(old)]!=old:
                    self.frozen[key]=old
                    self.frozen["stream_status"][name]="reported"
            self.frozen=canonical(self.frozen,self.run)
        return self.frozen
