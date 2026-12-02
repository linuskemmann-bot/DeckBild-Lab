"""Isolated Gamescope client. No graphics injection, no changes to game or Steam settings."""
import json, math, sys, time, os, subprocess, tempfile, signal
from pathlib import Path
from gamescope_metrics import GamescopeMetricsReader
from hardware import Hardware
from graphics import GraphicsReader
from render_bridge import read_packet
from realism_evidence import RealismEvidence

def emit(**data):
    print(json.dumps(data,allow_nan=False,separators=(',',':')),flush=True)

def capture_allowed(metrics):
    total=metrics.get('ram_total_mib');used=metrics.get('ram_used_mib')
    pressure=metrics.get('memory_pressure_avg10')
    return total is not None and used is not None and 0<=used<=total and total-used>=2048 and (pressure is None or pressure<=5)
_stop_requested=False
def request_stop(signum,frame):
    global _stop_requested
    _stop_requested=True

def main():
    reader=None; app=0; check=0.; samples=[]; deadline=time.monotonic()+2; last_error=0.
    realism=RealismEvidence(Path.home())
    hw=Hardware();metrics={};next_hw=0.;next_refresh=0.;next_graphics=0.;next_capture=time.monotonic()+120
    pref=Path(sys.argv[1]);bridge=Path(sys.argv[2]);capture_proc=None;capture_dir=None;capture_app=0;capture_deadline=0.
    def cleanup_capture():
        nonlocal capture_proc,capture_dir
        if capture_proc:
            if capture_proc.poll() is None:
                try:capture_proc.terminate()
                except ProcessLookupError:pass
                try:capture_proc.communicate(timeout=.75)
                except subprocess.TimeoutExpired:
                    try:capture_proc.kill()
                    except ProcessLookupError:pass
            capture_proc.communicate();capture_proc=None
        if capture_dir:capture_dir.cleanup();capture_dir=None
    try:
        while not _stop_requested:
            now=time.monotonic()
            if now>=check:
                check=now+3
                try: focused=int(GamescopeMetricsReader.get_focused_app_id() or 0)
                except Exception: focused=0
                # Steam UI and non-game sentinel IDs are not sessions.
                if focused in (0,769) or focused<0 or focused>0xffffffff:focused=0
                if focused!=app:
                    if samples and app: emit(kind='sample',app=app,ms=samples)
                    samples=[];metrics={};next_hw=0.
                    cleanup_capture()
                    if reader: reader.close();reader=None
                    app=focused
                    realism=RealismEvidence(Path.home())
                    emit(kind='focus',app=app)
                if app and reader is None:
                    try:
                        reader=GraphicsReader();reader.start(app)
                    except Exception:
                        if reader: reader.close()
                        reader=None;emit(kind='error',code='gamescope_unavailable')
            if app and now>=next_hw:
                next_hw=now+5
                if now>=next_refresh:hw.refresh();next_refresh=now+60
                metrics=hw.sample();emit(kind='hardware',app=app,metrics=metrics)
            if now>=next_graphics:
                next_graphics=now+5
                try: capture_enabled=json.loads(pref.read_text()) is True
                except (OSError,ValueError):capture_enabled=False
                if not capture_enabled or not capture_allowed(metrics):cleanup_capture()
                if app:
                    packet=read_packet(bridge,app)
                    emit(kind='graphics',app=app,display=reader.display_info if reader else {},bridge=packet,realism=realism.poll(app))
                    if capture_enabled and capture_proc is None and now>=next_capture:
                        next_capture=now+120
                        if not capture_allowed(metrics):
                            emit(kind='graphics_error',app=app,code='capture_memory_pressure')
                            continue
                        runtime=Path('/run/user')/str(os.getuid())
                        try:
                            if runtime.stat().st_uid!=os.getuid() or runtime.stat().st_mode&0o077:raise OSError()
                            capture_dir=tempfile.TemporaryDirectory(prefix='deckbild-lab-',dir=runtime)
                            capture_app=app;capture_deadline=now+18
                            capture_proc=subprocess.Popen([sys.executable,str(Path(__file__).with_name('graphics.py')),str(app),capture_dir.name],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
                        except OSError:
                            cleanup_capture();emit(kind='graphics_error',app=app,code='capture_runtime_unavailable')
            if capture_proc:
                if capture_proc.poll() is not None:
                    try:
                        result=json.loads(capture_proc.stdout.read(4096))
                        if capture_app==app:
                            if result.get('ok'):emit(kind='image_stats',app=app,stats=result['stats'])
                            else:emit(kind='graphics_error',app=app,code=result.get('error'))
                    except (ValueError,TypeError,KeyError):pass
                    cleanup_capture()
                elif now>capture_deadline:
                    cleanup_capture();emit(kind='graphics_error',app=app,code='capture_timeout')
            if reader:
                try:
                    for _,_,ms in reader.poll(.15):
                        if math.isfinite(ms) and 0<ms<=10000 and len(samples)<4096:samples.append(round(ms,4))
                except Exception:
                    reader.close();reader=None
                    if now-last_error>3:emit(kind='error',code='gamescope_disconnected');last_error=now
            else:time.sleep(.2)
            if time.monotonic()>=deadline:
                if app and samples:emit(kind='sample',app=app,ms=samples)
                if not samples:emit(kind='heartbeat',app=app)
                samples=[];deadline=time.monotonic()+2
    finally:
        # Flush the last incomplete batch before closing the pipe. A normal stop
        # does not discard the final two seconds of presentation telemetry.
        try:
            if app and samples:emit(kind="sample",app=app,ms=samples)
        finally:
            cleanup_capture()
            if reader:reader.close()
if __name__=='__main__':
    if sys.argv[1:]==['--idle-check']:
        try:idle=GamescopeMetricsReader.get_focused_app_id()==769
        except Exception:idle=False
        print(json.dumps('idle' if idle else 'busy_or_unknown'));sys.exit(0)
    signal.signal(signal.SIGTERM,request_stop)
    main()
