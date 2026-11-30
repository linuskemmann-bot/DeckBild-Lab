"""Strict receiver for future per-game rendering adapters.
Only bounded aggregate values; no executable data, arbitrary file reads, or raw buffers.
All fields are producer-reported, not independently verified game capabilities.
"""
import json,math,os,stat,time
from pathlib import Path
NUMBERS={'depth_candidate_width':(1,16384),'depth_candidate_height':(1,16384),'depth_candidate_format_id':(0,4294967295),'resource_catalog_dropped':(0,4294967295),'output_format_id':(0,4294967295),'upscale_width':(1,16384),'upscale_height':(1,16384),'render_width':(1,16384),'render_height':(1,16384),'output_width':(1,16384),'output_height':(1,16384),'gpu_render_ms':(0,10000),'upscale_ms':(0,10000),'framegen_ms':(0,10000),'realism_ms':(0,10000),'motion_mean_px':(0,16384),'depth_valid_fraction':(0,1),'metallic_mean':(0,1),'roughness_mean':(0,1),'normal_valid_fraction':(0,1),'reactive_mean':(0,1),'exposure':(.000001,100000)}
ENUMS={'api':('vulkan','d3d11','d3d12','opengl'),'color_encoding':('srgb','linear','pq','scrgb','hlg','unknown'),'frame_kind':('native','generated','unknown'),'producer':('reshade_metadata','fsr_dispatch','game_adapter')}
BUFFERS=('color','depth','motion','normals','metallic','roughness','reactive','exposure','lighting','ui_mask')
def valid_packet(p,app,now=None):
    if not isinstance(p,dict) or p.get('schema')!=1 or type(p.get('app_id')) is not int or p['app_id']!=app:return None
    now=time.time() if now is None else now
    t=p.get('unix')
    if type(t) not in (int,float) or not math.isfinite(t) or not -2<=now-t<=15:return None
    frame=p.get('frame_id')
    if type(frame) is not int or not 0<=frame<=2**53-1:return None
    out={'frame_id':frame,'source':'local_adapter_unverified'}
    for k,(lo,hi) in NUMBERS.items():
        v=p.get(k)
        if type(v) in (int,float) and math.isfinite(v) and lo<=v<=hi:out[k]=round(v,5)
    for k,options in ENUMS.items():
        if p.get(k) in options:out[k]=p[k]
    for k in ('hdr_active','pre_ui','depth_candidate_bound','output_hdr_encoding'):
        if type(p.get(k)) is bool:out[k]=p[k]
    b=p.get('buffers')
    if isinstance(b,dict):out['buffers']={k:b[k] for k in BUFFERS if type(b.get(k)) is bool}
    catalog=p.get('resource_catalog')
    if isinstance(catalog,list) and len(catalog)<=24:
        caps={'width':(1,16384),'height':(1,16384),'format_id':(0,4294967295),'usage_bits':(0,4294967295),'created':(1,1000000000)}
        out['resource_catalog']=[{k:row[k] for k in caps} for row in catalog if isinstance(row,dict) and all(type(row.get(k)) is int and lo<=row[k]<=hi for k,(lo,hi) in caps.items())]
    return out
def read_packet(path,app):
    try:
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,'rb') as f:
            s=os.fstat(f.fileno())
            if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_size>8192:return None
            raw=f.read(8193)
        if len(raw)>8192:return None
        return valid_packet(json.loads(raw),app)
    except (OSError,ValueError,TypeError):return None
