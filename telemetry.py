"""Local-only bounded telemetry store; no identity or gameplay content."""
import json,math,time,uuid,os
from pathlib import Path
from collections import deque
from hardware import safe_metrics
from realism_evidence import valid_evidence
LIMIT=100
class Store:
    def __init__(self,path):
        self.path=Path(path);self.path.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.active=None;self.recent=deque(maxlen=4096);self.error=None;self.saved=0;self.last=0;self.started=0;self.hw={};self.windows=deque(maxlen=30);self.window=None;self.markers=[];self.latest_hw={};self.display={};self.images=deque(maxlen=6);self.bridge_samples=deque(maxlen=20);self.graphics_error=None;self.resource_catalog=[];self.catalog_dropped=0;self.bridge_last=None;self.realism={'state':'unknown'};self.realism_last=None;self.realism_counts={};self.realism_latest_gpu=None;self.realism_reasons={}
    def focus(self,app):
        if not isinstance(app,int) or isinstance(app,bool) or not 0<=app<=0xffffffff: return
        if app==769:app=0
        if self.active and self.active['app_id']==app:return
        self.finish('focus_changed')
        if app:
            self.active={'schema':3,'session_id':uuid.uuid4().hex,'app_id':app,'mode':'effect_unverified','start_unix':int(time.time()),'sample_count':0,'sum_ms':0.,'max_ms':0.,'over_33ms':0,'over_50ms':0,'histogram_ms':[0]*1001,'status':'recording'}
            self.recent.clear();self.last=0;self.started=time.monotonic();self.hw={};self.windows.clear();self.window=None;self.markers=[];self.latest_hw={};self.display={};self.images.clear();self.bridge_samples.clear();self.graphics_error=None;self.resource_catalog=[];self.catalog_dropped=0;self.bridge_last=None;self.realism={'state':'unknown'};self.realism_last=None;self.realism_counts={};self.realism_latest_gpu=None;self.realism_reasons={}
    def ingest(self,data):
        if not isinstance(data,dict):return
        kind=data.get('kind')
        if kind=='focus':self.focus(data.get('app'));return
        if kind=='error':self.error=data.get('code') if data.get('code') in ('gamescope_unavailable','gamescope_disconnected') else 'worker_error';return
        if not self.active or data.get('app')!=self.active['app_id']:return
        if kind not in ('sample','hardware','heartbeat','graphics','image_stats','graphics_error'):return
        if time.monotonic()-self.started>=600:
            app=self.active['app_id'];self.finish('interval_complete');self.focus(app)
        if kind=='graphics':
            if self.active['app_id']==292030:
                self.realism=valid_evidence(data.get('realism'));self.realism_last=time.monotonic()
                state=self.realism['state'];self.realism_counts[state]=self.realism_counts.get(state,0)+1
                if state=='gpu_confirmed':self.realism_latest_gpu=dict(self.realism)
                reason=self.realism.get('reason')
                if reason:self.realism_reasons[reason]=self.realism_reasons.get(reason,0)+1
            display=data.get('display')
            if isinstance(display,dict) and display:self.display=display
            packet=data.get('bridge')
            if isinstance(packet,dict) and type(packet.get('frame_id')) is int and 0<=packet['frame_id']<=2**53-1 and (not self.bridge_samples or packet['frame_id']!=self.bridge_samples[-1]['data']['frame_id']):
                packet=dict(packet)
                if 'resource_catalog' in packet:
                    catalog=packet.pop('resource_catalog')
                    if catalog:self.resource_catalog=catalog
                self.catalog_dropped=packet.pop('resource_catalog_dropped',self.catalog_dropped)
                self.bridge_last=time.monotonic()
                self.bridge_samples.append({'offset_s':int(self.bridge_last-self.started),'data':packet})
            return
        if kind=='image_stats':
            if isinstance(data.get('stats'),dict):
                self.images.append({'offset_s':int(time.monotonic()-self.started),'data':data['stats']});self.graphics_error=None;self.checkpoint()
            return
        if kind=='graphics_error':
            self.graphics_error=data.get('code') if data.get('code') in ('decoder_unavailable','focus_changed','invalid_capture','unsupported_capture','invalid_dimensions','capture_unavailable','capture_timeout','capture_runtime_unavailable','capture_memory_pressure') else 'capture_unavailable';return
        if kind=='hardware':
            self.add_hardware(data.get('metrics'))
            if time.monotonic()-self.last>=15:self.checkpoint()
            return
        if kind!='sample':return
        values=data.get('ms')
        if not isinstance(values,list) or len(values)>4096:return
        for v in values:
            if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not 0<v<=10000:continue
            v=float(v);a=self.active;a['sample_count']+=1;a['sum_ms']+=v;a['max_ms']=max(a['max_ms'],v);a['over_33ms']+=v>33.333;a['over_50ms']+=v>50
            a['histogram_ms'][min(1000,int(v))]+=1;self.recent.append(v)
            w=self.get_window();w['n']+=1;w['sum_ms']+=v;w['over33']+=v>33.333;w['over50']+=v>50
            w['histogram_ms'][min(1000,int(v))]+=1
        if self.recent:self.error=None
        if time.monotonic()-self.last>=15:self.checkpoint()
    def get_window(self):
        slot=int((time.monotonic()-self.started)//30)*30
        if self.window is None or self.window['offset_s']!=slot:
            if self.window is not None:self.windows.append(self.window)
            self.window={'offset_s':slot,'n':0,'sum_ms':0.,'over33':0,'over50':0,'histogram_ms':[0]*1001,'hw':{}}
        return self.window
    def add_hardware(self,metrics):
        values=safe_metrics(metrics);self.latest_hw=values;w=self.get_window()
        for key,v in values.items():
            row=self.hw.setdefault(key,[0,0.,v,v]);row[0]+=1;row[1]+=v;row[2]=min(row[2],v);row[3]=max(row[3],v)
            if key in ('cpu_busy_pct','gpu_busy_pct','gpu_clock_mhz','gpu_temp_c','cpu_temp_c','ram_used_mib','vram_used_mib','battery_power_w'):
                a=w['hw'].setdefault(key,[0,0.]);a[0]+=1;a[1]+=v
    def mark(self,kind):
        if self.active and kind in ('stutter','visual_issue','other') and len(self.markers)<20:
            self.markers.append({'offset_s':int(time.monotonic()-self.started),'kind':kind})
            self.checkpoint();return True
        return False
    def realism_status(self):
        if self.realism_last is None or time.monotonic()-self.realism_last>15:return {'state':'unknown'}
        return dict(self.realism)
    def graphics_status(self):
        age=max(0,int(time.monotonic()-self.bridge_last)) if self.bridge_last is not None else None
        state='live' if age is not None and age<20 else 'stale' if age is not None else 'waiting' if self.active else 'idle'
        return {'adapter_state':state,'adapter_age_s':age,'display':self.display,'image_samples':len(self.images),'bridge_samples':len(self.bridge_samples),'latest_adapter':self.bridge_samples[-1]['data'] if self.bridge_samples else None,'catalog_count':len(self.resource_catalog),'error':self.graphics_error}
    def report(self):
        if not self.active:return None
        a=self.active;n=a['sample_count'];out={k:v for k,v in a.items() if k not in ('sum_ms','histogram_ms')}
        out['duration_s']=max(0,int(time.monotonic()-self.started));out['mean_frametime_ms']=round(a['sum_ms']/n,4) if n else None;out['fps_from_mean']=round(1000*n/a['sum_ms'],2) if n else None
        def percentile(p):
            if not n:return None
            target=math.ceil(n*p);cum=0
            for i,v in enumerate(a['histogram_ms']):
                cum+=v
                if cum>=target:return i+1 if i<1000 else None
        out['p95_ms_upper_bin']=percentile(.95);out['p99_ms_upper_bin']=percentile(.99);out['recent_fps']=round(1000*len(self.recent)/sum(self.recent),2) if self.recent else None
        out['hardware']={k:{'n':v[0],'mean':round(v[1]/v[0],3),'min':v[2],'max':v[3]} for k,v in self.hw.items()}
        def window_p95(w):
            if not w['n']:return None
            target=math.ceil(w['n']*.95);count=0
            for i,n in enumerate(w['histogram_ms']):
                count+=n
                if count>=target:return i+1 if i<1000 else None
        out['windows']=[{'offset_s':w['offset_s'],'n':w['n'],'mean_ms':round(w['sum_ms']/w['n'],3) if w['n'] else None,
                         'p95_ms_upper_bin':window_p95(w),'over33':w['over33'],'over50':w['over50'],
                         'hardware':{k:round(v[1]/v[0],3) for k,v in w['hw'].items()}} for w in [*self.windows,*([self.window] if self.window else [])]]
        out['markers']=list(self.markers)
        out['graphics']={k:v for k,v in {'display':self.display,'image_samples':list(self.images),'adapter_samples':list(self.bridge_samples),'capture_error':self.graphics_error,'resource_catalog':self.resource_catalog,'resource_catalog_dropped':self.catalog_dropped}.items() if v}
        if self.realism_counts:
            out['graphics']['realism_evidence']={'source':'native_host_log_unverified','poll_counts':dict(self.realism_counts),'reason_counts':dict(self.realism_reasons),'latest':self.realism_status(),'latest_gpu_timing':self.realism_latest_gpu}
        out['source']='gamescope_app_performance_stats';out['limits']='presentation samples; not proven native FPS or complete per-frame capture; Realism activity requires separate host evidence'
        return out
    def checkpoint(self):
        report=self.report()
        if not report:return
        target=self.path/(report['session_id']+'.json');tmp=target.with_suffix('.tmp')
        fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'w') as f:json.dump(report,f,allow_nan=False,separators=(',',':'));f.flush();os.fsync(f.fileno())
        os.replace(tmp,target);self.last=time.monotonic()
        files=sorted(self.path.glob('*.json'),key=lambda f:f.stat().st_mtime,reverse=True)
        for old in files[LIMIT:]:old.unlink(missing_ok=True)
    def finish(self,reason):
        if self.active:
            self.active['status']=reason;self.checkpoint();self.saved+=1;self.active=None
        self.recent.clear();self.latest_hw={};self.display={};self.images.clear();self.bridge_samples.clear();self.graphics_error=None;self.resource_catalog=[];self.catalog_dropped=0;self.bridge_last=None;self.realism={'state':'unknown'};self.realism_last=None;self.realism_counts={};self.realism_latest_gpu=None;self.realism_reasons={}
    def export(self,limit=20):
        records=[]
        for file in sorted(self.path.glob('*.json'),key=lambda f:f.stat().st_mtime,reverse=True)[:max(1,min(100,limit))]:
            try:
                if not file.is_symlink() and file.stat().st_size<=65536:records.append(json.loads(file.read_text()))
            except (OSError,ValueError):pass
        return json.dumps({'schema':1,'reports':records},allow_nan=False,separators=(',',':'))
