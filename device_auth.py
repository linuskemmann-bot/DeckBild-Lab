"""GitHub App device authorization. Never expose device/access/refresh tokens to UI.
App must be installed only on the dedicated private telemetry repository.
"""
import json,re,time,urllib.request,urllib.parse,urllib.error,ssl
from private_sync import NoRedirect
# Public identifier, not a credential. Set only after owner registers the app.
CLIENT_ID = "Iv23liVolqn6CG3Arns0"
TARGET_REPO = "linuskemmann-bot/DeckBild-Lab-Data"
TARGET_REPO_ID = 1477843069
VERIFY_URL = "https://github.com/login/device"
CODE_URL = "https://github.com/login/device/code"
TOKEN_URL = "https://github.com/login/oauth/access_token"

def post(url,fields):
    if url not in (CODE_URL,TOKEN_URL):raise ValueError("invalid auth endpoint")
    req=urllib.request.Request(url,data=urllib.parse.urlencode(fields).encode(),method="POST",
        headers={"Accept":"application/json","Content-Type":"application/x-www-form-urlencoded","User-Agent":"DeckBild-Lab"})
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=10) as response:
        raw=response.read(32769)
        if len(raw)>32768:raise ValueError("invalid auth response")
        data=json.loads(raw)
        if not isinstance(data,dict):raise ValueError("invalid auth response")
        return data

def token_fields(data,now):
    token=data.get("access_token")
    if not isinstance(token,str) or not re.fullmatch(r"ghu_[A-Za-z0-9_]{12,508}",token) or data.get("scope","")!="" or str(data.get("token_type","bearer")).lower()!="bearer":
        raise ValueError("invalid app token")
    out={"repo":TARGET_REPO,"token":token,"auth":"device","client_id":CLIENT_ID}
    if "expires_in" in data:
        life=data.get("expires_in");refresh=data.get("refresh_token");rlife=data.get("refresh_token_expires_in")
        if type(life) is not int or not 1<=life<=86400 or type(rlife) is not int or not 1<=rlife<=31622400 or not isinstance(refresh,str) or not re.fullmatch(r"ghr_[A-Za-z0-9_]{12,508}",refresh):
            raise ValueError("invalid expiring token response")
        out.update(expires_at=now+life,refresh_token=refresh,refresh_expires_at=now+rlife)
    return out

class DeviceLogin:
    def __init__(self,client_id=None,transport=post,clock=time.monotonic,wall=time.time):
        self.client_id=CLIENT_ID if client_id is None else client_id
        self.transport=transport;self.clock=clock;self.wall=wall
        self.cancel()
    def cancel(self):
        self.state="idle";self.code=None;self.secret=None;self.end=0;self.next=0;self.interval=5
    def status(self):
        return {"available":bool(self.client_id),"state":self.state,"user_code":self.code if self.state=="waiting" else None,
            "verification_uri":VERIFY_URL,"expires_in":max(0,int(self.end-self.clock())) if self.state=="waiting" else 0}
    def start(self):
        self.cancel()
        if not re.fullmatch(r"[A-Za-z0-9_]{10,100}",self.client_id):
            self.state="app_not_configured";return self.status()
        try:
            d=self.transport(CODE_URL,{"client_id":self.client_id})
            err=d.get("error")
            if err:
                self.state={"device_flow_disabled":"disabled","incorrect_client_credentials":"client_invalid","invalid_client":"client_invalid","rate_limit_exceeded":"rate_limit"}.get(err,"github_rejected");return self.status()
            code=d.get("user_code");secret=d.get("device_code");life=d.get("expires_in");interval=d.get("interval")
            if not isinstance(code,str) or not re.fullmatch(r"[A-Z0-9]{4}-[A-Z0-9]{4}",code.upper()) or not isinstance(secret,str) or not 20<=len(secret)<=512 or d.get("verification_uri") not in (VERIFY_URL,VERIFY_URL+"/") or type(life) is not int or not 1<=life<=1800 or type(interval) is not int or not 1<=interval<=120:
                raise ValueError("invalid device response")
            now=self.clock();self.code=code;self.secret=secret;self.end=now+life;self.interval=max(5,interval);self.next=now+self.interval;self.state="waiting"
        except urllib.error.HTTPError as e:self.state={400:"github_rejected",401:"client_invalid",403:"github_forbidden",404:"client_invalid",429:"rate_limit"}.get(e.code,"github_http")
        except urllib.error.URLError as e:self.state="tls_error" if isinstance(e.reason,ssl.SSLError) else "network_error"
        except (TimeoutError,ConnectionError):self.state="network_error"
        except (ValueError,TypeError):self.state="invalid_response"
        except Exception:self.state="start_failed"
        return self.status()
    def poll(self):
        if self.state!="waiting":return None
        now=self.clock()
        if now>=self.end:self.cancel();self.state="expired";return None
        if now<self.next:return None
        self.next=now+self.interval
        try:
            d=self.transport(TOKEN_URL,{"client_id":self.client_id,"device_code":self.secret,"grant_type":"urn:ietf:params:oauth:grant-type:device_code","repository_id":str(TARGET_REPO_ID)})
            err=d.get("error")
            if err=="authorization_pending":self.next=self.clock()+self.interval;return None
            if err=="slow_down":
                suggested=d.get("interval",0);self.interval=max(self.interval+5,suggested if type(suggested) is int and 0<suggested<=300 else 0)
                self.next=self.clock()+self.interval;return None
            if err:
                self.cancel();self.state={"access_denied":"denied","expired_token":"expired","token_expired":"expired","device_flow_disabled":"disabled"}.get(err,"auth_failed");return None
            cfg=token_fields(d,int(self.wall()));cfg["client_id"]=self.client_id
            self.cancel();self.state="authorized";return cfg
        except Exception:
            self.cancel();self.state="auth_failed";return None

def refresh_config(cfg,transport=post,now=None):
    now=int(time.time()) if now is None else now
    if cfg.get("auth")!="device":return cfg
    if not CLIENT_ID or cfg.get("client_id")!=CLIENT_ID or cfg.get("repo","").lower()!=TARGET_REPO.lower():raise ValueError("invalid app config")
    if "expires_at" not in cfg or cfg["expires_at"]>now+120:return cfg
    if cfg.get("refresh_expires_at",0)<=now:raise ValueError("device authorization expired")
    d=transport(TOKEN_URL,{"client_id":CLIENT_ID,"grant_type":"refresh_token","refresh_token":cfg["refresh_token"]})
    if d.get("error"):raise ValueError("device authorization expired")
    result=token_fields(d,now)
    if "expires_at" not in result:raise ValueError("invalid refresh response")
    return result
