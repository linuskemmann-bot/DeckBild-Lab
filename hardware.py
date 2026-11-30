"""Read-only, bounded host metrics. Missing or ambiguous sensors remain absent.
No process inspection, game memory, system changes, or privileged commands.
"""
import math,re,time
from pathlib import Path
RANGES={
 'cpu_busy_pct':(0,100),'cpu_freq_mhz':(0,10000),'gpu_busy_pct':(0,100),'gpu_clock_mhz':(0,10000),'gpu_mem_clock_mhz':(0,10000),
 'gpu_temp_c':(-40,130),'gpu_hotspot_c':(-40,150),'gpu_power_w':(0,300),'cpu_temp_c':(-40,130),
 'vram_used_mib':(0,131072),'vram_total_mib':(0,131072),'gtt_used_mib':(0,131072),'gtt_total_mib':(0,131072),
 'ram_used_mib':(0,131072),'ram_total_mib':(0,131072),'swap_used_mib':(0,131072),'swap_total_mib':(0,131072),
 'battery_pct':(0,100),'battery_power_w':(0,200),'cpu_pressure_avg10':(0,100),'memory_pressure_avg10':(0,100),'io_pressure_avg10':(0,100),
 'gpu_power_cap_w':(0,300),'fan_rpm':(0,30000)}
def safe_metrics(data):
    if not isinstance(data,dict):return {}
    return {k:round(float(v),3) for k,v in data.items() if k in RANGES and isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and RANGES[k][0]<=v<=RANGES[k][1]}
def read(p):
    try:
        with p.open() as f:return f.read(65536).strip()
    except (OSError,UnicodeError):return ''
def number(p,scale=1):
    try:return float(read(p))/scale
    except (ValueError,TypeError):return None
def clock(p):
    # AMD DPM list: only a starred current level, not max available level.
    for line in read(p).splitlines():
        if '*' in line:
            m=re.search(r'([0-9]+(?:\.[0-9]+)?)\s*mhz',line,re.I)
            if m:return float(m.group(1))
    return None
class Hardware:
    def __init__(self,root='/'):
        self.root=Path(root);self.prev=None;self.gpu=None;self.gpu_hw=None;self.cpu_hw=None;self.battery=None;self.refresh()
    def refresh(self):
        cards=[p/'device' for p in (self.root/'sys/class/drm').glob('card[0-9]*') if re.fullmatch(r'card\d+',p.name) and read(p/'device/vendor')=='0x1002' and (p/'device/gpu_busy_percent').exists()]
        self.gpu=cards[0] if len(cards)==1 else None
        hws=list((self.gpu/'hwmon').glob('hwmon*')) if self.gpu else [];self.gpu_hw=hws[0] if len(hws)==1 else None
        cpus=[p for p in (self.root/'sys/class/hwmon').glob('hwmon*') if read(p/'name') in ('k10temp','zenpower')]
        self.cpu_hw=cpus[0] if len(cpus)==1 else None
        bs=[p for p in (self.root/'sys/class/power_supply').glob('*') if read(p/'type')=='Battery'];self.battery=bs[0] if len(bs)==1 else None
    def sample(self):
        out={};proc=self.root/'proc';sys=self.root/'sys'
        try:
            row=read(proc/'stat').splitlines()[0].split();v=list(map(int,row[1:9]));total=sum(v);idle=v[3]+v[4]
            if self.prev:
                dt=total-self.prev[0];di=idle-self.prev[1]
                if dt>0 and 0<=di<=dt:out['cpu_busy_pct']=100*(dt-di)/dt
            self.prev=(total,idle)
        except (IndexError,ValueError):pass
        freqs=[number(p,1000) for p in (sys/'devices/system/cpu/cpufreq').glob('policy*/scaling_cur_freq')]
        freqs=[v for v in freqs if v is not None]
        if freqs:out['cpu_freq_mhz']=sum(freqs)/len(freqs)
        mem={}
        for line in read(proc/'meminfo').splitlines():
            m=re.fullmatch(r'(MemTotal|MemAvailable|SwapTotal|SwapFree):\s+(\d+)\s+kB',line)
            if m:mem[m[1]]=int(m[2])/1024
        for key,a,b in [('ram','MemTotal','MemAvailable'),('swap','SwapTotal','SwapFree')]:
            if a in mem and b in mem:out[key+'_total_mib']=mem[a];out[key+'_used_mib']=mem[a]-mem[b]
        for name in ('cpu','memory','io'):
            m=re.search(r'^some avg10=([0-9.]+)',read(proc/'pressure'/name))
            if m:out[name+'_pressure_avg10']=float(m[1])
        if self.gpu:
            p=self.gpu;out['gpu_busy_pct']=number(p/'gpu_busy_percent');out['gpu_clock_mhz']=clock(p/'pp_dpm_sclk');out['gpu_mem_clock_mhz']=clock(p/'pp_dpm_mclk')
            for k,fn in [('vram_used','mem_info_vram_used'),('vram_total','mem_info_vram_total'),('gtt_used','mem_info_gtt_used'),('gtt_total','mem_info_gtt_total')]:out[k+'_mib']=number(p/fn,1048576)
        if self.gpu_hw:
            p=self.gpu_hw
            for i in range(1,5):
                label=read(p/f'temp{i}_label').lower()
                if label=='edge' or (i==1 and not label):out['gpu_temp_c']=number(p/f'temp{i}_input',1000)
                if label in ('junction','hotspot'):out['gpu_hotspot_c']=number(p/f'temp{i}_input',1000)
            out['gpu_power_w']=number(p/'power1_average',1000000);out['gpu_power_cap_w']=number(p/'power1_cap',1000000);out['fan_rpm']=number(p/'fan1_input')
        if self.cpu_hw:out['cpu_temp_c']=number(self.cpu_hw/'temp1_input',1000)
        if self.battery:
            p=self.battery;out['battery_pct']=number(p/'capacity');power=number(p/'power_now',1000000)
            if power is None:
                current=number(p/'current_now',1000000);voltage=number(p/'voltage_now',1000000)
                if current is not None and voltage is not None:power=abs(current*voltage)
            if power is not None:out['battery_power_w']=abs(power)
        return safe_metrics(out)
