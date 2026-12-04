"""Research-only transaction for an explicitly owned, stopped game installation.

Never called from production Lab. No game-process detection here. The caller must
hold an exclusive launch/installation lease and supply verified binary digests.
All paths are fixed sibling names; rollback never overwrites unknown content.
"""
import contextlib,fcntl,hashlib,json,os,re,stat
ORIGINAL="amd_fidelityfx_loader_dx12.dll"
BACKUP="DeckBildNativeOriginal.dll"
JOURNAL=".deckbild-native-loader.json"
TEMP=".deckbild-native-loader.tmp"
LOCK=".deckbild-native-loader.lock"
LIMIT=128*1024*1024

class Conflict(RuntimeError):pass
def require(ok):
    if not ok:raise Conflict("native loader transaction conflict")
def valid_hash(value):return type(value) is str and re.fullmatch(r"[a-f0-9]{64}",value) is not None
def digest_bytes(data):return hashlib.sha256(data).hexdigest()

class Transaction:
    def __init__(self,folder,lease):
        self.folder=folder;self.lease=lease;self.fd=None;self.lock=None
    def guard(self):
        require(callable(self.lease) and self.lease() is True)
    def __enter__(self):
        self.guard()
        self.fd=os.open(self.folder,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            st=os.fstat(self.fd)
            require(stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and not st.st_mode&0o022)
            self.lock=os.open(LOCK,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600,dir_fd=self.fd)
            st=os.fstat(self.lock)
            require(stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid() and st.st_nlink==1 and not st.st_mode&0o077)
            fcntl.flock(self.lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.guard()
            return self
        except BaseException:
            self.__exit__(None,None,None);raise
    def __exit__(self,*_):
        if self.lock is not None:os.close(self.lock);self.lock=None
        if self.fd is not None:os.close(self.fd);self.fd=None
    def read(self,name,limit):
        try:fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=self.fd)
        except FileNotFoundError:return None
        with os.fdopen(fd,"rb") as f:
            s=os.fstat(f.fileno())
            require(stat.S_ISREG(s.st_mode) and s.st_uid==os.geteuid() and s.st_nlink==1 and not s.st_mode&0o022 and s.st_size<=limit)
            raw=f.read(limit+1)
            require(len(raw)==s.st_size and len(raw)<=limit)
            after=os.fstat(f.fileno())
            require((s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)==(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns))
        return raw
    def digest(self,name):
        raw=self.read(name,LIMIT)
        return None if raw is None else digest_bytes(raw)
    def create(self,name,data,mode):
        self.guard()
        fd=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode,dir_fd=self.fd)
        with os.fdopen(fd,"wb") as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        os.fsync(self.fd)
    def unlink(self,name):
        self.guard();os.unlink(name,dir_fd=self.fd);os.fsync(self.fd)
    def record(self):
        raw=self.read(JOURNAL,1024)
        if raw is None:return None
        try:d=json.loads(raw)
        except (ValueError,TypeError):raise Conflict("invalid transaction journal")
        require(type(d) is dict and set(d)=={"schema","original","proxy"} and d["schema"]==1 and
                valid_hash(d["original"]) and valid_hash(d["proxy"]) and d["original"]!=d["proxy"])
        return d
    def install(self,proxy,expected_original,expected_proxy,consent=False):
        self.guard()
        require(consent is True and type(proxy) is bytes and 0<len(proxy)<=LIMIT and
                valid_hash(expected_original) and valid_hash(expected_proxy) and
                expected_original!=expected_proxy and digest_bytes(proxy)==expected_proxy)
        require(self.record() is None and self.digest(BACKUP) is None and self.digest(TEMP) is None)
        raw=self.read(ORIGINAL,LIMIT)
        require(raw is not None and digest_bytes(raw)==expected_original)
        mode=stat.S_IMODE(os.stat(ORIGINAL,dir_fd=self.fd,follow_symlinks=False).st_mode)
        require(not mode&0o7000)
        # Journal durable before any changes. Backup is a separate verified copy.
        self.create(JOURNAL,json.dumps({"schema":1,"original":expected_original,"proxy":expected_proxy},sort_keys=True).encode(),0o600)
        self.create(BACKUP,raw,mode)
        self.create(TEMP,proxy,mode)
        self.guard()
        require(self.digest(ORIGINAL)==expected_original and self.digest(BACKUP)==expected_original and self.digest(TEMP)==expected_proxy)
        os.replace(TEMP,ORIGINAL,src_dir_fd=self.fd,dst_dir_fd=self.fd);os.fsync(self.fd)
        require(self.digest(ORIGINAL)==expected_proxy)
        return "installed"
    def restore(self):
        self.guard()
        d=self.record()
        if d is None:
            require(self.digest(BACKUP) is None and self.digest(TEMP) is None)
            return "absent"
        o,p=d["original"],d["proxy"]
        active=self.digest(ORIGINAL);backup=self.digest(BACKUP);temp=self.digest(TEMP)
        # Unknown files are not ours. Never overwrite or remove them.
        require(active in (o,p) and backup in (None,o) and temp in (None,p))
        if active==p:
            require(backup==o and temp is None)
            self.guard()
            require(self.digest(ORIGINAL)==p and self.digest(BACKUP)==o)
            os.replace(BACKUP,ORIGINAL,src_dir_fd=self.fd,dst_dir_fd=self.fd);os.fsync(self.fd)
            require(self.digest(ORIGINAL)==o)
        else:
            if backup==o:self.unlink(BACKUP)
            if temp==p:self.unlink(TEMP)
        require(self.digest(ORIGINAL)==o and self.digest(BACKUP) is None and self.digest(TEMP) is None)
        self.unlink(JOURNAL)
        return "restored"
