"""DeckBild Lab backend, intentionally unprivileged and independent."""
import asyncio,json,os,sys
from pathlib import Path
import decky
# Decky loads main.py dynamically; resolve only our sibling modules.
sys.path.insert(0,str(Path(__file__).resolve().parent))
from telemetry import Store
from private_sync import GitHubSync
class Plugin:
    async def _main(self):
        self.store=Store(Path(decky.DECKY_RUNTIME_DIR)/'reports')
        self.process=None;self.task=None;self.lock=asyncio.Lock();self.enabled=False
        self.sync=GitHubSync(Path(decky.DECKY_SETTINGS_DIR)/'private-upload.json')
        self.sync_lock=asyncio.Lock();self.sync_error=None;self.sync_count=0;self.closing=False
        self.synced=set();self.sync_task=asyncio.create_task(self._sync_loop())
        self.pref=Path(decky.DECKY_SETTINGS_DIR)/'recording-enabled.json'
        self.capture_pref=Path(decky.DECKY_SETTINGS_DIR)/'image-analysis.json'
        self.bridge=Path(decky.DECKY_RUNTIME_DIR)/'render-bridge.json'
        try: enabled=json.loads(self.pref.read_text()) is True
        except (OSError,ValueError):enabled=False
        if enabled:await self.set_recording(True)
    async def _sync_loop(self):
        while not self.closing:
            await asyncio.sleep(30)
            if self.closing:break
            async with self.sync_lock:
                if not self.sync.config():continue
                try:
                    reports=json.loads(self.store.export(limit=100))['reports']
                    for report in reports:
                        if report.get('status')=='recording' or not (report.get('sample_count') or report.get('hardware') or report.get('graphics')) or report.get('session_id') in self.synced:continue
                        if await asyncio.to_thread(self.sync.upload,report):
                            self.synced.add(report['session_id']);self.sync_count+=1;self.sync_error=None
                        break
                except Exception:self.sync_error='sync_failed'
    async def configure_upload(self,repo:str,token:str):
        async with self.sync_lock:
            try:await asyncio.to_thread(self.sync.configure,repo,token)
            except Exception:return {'ok':False,'error':'Private repo or authorization could not be verified'}
            self.synced.clear();self.sync_error=None
            return {'ok':True}
    async def disable_upload(self):
        async with self.sync_lock:
            self.sync.disable();self.synced.clear();self.sync_error=None
        return True
    async def _collect(self):
        try:
            while self.enabled:
                self.process=await asyncio.create_subprocess_exec('/usr/bin/python3','-u',str(Path(__file__).with_name('worker.py')),str(self.capture_pref),str(self.bridge),stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL,limit=131072)
                try:
                    while self.enabled:
                        try:line=await asyncio.wait_for(self.process.stdout.readline(),timeout=20)
                        except asyncio.TimeoutError:
                            self.store.error='worker_timeout';break
                        if not line:break
                        try:self.store.ingest(json.loads(line))
                        except (ValueError,TypeError):self.store.error='invalid_worker_data'
                finally:
                    await self._terminate()
                    self.store.finish('worker_stopped')
                if self.enabled:
                    self.store.error='worker_restart';await asyncio.sleep(5)
        except asyncio.CancelledError:raise
        except Exception:
            self.store.error='collector_error';self.enabled=False
        finally:
            await self._terminate()
            self.store.finish('stopped')
    async def _terminate(self):
        p=self.process;self.process=None
        if p and p.returncode is None:
            try:p.terminate()
            except ProcessLookupError:pass
            try:await asyncio.wait_for(p.wait(),2)
            except asyncio.TimeoutError:
                try:p.kill()
                except ProcessLookupError:pass
                await p.wait()
    async def set_recording(self,enabled:bool,persist=True):
        if not isinstance(enabled,bool):raise ValueError('boolean required')
        async with self.lock:
            if persist:
                self.pref.parent.mkdir(parents=True,exist_ok=True)
                tmp=self.pref.with_suffix('.tmp');fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC|os.O_NOFOLLOW,0o600)
                with os.fdopen(fd,'w') as f:json.dump(enabled,f)
                os.replace(tmp,self.pref)
            if enabled and not self.enabled:
                self.enabled=True;self.store.error=None;self.task=asyncio.create_task(self._collect())
            elif not enabled:
                self.enabled=False
                if self.task:
                    self.task.cancel()
                    try:await self.task
                    except asyncio.CancelledError:pass
                    self.task=None
                await self._terminate();self.store.finish('stopped')
        return await self.status()
    async def status(self):
        return {'recording':self.enabled,'session':self.store.report(),'error':self.store.error,'saved':len(list(self.store.path.glob('*.json'))),'effect':'unavailable','upload':'private_github' if self.sync.config() else 'local_only','sync_count':self.sync_count,'sync_error':self.sync_error,'hardware':self.store.latest_hw,'graphics':self.store.graphics_status(),'image_analysis':self.capture_enabled(),'bridge_path':str(self.bridge)}
    def capture_enabled(self):
        try:return json.loads(self.capture_pref.read_text()) is True
        except (OSError,ValueError):return False
    async def set_image_analysis(self,enabled:bool):
        if type(enabled) is not bool:raise ValueError('boolean required')
        self.capture_pref.parent.mkdir(parents=True,exist_ok=True)
        tmp=self.capture_pref.with_suffix('.tmp')
        fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'w') as f:json.dump(enabled,f)
        os.replace(tmp,self.capture_pref)
        return await self.status()
    async def adapter_launch_option(self):
        # Display only, never modify game launch options.
        return 'DECKBILD_LAB_BRIDGE='+__import__('shlex').quote(str(self.bridge))+' %command%'
    async def mark_issue(self,kind:str):
        return self.store.mark(kind)
    async def export_reports(self):
        self.store.checkpoint();return self.store.export()
    async def _unload(self):
        if hasattr(self,'lock'):await self.set_recording(False,persist=False)
        if hasattr(self,'sync_lock'):
            self.closing=True
            async with self.sync_lock:pass
            self.sync_task.cancel()
            try:await self.sync_task
            except asyncio.CancelledError:pass
    async def _uninstall(self):
        # Remove authorization, keep local reports.
        if hasattr(self,'sync'):self.sync.disable()
        if hasattr(self,'pref'):self.pref.unlink(missing_ok=True)
        if hasattr(self,'capture_pref'):self.capture_pref.unlink(missing_ok=True)
