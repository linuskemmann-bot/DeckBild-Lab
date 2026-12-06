"""Durable private native probe reports; reuse the existing restricted outbox."""
import json,re,time,uuid
from native_alpha_probe import canonical,ARCHIVE_SHA
from observation_sync import ObservationOutbox,read_private
from pathlib import Path
KEY=re.compile(r"[a-f0-9]{32}")
def envelope(r):
    if type(r) is not dict or set(r)!={"schema","run_id","started_unix","finished_unix","result"} or r["schema"]!="lab-native-alpha-receipt-v1":raise ValueError("envelope")
    if type(r["run_id"]) is not str or not KEY.fullmatch(r["run_id"]):raise ValueError("run id")
    a,b=r["started_unix"],r["finished_unix"]
    if type(a) is not int or type(b) is not int or not 0<a<=b<=2**53-1:raise ValueError("time")
    return dict(r,result=canonical(r["result"]))
def encode(r):
    raw=json.dumps(envelope(r),sort_keys=True,allow_nan=False,separators=(",",":")).encode()
    if len(raw)>8192:raise ValueError("report size")
    return raw
class NativeAlphaOutbox(ObservationOutbox):
    encode=staticmethod(encode)
    folder="/contents/deckbild-lab/native-alpha-hardware/"
    message="DeckBild Lab isolated native alpha hardware receipt"
    def __init__(self,settings):
        super().__init__(settings)
        self.path=Path(settings)/"native-alpha-hardware-outbox"
    def latest(self):
        self.directory()
        newest=None
        for p in list(self.path.glob("*.json"))+list(self.path.glob("*.sent")):
            if not re.fullmatch(r"[a-f0-9]{64}",p.stem):continue
            raw=read_private(p,8192)
            import hashlib
            r=envelope(json.loads(raw))
            if encode(r)!=raw or hashlib.sha256(raw).hexdigest()!=p.stem:raise ValueError("local receipt mismatch")
            k=(r["finished_unix"],r["started_unix"],r["run_id"])
            if newest is None or k>newest[0]:newest=(k,r,p.suffix==".sent")
        return (newest[1],newest[2]) if newest else (None,False)
    def delivery(self,key):
        self.directory()
        if not isinstance(key,str) or not re.fullmatch(r"[a-f0-9]{64}",key):return "none"
        p=self.path/(key+".sent")
        if p.exists():
            import hashlib
            raw=read_private(p,8192)
            if hashlib.sha256(raw).hexdigest()!=key or encode(json.loads(raw))!=raw:raise ValueError("sent receipt mismatch")
            return "uploaded"
        return "pending" if (self.path/(key+".json")).is_file() else "none"
