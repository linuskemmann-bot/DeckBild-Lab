"""DeckBild Lab backend, intentionally unprivileged and independent."""
import asyncio,json,os,sys,time
from pathlib import Path
import decky
# Decky loads main.py dynamically; resolve only our sibling modules.
sys.path.insert(0,str(Path(__file__).resolve().parent))
from telemetry import Store
from worker_lifecycle import start_worker,stop_worker
from hardware_benchmark import HardwareBenchmark,FSRBenchmark
from native_alpha_private_probe import NextPrivateNativeAlphaProbe
from native_alpha_outbox import NativeAlphaOutbox
from benchmark_upload import BenchmarkOutbox,FSROutbox
from adapter_package import package_status
from launch_plan import plan_launch
from adapter_discovery import inspect_witcher
from private_sync import GitHubSync,error_code,pending_reports
from device_auth import DeviceLogin,refresh_config,TARGET_REPO
from fixed_measurement import FixedMeasurement
class Plugin:
    SYNC_INTERVAL=30
    async def _main(self):
        self.store=Store(Path(decky.DECKY_PLUGIN_RUNTIME_DIR)/'reports')
        self.process=None;self.task=None;self.lock=asyncio.Lock();self.enabled=False
        self.benchmark_outbox=BenchmarkOutbox(Path(decky.DECKY_PLUGIN_SETTINGS_DIR)/'realism-hardware-outbox')
        self.realism_benchmark=HardwareBenchmark(Path(__file__).resolve().parent/'realism-benchmark',getattr(decky,'DECKY_USER',None),self.benchmark_outbox.enqueue)
        self.fsr_outbox=FSROutbox(Path(decky.DECKY_PLUGIN_SETTINGS_DIR)/'fsr-hardware-outbox')
        self.fsr_benchmark=FSRBenchmark(Path(__file__).resolve().parent/'fsr-benchmark',getattr(decky,'DECKY_USER',None),self.fsr_outbox.enqueue)
        self.sync=GitHubSync(Path(decky.DECKY_PLUGIN_SETTINGS_DIR)/'private-upload.json')
        self.sync_lock=asyncio.Lock();self.sync_error=None;self.sync_count=0;self.closing=False;self.sync_pending=None;self.sync_last_ok=None;self.sync_verified=False
        self.sync_total=None;self.sync_other=None;self.sync_last_attempt=None
        self.synced=set();self.device=DeviceLogin()
        self.alpha_outbox=NativeAlphaOutbox(decky.DECKY_PLUGIN_SETTINGS_DIR)
        self.alpha_probe=NextPrivateNativeAlphaProbe(Path(__file__).resolve().parent/'native-alpha-probe',getattr(decky,'DECKY_USER',None),self.alpha_outbox)
        self.alpha_probe.recover()
        self.alpha_sync_error=None
        self.alpha_watch=None
        self.fixed=FixedMeasurement(self,decky.DECKY_PLUGIN_SETTINGS_DIR,decky.DECKY_PLUGIN_RUNTIME_DIR,getattr(decky,'DECKY_USER',None))
        self.pref=Path(decky.DECKY_PLUGIN_SETTINGS_DIR)/'recording-enabled.json'
        self.capture_pref=Path(decky.DECKY_PLUGIN_SETTINGS_DIR)/'image-analysis.json'
        self.bridge=Path(decky.DECKY_PLUGIN_RUNTIME_DIR)/'render-bridge.json'
        self.live_snapshot=self.bridge.with_name('live-metrics.json');self.live_written=0.
        # New fixed protocol is explicit; never resume legacy continuous capture.
        await self.fixed.recover()
        self.device_task=asyncio.create_task(self._device_loop());self.sync_task=asyncio.create_task(self._sync_loop())
    async def _sync_loop(self):
        while not self.closing:
            await self._sync_once()
            await asyncio.sleep(self.SYNC_INTERVAL)
    async def _sync_once(self,check=False):
        async with self.sync_lock:
            if self.closing:return
            fixed=getattr(self,'fixed',None)
            # Local report recovery must not depend on network or authentication.
            if fixed and fixed.phase=='save_failed' and fixed.report:
                try:
                    async with fixed.lock:
                        if fixed.phase=='save_failed' and not fixed.busy:await fixed.finish('interrupted')
                except (OSError,ValueError,TypeError,KeyError):fixed.error='save_failed'
            # Native probe local recovery is independent of the private connection.
            alpha=getattr(self,'alpha_probe',None)
            if alpha and alpha.pending_receipt is not None:
                try:alpha.persist()
                except (OSError,ValueError,TypeError,KeyError):pass
            if not self.sync.config():return
            try:
                cfg=self.sync.config()
                if cfg.get('auth')=='device':
                    refreshed=await asyncio.to_thread(refresh_config,cfg)
                    if refreshed!=cfg:self.sync.save_config(refreshed)
                # New runs have one canonical receipt. Old pending receipts still drain.
                fixed=getattr(self,'fixed',None)
                if fixed:
                    try:
                        if fixed.box.pending():
                            sent=await asyncio.to_thread(fixed.box.send_one)
                            if sent=='uploaded' and fixed.error=='sync_failed':fixed.error=None
                    except Exception:fixed.error='sync_failed'
                # New probe uses the same private repository guard and receipt semantics.
                if alpha:
                    try:
                        if self.alpha_outbox.pending():await asyncio.to_thread(self.alpha_outbox.send_one)
                        self.alpha_sync_error=None
                    except Exception:self.alpha_sync_error='sync_failed'
                # Preserve earlier pending synthetic reports.
                box=getattr(self,'benchmark_outbox',None)
                if box and box.pending():
                    try:await asyncio.to_thread(box.send_one,self.sync)
                    except Exception as e:box.error=error_code(e)
                fsr=getattr(self,'fsr_outbox',None)
                if fsr and fsr.pending():
                    try:await asyncio.to_thread(fsr.send_one,self.sync)
                    except Exception as e:fsr.error=error_code(e)
                retained=json.loads(self.store.export(limit=100))['reports']
                eligible=pending_reports(retained,set())
                self.synced=self.sync.confirmed_ids(retained)
                reports=pending_reports(retained,self.synced)
                self.sync_total=len(list(self.store.path.glob('*.json')))
                self.sync_other=max(0,self.sync_total-len(eligible))
                self.sync_count=len(eligible)-len(reports)
                self.sync_pending=len(reports)
                if reports:
                    self.sync_last_attempt=int(time.time())
                    report=reports[0]
                    if not await asyncio.to_thread(self.sync.upload,report):raise ValueError('upload not confirmed')
                    self.synced.add(report['session_id'])
                    self.sync.save_confirmed(retained,self.synced)
                    self.sync_count+=1;self.sync_pending-=1
                elif check or not self.sync_verified:
                    self.sync_last_attempt=int(time.time())
                    await asyncio.to_thread(self.sync.verify_private,self.sync.config())
                else:return
                self.sync_last_ok=int(time.time());self.sync_verified=True;self.sync_error=None
            except Exception as e:
                self.sync_error=error_code(e);self.sync_verified=False
    async def _device_loop(self):
        while not self.closing:
            await asyncio.sleep(2)
            async with self.sync_lock:
                if self.closing or self.device.state!='waiting':continue
                cfg=await asyncio.to_thread(self.device.poll)
                if cfg is None:continue
                try:
                    if cfg['repo']!=TARGET_REPO:raise ValueError('invalid repository')
                    await asyncio.to_thread(self.sync.verify_private,cfg)
                    self.sync.save_config(cfg)
                    self.synced.clear();self.sync_error=None;self.sync_count=0;self.sync_last_ok=int(time.time());self.sync_verified=True;self.sync_pending=None
                    self.sync_total=None;self.sync_other=None;self.sync_last_attempt=None
                    self.device.state='connected'
                except Exception:
                    self.device.state='repo_failed'
    async def start_device_login(self):
        async with self.sync_lock:
            if self.sync.config():
                return dict(self.device.status(),state='already_connected')
            return await asyncio.to_thread(self.device.start)
    async def cancel_device_login(self):
        async with self.sync_lock:self.device.cancel()
        return self.device.status()
    async def sync_now(self):
        # Explicit one-report retry, or read-only verification if no eligible report.
        await self._sync_once(check=True)
        return await self.status()
    async def configure_upload(self,repo:str,token:str):
        async with self.sync_lock:
            if hasattr(self,'device'):self.device.cancel()
            try:await asyncio.to_thread(self.sync.configure,repo,token)
            except Exception as e:return {'ok':False,'error':error_code(e)}
            self.synced.clear();self.sync_error=None;self.sync_count=0
            self.sync_last_ok=int(time.time());self.sync_verified=True;self.sync_pending=None
            self.sync_total=None;self.sync_other=None;self.sync_last_attempt=None
        return {'ok':True}
    async def disable_upload(self):
        async with self.sync_lock:
            self.sync.disable();self.synced.clear();
            if hasattr(self,'device'):self.device.cancel()
            self.sync_error=None
            self.sync_count=0;self.sync_pending=None;self.sync_last_ok=None;self.sync_verified=False
            self.sync_total=None;self.sync_other=None;self.sync_last_attempt=None
        return True
    async def _collect(self):
        try:
            while self.enabled:
                self.process=await start_worker('/usr/bin/python3','-u',str(Path(__file__).with_name('worker.py')),str(self.capture_pref),str(self.bridge),stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL,limit=131072)
                try:
                    while self.enabled:
                        try:line=await asyncio.wait_for(self.process.stdout.readline(),timeout=20)
                        except asyncio.TimeoutError:
                            self.store.error='worker_timeout';break
                        if not line:break
                        try:
                            self.store.ingest(json.loads(line))
                            self._publish_live()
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
    def _publish_live(self):
        # Local runtime only; no new upload, no GPU polling or injection.
        now=time.monotonic()
        if now-self.live_written<2:return
        self.live_written=now
        active=self.store.active
        recent=list(self.store.recent)
        if not active or not recent:
            self.live_snapshot.unlink(missing_ok=True)
            return
        g=self.store.graphics_status()
        packet=g['latest_adapter'] if g['adapter_state']=='live' else None
        # Mean frametime per consecutive sample block; not a wall-clock time axis.
        chunk=max(1,(len(recent)+47)//48)
        history=[round(sum(recent[i:i+chunk])/len(recent[i:i+chunk]),3) for i in range(0,len(recent),chunk)]
        data={'schema':1,'app_id':active['app_id'],'unix':int(time.time()),'presentation_fps':round(1000*len(recent)/sum(recent),2),'frametime_ms':round(sum(recent)/len(recent),3),'history_ms':history,'adapter':packet}
        tmp=self.live_snapshot.with_suffix('.tmp')
        try:
            fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC|os.O_NOFOLLOW,0o600)
            with os.fdopen(fd,'w') as f:json.dump(data,f,allow_nan=False,separators=(',',':'))
            os.replace(tmp,self.live_snapshot)
        except (OSError,ValueError):
            pass
    async def _terminate(self):
        p=self.process;self.process=None
        await stop_worker(p)

    async def set_recording(self,enabled:bool,persist=True):
        if not isinstance(enabled,bool):raise ValueError('boolean required')
        async with self.lock:
            if enabled and getattr(self,'fixed',None) and self.fixed.busy:return await self.status()
            if enabled and getattr(self,'alpha_probe',None) and self.alpha_probe.status()['state']=='running':return await self.status()
            if enabled and (self.realism_benchmark.status()['state']=='running' or (hasattr(self,'fsr_benchmark') and self.fsr_benchmark.status()['state']=='running')):return await self.status()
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
                self.live_snapshot.unlink(missing_ok=True)
        return await self.status()
    async def start_measurement(self,before=None,confirmed:bool=False):
        if confirmed is not True:return {'error':'confirmation_required'}
        return await self.fixed.begin(before)
    async def confirm_measurement(self,options:str):
        return await self.fixed.confirm(options)
    async def cancel_measurement(self):
        return await self.fixed.cancel()
    async def restore_measurement_profile(self,options:str,confirm:bool=False):
        return await self.fixed.restore(options,confirm is True)
    async def start_native_alpha_probe(self,confirmed:bool):
        # Match fixed.begin lock order: fixed.lock then plugin.lock.
        if confirmed is not True:return 'confirmation_required'
        async with self.fixed.lock:
            async with self.lock:
                if self.fixed.busy or self.fixed.phase=='save_failed' or getattr(self.fixed,'release_pending',None) or self.enabled or self.store.active:return 'measurement_running'
                if any(b.status()['state']=='running' for b in (self.realism_benchmark,self.fsr_benchmark,self.alpha_probe)):return 'already_running'
                try:
                    if not await self.fixed.idle():return 'close_games'
                except Exception:return 'close_games'
                result=self.alpha_probe.start(True,False)
                if result=='started':self.alpha_watch=asyncio.create_task(self._watch_alpha_probe(self.alpha_probe.task))
                return result
    async def _watch_alpha_probe(self,task):
        try:
            while task is self.alpha_probe.task and not task.done():
                done,_=await asyncio.wait((task,),timeout=2)
                if done or task is not self.alpha_probe.task:return
                idle=await self.fixed.idle()
                if not idle and task is self.alpha_probe.task and not task.done():
                    await self.alpha_probe.stop();return
        except asyncio.CancelledError:raise
        except Exception:
            if task is self.alpha_probe.task and not task.done():await self.alpha_probe.stop()
    async def stop_native_alpha_probe(self):
        async with self.lock:
            if self.alpha_watch and not self.alpha_watch.done():
                self.alpha_watch.cancel()
                try:await self.alpha_watch
                except asyncio.CancelledError:pass
            self.alpha_watch=None
            return await self.alpha_probe.stop()
    async def native_alpha_probe_status(self):
        return dict(self.alpha_probe.status(),report=self.alpha_probe.report,delivery=self.alpha_probe.delivery(),sync_error=self.alpha_sync_error)
    async def start_realism_benchmark(self,confirmed:bool):
        # Serialize against measurement start; an active recording is never
        # an idle benchmark environment, even if no game is focused.
        async with self.lock:
            if getattr(self,'fixed',None) and self.fixed.busy:return 'measurement_running'
            if getattr(self,'alpha_probe',None) and self.alpha_probe.status()['state']=='running':return 'already_running'
            if confirmed is not True or self.enabled or self.store.active:return 'close_games'
            # Require positive Gamescope idle evidence, not a missing/stale session.
            try:
                result=await self._helper(Path(__file__).with_name('worker.py'),'--idle-check',timeout=6)
                if result!='idle':return 'close_games'
            except (OSError,ValueError,TypeError):return 'close_games'
            if (hasattr(self,'fsr_benchmark') and self.fsr_benchmark.status()['state']=='running'):return 'already_running'
            return self.realism_benchmark.start(True,False)
    async def start_fsr_benchmark(self,confirmed:bool):
        async with self.lock:
            if getattr(self,'fixed',None) and self.fixed.busy:return 'measurement_running'
            if getattr(self,'alpha_probe',None) and self.alpha_probe.status()['state']=='running':return 'already_running'
            if confirmed is not True or self.enabled or self.store.active:return 'close_games'
            if self.realism_benchmark.status()['state']=='running':return 'already_running'
            try:
                if await self._helper(Path(__file__).with_name('worker.py'),'--idle-check',timeout=6)!='idle':return 'close_games'
            except (OSError,ValueError,TypeError):return 'close_games'
            return self.fsr_benchmark.start(True,False)
    async def stop_fsr_benchmark(self):
        return await self.fsr_benchmark.stop()
    async def export_fsr_benchmark(self):
        return self.fsr_benchmark.export()
    async def stop_realism_benchmark(self):
        return await self.realism_benchmark.stop()
    async def export_realism_benchmark(self):
        return self.realism_benchmark.export()
    async def status(self):
        return {'fixed':self.fixed.state() if hasattr(self,'fixed') else None,'fsr_benchmark':dict(self.fsr_benchmark.status(),**self.fsr_outbox.status(bool(self.sync.config() and self.sync.config()['repo'].lower()==TARGET_REPO.lower()))) if hasattr(self,'fsr_benchmark') else {'state':'idle','ready':False},'realism_benchmark':dict(self.realism_benchmark.status(),**self.benchmark_outbox.status(bool(self.sync.config() and self.sync.config()['repo'].lower()==TARGET_REPO.lower()))),'recording':self.enabled,'session':self.store.report(),'error':self.store.error,'saved':len(list(self.store.path.glob('*.json'))),'effect':'unavailable','realism_evidence':self.store.realism_status(),'upload':'private_github' if self.sync.config() else 'local_only','sync_count':self.sync_count,'sync_error':self.sync_error,'sync_pending':self.sync_pending,'sync_total':getattr(self,'sync_total',None),'sync_other':getattr(self,'sync_other',None),'sync_worker_active':bool(getattr(self,'sync_task',None) and not self.sync_task.done()),'sync_last_attempt':getattr(self,'sync_last_attempt',None),'sync_last_ok':self.sync_last_ok,'sync_verified':self.sync_verified,'hardware':self.store.latest_hw,'graphics':self.store.graphics_status(),'image_analysis':self.capture_enabled(),'adapter_package':package_status(Path(__file__).resolve().parent),'bridge_path':str(self.bridge),'device_login':self.device.status()}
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
    async def _helper(self,path,*args,timeout=30,**kwargs):
        p=None
        try:
            p=await start_worker('/usr/bin/python3','-E','-s',str(path),*args,
                stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL,**kwargs)
            out,_=await asyncio.wait_for(p.communicate(),timeout)
            if p.returncode!=0 or len(out)>8192:return 'filesystem_conflict'
            result=json.loads(out)
            return result if isinstance(result,str) else 'filesystem_conflict'
        except (asyncio.TimeoutError,OSError,ValueError,TypeError):return 'filesystem_conflict'
        finally:await stop_worker(p)
    async def inspect_adapter_game(self):
        # Never infer the Steam home from the privileged service account.
        home=getattr(decky,'DECKY_USER_HOME',None)
        if not home:
            import pwd
            user=getattr(decky,'DECKY_USER',None)
            if user and user!='root':
                try: home=pwd.getpwnam(user).pw_dir
                except KeyError: pass
        return await asyncio.to_thread(inspect_witcher,home)
    async def manage_adapter_game(self,mode:str,action:str,confirmed:bool):
        if mode not in ('DX11','DX12') or action not in ('install','remove') or confirmed is not True:
            return 'confirmation_required'
        if self.store.active and self.store.active.get('app_id')==292030:
            return 'game_running'
        import pwd
        user=getattr(decky,'DECKY_USER',None)
        if not user or user=='root':return 'wrong_user'
        try:
            pw=pwd.getpwnam(user)
            if pw.pw_uid==0 or os.geteuid() not in (0,pw.pw_uid):return 'wrong_user'
            kwargs=dict(user=pw.pw_uid,group=pw.pw_gid,extra_groups=[]) if os.geteuid()==0 else {}
            async with self.lock:
                return await self._helper(Path(__file__).resolve().with_name('adapter_install.py'),mode,action,'confirmed',str(self.bridge),
                    env={'HOME':pw.pw_dir,'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'},**kwargs)
        except (OSError,ValueError,KeyError,TypeError):return 'filesystem_conflict'
    async def optiscaler_adapter(self,action:str,confirmed:bool=False):
        if action not in ('check','connect','disconnect'):return 'unsupported'
        if action!='check' and confirmed is not True:return 'confirmation_required'
        # The non-root helper checks the actual Witcher process before every write.
        # A stale Gamescope recording must not indefinitely prevent cleanup.
        import pwd
        user=getattr(decky,'DECKY_USER',None)
        if not user or user=='root':return 'wrong_user'
        p=None
        try:
            pw=pwd.getpwnam(user)
            if pw.pw_uid==0 or os.geteuid() not in (0,pw.pw_uid):return 'wrong_user'
            kwargs=dict(user=pw.pw_uid,group=pw.pw_gid,extra_groups=[]) if os.geteuid()==0 else {}
            async with self.lock:
                return await self._helper(Path(__file__).resolve().with_name('optiscaler_setup.py'),action,str(self.bridge),'confirmed' if confirmed else 'check',
                    env={'HOME':pw.pw_dir,'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'},**kwargs)
        except (OSError,ValueError,KeyError,TypeError):return 'filesystem_conflict'
    async def plan_adapter_launch(self,current:str,action:str):
        return plan_launch(current,str(self.bridge),action)
    async def adapter_launch_option(self):
        # Display only, never modify game launch options.
        return 'DECKBILD_LAB_BRIDGE='+__import__('shlex').quote(str(self.bridge))+' %command%'
    async def mark_issue(self,kind:str):
        return self.store.mark(kind)
    async def export_reports(self):
        self.store.checkpoint();return self.store.export()
    async def _unload(self):
        if hasattr(self,'alpha_probe'):await self.stop_native_alpha_probe()
        if hasattr(self,'fixed'):await self.fixed.cancel()
        if hasattr(self,'fsr_benchmark'):await self.fsr_benchmark.stop()
        if hasattr(self,'realism_benchmark'):await self.realism_benchmark.stop()
        if hasattr(self,'lock'):await self.set_recording(False,persist=False)
        if hasattr(self,'sync_lock'):
            self.closing=True
            async with self.sync_lock:pass
            self.device_task.cancel()
            try:await self.device_task
            except asyncio.CancelledError:pass
            self.sync_task.cancel()
            try:await self.sync_task
            except asyncio.CancelledError:pass
    async def _uninstall(self):
        # Remove authorization, keep local reports.
        if hasattr(self,'sync'):self.sync.disable()
        if hasattr(self,'pref'):self.pref.unlink(missing_ok=True)
        if hasattr(self,'capture_pref'):self.capture_pref.unlink(missing_ok=True)
