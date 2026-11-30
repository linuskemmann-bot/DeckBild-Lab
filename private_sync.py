"""Opt-in private GitHub report sync. No secret in source or report, no redirects.
Only completed, sanitized session summaries are uploaded. No background network
until explicitly configured locally. Repository must remain private.
"""
import base64,hashlib,json,os,re,urllib.error,urllib.request,urllib.parse,ssl
from pathlib import Path
REPO=re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$')
SESSION=re.compile(r'^[0-9a-f]{32}$')
def error_code(error):
    """Expose only fixed diagnostic codes, never URLs, tokens or server bodies."""
    if isinstance(error,urllib.error.HTTPError):
        return {401:'sync_auth',403:'sync_permission_or_limit',404:'sync_repo_access',409:'sync_conflict',422:'sync_rejected',429:'sync_rate_limit'}.get(error.code,'sync_http')
    if isinstance(error,(TimeoutError,urllib.error.URLError,ConnectionError)):
        return 'sync_network'
    if isinstance(error,ValueError):
        return {'private repository required':'sync_not_private','existing report conflict':'sync_conflict','report too large':'sync_report_size','invalid configuration':'sync_config'}.get(str(error),'sync_failed')
    return 'sync_failed'

def pending_reports(reports,confirmed):
    """Oldest completed, nonempty reports first; no live or duplicate segments."""
    result={}
    for report in reports:
        if not isinstance(report,dict):continue
        sid=report.get('session_id')
        if not isinstance(sid,str) or not SESSION.fullmatch(sid) or sid in confirmed:continue
        if report.get('status')=='recording' or not (report.get('sample_count') or report.get('hardware') or report.get('graphics')):continue
        result.setdefault(sid,report)
    return list(reversed(list(result.values())))

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
def github_opener():
    # Decky's bundled Python may not discover SteamOS's system CA bundle.
    context=ssl.create_default_context()
    for path in ('/etc/ssl/certs/ca-certificates.crt','/etc/ssl/cert.pem','/etc/pki/tls/certs/ca-bundle.crt'):
        if os.path.isfile(path):
            context.load_verify_locations(cafile=path)
            break
    return urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler(context=context))
class GitHubSync:
    def __init__(self,path):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
    def config(self):
        try:
            if self.path.is_symlink() or self.path.stat().st_mode&0o077:return None
            value=json.loads(self.path.read_text())
            if not isinstance(value,dict) or not isinstance(value.get('repo'),str) or not REPO.fullmatch(value.get('repo','')) or not isinstance(value.get('token'),str) or not 16<=len(value['token'])<=512:return None
            return value
        except (OSError,ValueError,TypeError):return None
    def _receipt_path(self):
        return self.path.with_name('upload-receipts.json')
    @staticmethod
    def _digest(report):
        return hashlib.sha256(json.dumps(report,sort_keys=True,allow_nan=False,separators=(',',':')).encode()).hexdigest()
    def confirmed_ids(self,reports):
        """Locally remembered confirmations for unchanged, retained reports in this repo."""
        cfg=self.config()
        if not cfg:return set()
        path=self._receipt_path()
        try:
            if path.is_symlink() or path.stat().st_mode&0o077 or path.stat().st_size>32768:return set()
            state=json.loads(path.read_text())
            if state.get('repo')!=cfg['repo'].lower() or not isinstance(state.get('reports'),dict):return set()
            return {r['session_id'] for r in pending_reports(reports,set()) if state['reports'].get(r['session_id'])==self._digest(r)}
        except (OSError,ValueError,TypeError,AttributeError):return set()
    def save_confirmed(self,reports,confirmed):
        cfg=self.config()
        if not cfg:return
        records={r['session_id']:self._digest(r) for r in pending_reports(reports,set()) if r['session_id'] in confirmed}
        path=self._receipt_path();tmp=path.with_suffix('.tmp')
        fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'w') as f:
            json.dump({'repo':cfg['repo'].lower(),'reports':records},f);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    def request(self,cfg,method,suffix='',data=None):
        if not REPO.fullmatch(cfg['repo']):raise ValueError('invalid repository')
        url='https://api.github.com/repos/'+cfg['repo']+suffix
        req=urllib.request.Request(url,method=method,data=json.dumps(data).encode() if data is not None else None,headers={'Authorization':'Bearer '+cfg['token'],'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28','User-Agent':'DeckBild-Lab/0.3','Content-Type':'application/json'})
        with github_opener().open(req,timeout=10) as response:
            raw=response.read(262145)
            if len(raw)>262144:raise ValueError('response too large')
            return json.loads(raw)
    def verify_private(self,cfg):
        r=self.request(cfg,'GET')
        if r.get('private') is not True or r.get('visibility')!='private' or r.get('full_name','').lower()!=cfg['repo'].lower():raise ValueError('private repository required')
        return r.get('default_branch','main')
    def configure(self,repo,token):
        if not isinstance(repo,str) or not REPO.fullmatch(repo) or not isinstance(token,str) or not 16<=len(token)<=512 or any(c.isspace() for c in token):raise ValueError('invalid configuration')
        cfg={'repo':repo,'token':token};self.verify_private(cfg)
        self.save_config(cfg)
    def save_config(self,cfg):
        tmp=self.path.with_suffix('.tmp')
        fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'w') as f:json.dump(cfg,f);f.flush();os.fsync(f.fileno())
        os.replace(tmp,self.path)
    def disable(self):self.path.unlink(missing_ok=True)
    def upload(self,report):
        cfg=self.config()
        if not cfg:return False
        session=report.get('session_id','')
        if not SESSION.fullmatch(session) or report.get('status')=='recording' or not (report.get('sample_count') or report.get('hardware') or report.get('graphics')):return False
        branch=self.verify_private(cfg)
        # Exact allowlist: no paths, credentials, screenshots, usernames, process env or raw logs.
        fields=('schema','session_id','app_id','mode','start_unix','duration_s','sample_count','mean_frametime_ms','fps_from_mean','max_ms','over_33ms','over_50ms','p95_ms_upper_bin','p99_ms_upper_bin','status','source','limits','hardware','windows','markers','graphics')
        payload={k:report[k] for k in fields if k in report}
        raw=json.dumps(payload,allow_nan=False,separators=(',',':')).encode()
        if len(raw)>65536:raise ValueError('report too large')
        suffix='/contents/deckbild-lab/reports/'+session+'.json'
        try:
            existing=self.request(cfg,'GET',suffix+'?ref='+urllib.parse.quote(branch,safe=''))
            if existing.get('type')=='file' and base64.b64decode(existing.get('content',''))==raw:return True
            raise ValueError('existing report conflict')
        except urllib.error.HTTPError as e:
            if e.code!=404:raise
        self.request(cfg,'PUT',suffix,{'message':'DeckBild Lab session summary','content':base64.b64encode(raw).decode(),'branch':branch})
        return True
