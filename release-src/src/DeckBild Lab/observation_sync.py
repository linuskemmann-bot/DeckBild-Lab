"""Opt-in passive FSR report outbox; reuse Lab authorization read-only.
No raw log, user paths, images, token copies or credential refresh here.
"""
import base64, hashlib, json, os, re, ssl, stat, tempfile, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from game_observation import STAGES, BACKEND, DETAILS, LIFECYCLE, BOOL, INT, ZERO, SIZES, MAX_SAMPLES, parse

REPO = 'linuskemmann-bot/DeckBild-Lab-Data'
REPO_ID = 1477843069
FOLDER = '/contents/deckbild-lab/fsr-game-observation/'
LIMIT = 1024 * 1024
KEY = re.compile(r'[a-f0-9]{64}')
TOP = {'schema','observed_only','runtime_approved','actual_game_route','execution','malformed','truncated','sample_counts','missing_stages','full_sample_coverage','samples'}


def require(value, message='invalid report'):
    if not value:
        raise ValueError(message)


def unique(pairs):
    out = {}
    for k, v in pairs:
        require(k not in out, 'duplicate key')
        out[k] = v
    return out


def encode(report):
    require(type(report) is dict and set(report) == TOP)
    require(report['schema'] == 'deckbild-game-observation-v2' and report['observed_only'] is True)
    require(all(report[k] is False for k in ('runtime_approved','actual_game_route','execution')))
    rows, counts = report['samples'], report['sample_counts']
    require(type(rows) is dict and type(counts) is dict and set(rows) == set(counts) == STAGES)
    require(type(report['malformed']) is int and 0 <= report['malformed'] <= 2**32-1)
    require(type(report['truncated']) is bool and type(report['full_sample_coverage']) is bool)
    require(bool(rows[BACKEND]))
    for stage in STAGES:
        n, rs = counts[stage], rows[stage]
        require(type(n) is int and 0 <= n <= 2**32-1 and type(rs) is list and len(rs) == min(n,MAX_SAMPLES))
        for row in rs:
            keys = {'stage','feature_frame',*BOOL[stage],*INT[stage]}
            if stage == BACKEND: keys.update((*SIZES,'pre_exposure','motion_scale','jitter'))
            if stage == DETAILS: keys.update(('provider','camera','color_shape','depth_shape','motion_shape','output_shape'))
            if stage == LIFECYCLE: keys.add('event')
            require(type(row) is dict and set(row) == keys and row['stage'] == stage)
            fields = ["stage="+stage]
            for k,v in row.items():
                if k == "stage": continue
                if k in BOOL[stage]:
                    require(type(v) is bool); v = int(v)
                elif k in INT[stage] or k == 'feature_frame': require(type(v) is int)
                elif k in ('stage','event'): require(type(v) is str and v.isascii())
                elif type(v) is list:
                    require(all(type(x) in (int,float) for x in v))
                    v = ('x' if k in SIZES else '.' if k == 'provider' else ',').join(map(str,v))
                else: require(type(v) in (int,float))
                fields.append(f'{k}={v}')
            fields.extend(k+'=0' for k in ZERO[stage])
            require(parse('DeckBild Realism report: '+' '.join(fields)) == row)
    missing = sorted(s for s in STAGES if counts[s] == 0)
    require(report['missing_stages'] == missing)
    require(report['truncated'] == any(n>MAX_SAMPLES for n in counts.values()))
    require(report['full_sample_coverage'] == (not report['malformed'] and not report['truncated'] and not missing))
    raw = json.dumps(report,sort_keys=True,allow_nan=False,separators=(',',':')).encode()
    require(len(raw)<=LIMIT,'report too large')
    return raw


def read_private(path, limit):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        before=os.fstat(f.fileno())
        require(stat.S_ISREG(before.st_mode) and before.st_nlink==1 and before.st_uid==os.geteuid() and not before.st_mode&0o077 and 0<before.st_size<=limit,'unsafe local file')
        raw=f.read(limit+1); after=os.fstat(f.fileno())
        require(len(raw)==before.st_size and (before.st_size,before.st_mtime_ns,before.st_ctime_ns)==(after.st_size,after.st_mtime_ns,after.st_ctime_ns),'changed local file')
        return raw


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None


class LabConnection:
    def __init__(self, settings):
        self.path=Path(settings).parent/'DeckBild Lab'/'private-upload.json'
    def config(self):
        try:
            require(not self.path.parent.is_symlink(),'unsafe Lab settings')
            cfg=json.loads(read_private(self.path,16384),object_pairs_hook=unique)
            require(type(cfg) is dict and type(cfg.get('repo')) is str and cfg['repo'].lower()==REPO.lower(),'wrong repository')
            token=cfg.get('token')
            require(type(token) is str and re.fullmatch(r'[A-Za-z0-9_\-]{16,512}',token),'invalid authorization')
            # Lab remains solely responsible for refresh and revocation.
            return {'repo':REPO,'token':token}
        except (OSError,ValueError,TypeError): return None
    def request(self,cfg,method,suffix='',data=None):
        context=ssl.create_default_context()
        for path in ('/etc/ssl/certs/ca-certificates.crt','/etc/ssl/cert.pem','/etc/pki/tls/certs/ca-bundle.crt'):
            if os.path.isfile(path):
                context.load_verify_locations(cafile=path); break
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),urllib.request.HTTPSHandler(context=context))
        req=urllib.request.Request('https://api.github.com/repos/'+REPO+suffix,method=method,
            data=json.dumps(data).encode() if data is not None else None,
            headers={'Authorization':'Bearer '+cfg['token'],'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28','User-Agent':'DeckBild-FSR-Diagnose','Content-Type':'application/json'})
        with opener.open(req,timeout=10) as response:
            raw=response.read(2*LIMIT+1); require(len(raw)<=2*LIMIT,'response limit')
            return json.loads(raw)
    def verify_private(self,cfg):
        r=self.request(cfg,'GET')
        require(r.get('id')==REPO_ID and r.get('private') is True and r.get('visibility')=='private' and str(r.get('full_name','')).lower()==REPO.lower(),'private repository required')
        branch=r.get('default_branch'); require(type(branch) is str and 0<len(branch)<=255 and not any(c.isspace() for c in branch),'invalid branch')
        return branch


def sync_directory(path):
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:os.fsync(fd)
    finally:os.close(fd)


class ObservationOutbox:
    encode=staticmethod(encode)
    folder=FOLDER
    message='DeckBild passive FSR game diagnostic receipt'
    def __init__(self, settings):
        self.path=Path(settings)/'fsr-game-outbox'; self.sync=LabConnection(settings)
    def directory(self):
        self.path.mkdir(mode=0o700,parents=True,exist_ok=True)
        st=self.path.lstat(); require(stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and not st.st_mode&0o077,'unsafe outbox')
    def enqueue(self,report):
        raw=self.encode(report); key=hashlib.sha256(raw).hexdigest(); self.directory()
        for suffix in ('.sent','.json'):
            p=self.path/(key+suffix)
            if p.exists() or p.is_symlink():
                require(read_private(p,LIMIT)==raw,'local report conflict'); return key
        require(len(self.pending())<128,'outbox full')
        p=self.path/(key+'.json'); fd,name=tempfile.mkstemp(prefix='.pending-',dir=self.path); tmp=Path(name)
        try:
            with os.fdopen(fd,'wb') as f: f.write(raw); f.flush(); os.fsync(f.fileno())
            os.replace(tmp,p)
            sync_directory(self.path)
        finally: tmp.unlink(missing_ok=True)
        return key
    def pending(self):
        self.directory()
        return sorted(p for p in self.path.glob('*.json') if KEY.fullmatch(p.stem))
    def send_one(self,key=None):
        items=self.pending()
        if key is not None:
            require(KEY.fullmatch(key),'invalid key')
            if (self.path/(key+'.sent')).exists():
                raw=read_private(self.path/(key+'.sent'),LIMIT)
                require(hashlib.sha256(raw).hexdigest()==key and self.encode(json.loads(raw,object_pairs_hook=unique))==raw,'invalid receipt')
                return 'uploaded'
            items=[p for p in items if p.stem==key]
        if not items:return 'idle'
        cfg=self.sync.config()
        if not cfg:return 'waiting_connection'
        p=items[0]; raw=read_private(p,LIMIT)
        require(hashlib.sha256(raw).hexdigest()==p.stem and self.encode(json.loads(raw,object_pairs_hook=unique))==raw,'invalid queued report')
        branch=self.sync.verify_private(cfg); suffix=self.folder+p.name
        try:
            existing=self.sync.request(cfg,'GET',suffix+'?ref='+urllib.parse.quote(branch,safe=''))
            require(existing.get('type')=='file' and base64.b64decode(existing.get('content',''))==raw,'existing report conflict')
        except urllib.error.HTTPError as e:
            if e.code!=404:raise
            # Re-read authorization before transmitting; never use another repo.
            require(self.sync.config()==cfg,'authorization changed')
            result=self.sync.request(cfg,'PUT',suffix,{'message':self.message,'content':base64.b64encode(raw).decode(),'branch':branch})
            content=result.get('content'); blob=hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
            require(type(content) is dict and content.get('path')==suffix.removeprefix('/contents/') and content.get('sha')==blob,'upload not confirmed')
        os.replace(p,p.with_suffix('.sent'))
        sync_directory(self.path)
        return 'uploaded'
