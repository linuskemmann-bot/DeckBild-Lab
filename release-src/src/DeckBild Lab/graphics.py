"""Graphics diagnostics: separate read-only display metadata and opt-in image statistics.
No raw image persisted/uploaded. No game injection. Missing capabilities stay unknown.
"""
import ctypes, json, math, os, re, select, shutil, struct, subprocess, sys, tempfile, time, signal
from pathlib import Path
from gamescope_metrics import GamescopeMetricsReader
class WlArray(ctypes.Structure):
    _fields_=[('size',ctypes.c_size_t),('alloc',ctypes.c_size_t),('data',ctypes.c_void_p)]
class GraphicsReader(GamescopeMetricsReader):
    def __init__(self):
        self.display_info={};self.capture_done=False;self.expected=None
        super().__init__()
    def _on_active_display_info(self,_data,_control,_connector,_make,_model,flags,rates):
        # Gamescope control protocol: capabilities, not currently active HDR or refresh.
        info={'internal_display':bool(flags&1),'hdr_supported':bool(flags&2),'vrr_supported':bool(flags&4)}
        if rates:
            a=ctypes.cast(rates,ctypes.POINTER(WlArray)).contents
            if a.size<=256 and a.size%4==0 and a.data:
                vals=ctypes.cast(a.data,ctypes.POINTER(ctypes.c_uint32))
                info['supported_refresh_hz']=sorted(set(int(vals[i]) for i in range(a.size//4) if 10<=vals[i]<=360))
        self.display_info=info
    def _on_screenshot_taken(self,_data,_control,path):
        if path and self.expected and path==self.expected:self.capture_done=True
    def screenshot(self,path):
        self.connect()
        if self._control_version<3:raise RuntimeError('capture unavailable')
        self.expected=os.fsencode(path);self.capture_done=False
        # Protocol opcode 2: take_screenshot(path, base_plane_only=1, flags=0).
        self._wayland.wl_proxy_marshal_flags(self._control,2,None,self._control_version,0,ctypes.c_char_p(self.expected),ctypes.c_uint32(1),ctypes.c_uint32(0))
        self._wayland.wl_display_flush(self._display)
        fd=self._wayland.wl_display_get_fd(self._display);end=time.monotonic()+5
        while not self.capture_done and time.monotonic()<end:
            ready,_,_=select.select([fd],[],[],.2)
            if ready and self._wayland.wl_display_dispatch(self._display)<0:raise RuntimeError('capture disconnected')
        if not self.capture_done:raise RuntimeError('capture timeout')
def image_stats(rgb,width,height):
    if len(rgb)!=64*64*3:raise ValueError('invalid decoded image')
    n=len(rgb)//3;hist=[0]*16;lum=[];saturation=0.;channels=[0,0,0];edge=0.;edges=0
    for i in range(0,len(rgb),3):
        r,g,b=rgb[i:i+3];y=(.2126*r+.7152*g+.0722*b)/255
        lum.append(y);hist[min(15,int(y*16))]+=1
        saturation+=(max(r,g,b)-min(r,g,b))/max(1,max(r,g,b))
        for j,v in enumerate((r,g,b)):channels[j]+=v
    for i,y in enumerate(lum):
        if i%64:edge+=abs(y-lum[i-1]);edges+=1
        if i>=64:edge+=abs(y-lum[i-64]);edges+=1
    return {'width':width,'height':height,'mean_luma_code':round(sum(lum)/n,5),'dark_fraction':round(sum(v<.1 for v in lum)/n,5),'bright_fraction':round(sum(v>.9 for v in lum)/n,5),'mean_chroma_proxy':round(saturation/n,5),'mean_edge_proxy':round(edge/edges,5),'rgb_mean':[round(v/(255*n),5) for v in channels],'luma_histogram':hist,'source':'gamescope_base_plane_rgb8_proxy'}
def capture(app,root):
    # Explicitly opted in by plugin. Only run when focus matches before and after.
    ffmpeg=shutil.which('ffmpeg')
    if not ffmpeg:raise RuntimeError('decoder_unavailable')
    if GamescopeMetricsReader.get_focused_app_id()!=app:raise RuntimeError('focus_changed')
    with tempfile.TemporaryDirectory(prefix='sample-',dir=root) as tmp:
        path=Path(tmp)/'frame.png';reader=GraphicsReader()
        try:reader.screenshot(path)
        finally:reader.close()
        if GamescopeMetricsReader.get_focused_app_id()!=app:raise RuntimeError('focus_changed')
        if path.is_symlink() or not path.is_file() or path.stat().st_size>64*1024*1024:raise RuntimeError('invalid_capture')
        with path.open('rb') as f:header=f.read(24)
        if len(header)!=24 or header[:8]!=b'\x89PNG\r\n\x1a\n' or header[12:16]!=b'IHDR':raise RuntimeError('unsupported_capture')
        w,h=struct.unpack('>II',header[16:24])
        if not 1<=w<=4096 or not 1<=h<=4096:raise RuntimeError('invalid_dimensions')
        # One bounded frame, local PNG only, no network or other file inputs.
        proc=subprocess.Popen([ffmpeg,'-nostdin','-v','error','-threads','1','-protocol_whitelist','file,pipe','-f','png_pipe','-i',str(path),'-frames:v','1','-vf','scale=64:64:flags=area','-pix_fmt','rgb24','-f','rawvideo','pipe:1'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        try:
            raw,_=proc.communicate(timeout=5)
            if proc.returncode!=0:raise RuntimeError('capture_unavailable')
            return image_stats(raw,w,h)
        finally:
            if proc.poll() is None:proc.kill()
            proc.communicate()

def main():
    try:out=capture(int(sys.argv[1]),Path(sys.argv[2]));print(json.dumps({'ok':True,'stats':out},allow_nan=False))
    except Exception as e:
        allowed={'decoder_unavailable','focus_changed','invalid_capture','unsupported_capture','invalid_dimensions'}
        print(json.dumps({'ok':False,'error':str(e) if str(e) in allowed else 'capture_unavailable'}))
if __name__=='__main__':
    def stop(signum,frame):raise SystemExit(0)
    signal.signal(signal.SIGTERM,stop)
    main()
