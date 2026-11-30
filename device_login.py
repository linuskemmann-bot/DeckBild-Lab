"""Opt-in GitHub App Device Flow. No OAuth app scopes, client secret or raw token in UI.
This module is a preparation for the Lab backend; it is not wired into the stable UI.
Use a private GitHub App installed ONLY on the selected private data repository.
"""
import json,re,time,urllib.request,urllib.parse
from private_sync import NoRedirect

DEVICE_URL='https://github.com/login/device/code'
TOKEN_URL='https://github.com/login/oauth/access_token'
VERIFY_URL='https://github.com/login/device'
GRANT='urn:ietf:params:oauth:grant-type:device_code'
CLIENT=re.compile(r'^[A-Za-z0-9_]{8,100}$')
CODE=re.compile(r'^[A-Z0-9]{4}-[A-Z0-9]{4}$')
TOKEN=re.compile(r'^ghu_[A-Za-z0-9_]{16,512}$')
MAX_RESPONSE=65536

def post(url,fields):
    if url not in (DEVICE_URL,TOKEN_URL):raise ValueError('invalid endpoint')
    request=urllib.request.Request(url,data=urllib.parse.urlencode(fields).encode('ascii'),
        headers={'Accept':'application/json','Content-Type':'application/x-www-form-urlencoded',
                 'User-Agent':'DeckBild-Lab-Device-Login'},method='POST')
    with urllib.request.build_opener(NoRedirect()).open(request,timeout=10) as response:
        raw=response.read(MAX_RESPONSE+1)
    if len(raw)>MAX_RESPONSE:raise ValueError('response too large')
    result=json.loads(raw)
    if not isinstance(result,dict):raise ValueError('invalid response')
    return result

class DeviceLogin:
    """One local session. Device secret/token never returned by status()."""
    def __init__(self,client_id,repository_id,transport=post,clock=time.monotonic):
        if not isinstance(client_id,str) or not CLIENT.fullmatch(client_id):
            raise ValueError('invalid client id')
        if type(repository_id) is not int or repository_id<=0:
            raise ValueError('invalid repository id')
        self.client_id=client_id;self.repository_id=repository_id
        self.transport=transport;self.clock=clock
        self._clear('idle')

    def _clear(self,state):
        self.state=state;self._device=None;self._code=None
        self._expires=0;self._next=0;self._interval=5

    def status(self):
        if self.state=='pending' and self.clock()>=self._expires:
            self._clear('expired')
        return {'state':self.state,'user_code':self._code if self.state=='pending' else None,
                'verification_uri':VERIFY_URL if self.state=='pending' else None,
                'seconds_left':max(0,int(self._expires-self.clock())) if self.state=='pending' else 0}

    def start(self):
        if self.status()['state']=='pending':return self.status()
        self._clear('idle')
        try:r=self.transport(DEVICE_URL,{'client_id':self.client_id})
        except Exception:self._clear('network_error');return self.status()
        device=r.get('device_code');code=r.get('user_code')
        expires=r.get('expires_in');interval=r.get('interval')
        if r.get('error')=='device_flow_disabled':
            self._clear('app_not_enabled');return self.status()
        if (not isinstance(device,str) or not 16<=len(device)<=512 or
            not isinstance(code,str) or not CODE.fullmatch(code) or
            r.get('verification_uri')!=VERIFY_URL or type(expires) is not int or not 1<=expires<=1800 or
            type(interval) is not int or not 1<=interval<=300):
            self._clear('invalid_response');return self.status()
        now=self.clock();self._device=device;self._code=code
        self._expires=now+expires;self._interval=interval;self._next=now+interval;self.state='pending'
        return self.status()

    def cancel(self):
        self._clear('cancelled');return self.status()

    def poll(self):
        """Return token ONLY to the local backend caller, never expose as an RPC.
        Caller must validate repository access/private visibility before saving.
        No retry faster than GitHub interval, including on transport errors.
        """
        if self.status()['state']!='pending' or self.clock()<self._next:return None
        self._next=self.clock()+self._interval
        try:r=self.transport(TOKEN_URL,{'client_id':self.client_id,'device_code':self._device,
                        'grant_type':GRANT,'repository_id':str(self.repository_id)})
        except Exception:
            self._next=self.clock()+self._interval
            return None
        if self.clock()>=self._expires:self._clear('expired');return None
        error=r.get('error')
        if error=='authorization_pending':
            self._next=self.clock()+self._interval;return None
        if error=='slow_down':
            interval=r.get('interval')
            self._interval=max(self._interval+5,interval if type(interval) is int and interval<=1800 else 0)
            self._next=self.clock()+self._interval
            return None
        if error:
            self._clear({'access_denied':'denied','expired_token':'expired','token_expired':'expired',
                         'device_flow_disabled':'app_not_enabled'}.get(error,'authorization_error'))
            return None
        token=r.get('access_token')
        # Explicitly reject OAuth-app or classic PAT tokens and broad OAuth scopes.
        if (not isinstance(token,str) or not TOKEN.fullmatch(token) or
            r.get('scope') not in ('',None) or str(r.get('token_type','')).lower()!='bearer'):
            self._clear('invalid_response');return None
        # Refresh needs server-side secret management; not implemented in the public client.
        if 'expires_in' in r or 'refresh_token' in r:
            self._clear('expiring_token_unsupported');return None
        self._clear('authorized')
        return token
