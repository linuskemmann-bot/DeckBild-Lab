"""Fixed single-button Lab controller. Existing benchmark workloads are unchanged."""
import asyncio,json,os,re,socket,stat,struct,tempfile,time,uuid
from pathlib import Path
from hardware import Hardware
from hardware_benchmark import HardwareBenchmark,FSRBenchmark
from benchmark_upload import canonical as canonical_hardware
from fsr_report import canonical as canonical_fsr
from observation_sync import encode as observation_encode
from fixed_report import SCHEMA,STAGES,TERMINAL,FixedOutbox,performance,render_inputs
from telemetry import Store
from worker_lifecycle import start_worker,stop_worker,request_worker_stop

def observer_reason(error):
    # Only stable, public reason codes are retained; never raw exception text.
    if isinstance(error,(OSError,asyncio.TimeoutError)):return "bridge_unavailable"
    code=str(error)
    if code in {"observation_log_missing","observation_log_unsafe","observation_log_stale","observation_log_changed","observation_backend_missing","observation_log_incomplete","observation_log_invalid","game_not_observed"}:return code
    if code in ("profile_not_confirmed","observer_not_loaded"):return "observer_not_loaded"
    if code in ("profile_changed","observer_profile_changed"):return "observer_profile_changed"
    if code in ("bridge_unavailable","observation_invalid_receipt","bridge_failed","session_missing","invalid_phase","response_limit","observation_collect_failed","bridge_probe_failed","observer_profile_check_failed","observer_pin_unavailable","observer_profile_read_failed","observer_profile_record_invalid","observer_game_lookup_failed","observer_patch_check_failed","observation_module_unavailable","observation_journal_failed"):return code
    return "observation_missing"

class Bridge:
    def __init__(self,settings):
        self.path=Path(settings).parent/"DeckBild"/"fixed-measurement.sock"
    async def request(self,run,op,**kw):
        s=self.path.lstat()
        if not stat.S_ISSOCK(s.st_mode) or s.st_uid!=os.geteuid() or s.st_mode&0o077:raise ValueError("bridge_unavailable")
        reader,writer=await asyncio.wait_for(asyncio.open_unix_connection(str(self.path),limit=1024*1024+1),5)
        try:
            sock=writer.get_extra_info("socket")
            _,uid,_=struct.unpack("3i",sock.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,struct.calcsize("3i")))
            if uid!=os.geteuid():raise ValueError("bridge_unavailable")
            data=json.dumps(dict(schema=1,run=run,op=op,**kw),allow_nan=False).encode()
            if len(data)>32768:raise ValueError("bridge_unavailable")
            writer.write(data+b"\n");await writer.drain()
            raw=await asyncio.wait_for(reader.readline(),180 if op=="prepare" else 30)
            if not raw.endswith(b"\n") or len(raw)>1024*1024+1:raise ValueError("bridge_unavailable")
            result=json.loads(raw)
            if result.get("ok") is not True:raise ValueError(result.get("error","bridge_unavailable"))
            return result["result"]
        finally:
            writer.close()
            try:await writer.wait_closed()
            except OSError:pass

def atomic(path,data):
    fd,name=tempfile.mkstemp(prefix=".fixed-",dir=path.parent)
    try:
        with os.fdopen(fd,"w") as f:json.dump(data,f,allow_nan=False,separators=(",",":"));f.flush();os.fsync(f.fileno())
        os.replace(name,path)
        dfd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:os.fsync(dfd)
        finally:os.close(dfd)
    finally:Path(name).unlink(missing_ok=True)

class FixedMeasurement:
    def __init__(self,plugin,settings,runtime,user):
        self.plugin=plugin;self.settings=Path(settings);self.runtime=Path(runtime);self.user=user
        self.settings.mkdir(parents=True,exist_ok=True)
        s=self.settings.lstat()
        if not stat.S_ISDIR(s.st_mode) or s.st_uid!=os.geteuid() or s.st_mode&0o022:raise ValueError("unsafe settings")
        self.state_path=self.settings/"fixed-measurement-state.json"
        self.box=FixedOutbox(settings);self.bridge=Bridge(settings);self.lock=asyncio.Lock()
        self.report=None;self.phase="idle";self.task=None;self.benchmark=None;self.store=None;self.process=None
        self.options=None;self.error=None;self.elapsed=0;self.receipt=None;self.release_pending=None
        self.live_start=False;self.stop_requested=False;self.cleanup_error=None;self.standalone=False;self.render_profiler=None
    @property
    def busy(self):return self.phase not in ("idle","finished","save_failed") or bool(self.task and not self.task.done() and self.task is not asyncio.current_task())
    def persist(self):
        atomic(self.state_path,{"phase":self.phase,"report":self.report,"release_pending":self.release_pending,"receipt":self.receipt})
    def slot(self,name,status,reason,data=None):
        self.report["stages"][name]={"status":status,"reason":reason,"data":data};self.persist()
    def state(self):
        slots={} if not self.report else {k:{"status":v["status"],"reason":v["reason"]} for k,v in self.report["stages"].items()}
        try:
            pending=len(self.box.pending());uploaded=len(list(self.box.path.glob("*.sent")))
        except (ValueError,OSError):pending=uploaded=None
        gameplay_data=self.report["stages"]["gameplay"].get("data") if self.report else None
        inputs=gameplay_data.get("render_inputs") if isinstance(gameplay_data,dict) else None
        return {"active":self.busy,"phase":self.phase,"stages":slots,"render_inputs":{k:v["status"] for k,v in inputs.items()} if inputs else None,"elapsed_s":self.elapsed,"progress":self.benchmark.progress if self.benchmark else self.provider_status_text(),
                "pending":pending,"uploaded":uploaded,"connected":bool(self.box.sync.config()),"error":self.error,"run_id":self.report["run_id"] if self.report else None,
                "cleanup_pending":bool(self.release_pending),"cleanup_error":self.cleanup_error,
                "selection":((self.report["stages"]["environment"].get("data") or {}).get("requested_profile")) if self.report else None,
                "delivery":"uploaded" if self.receipt and (self.box.path/(self.receipt+".sent")).is_file() else "pending" if self.receipt else "idle"}
    def provider_status_text(self):
        from provider_trial_receipt import status_text
        row=(self.report or {}).get("stages",{}).get("fsr",{})
        from namespace_trial_receipt import status_text as namespace_text
        data=row.get("data") or {}
        return " ".join(x for x in (status_text(data.get("provider_trial")),namespace_text(data.get("namespace_trial"))) if x)
    async def release(self):
        if not self.release_pending:return
        try:
            result=await self.bridge.request(self.release_pending,"release")
            if result.get("phase")!="released":return
        except ValueError as e:
            if str(e)!="session_missing":
                self.cleanup_error=self.cleanup_reason(e);return
        except (OSError,asyncio.TimeoutError) as e:
            self.cleanup_error=self.cleanup_reason(e);return
        self.release_pending=None;self.cleanup_error=None;self.persist()
    def cleanup_reason(self,e):
        if isinstance(e,(OSError,asyncio.TimeoutError)):return "bridge_unavailable"
        code=str(e)
        return code if code in ("game_running","profile_changed","profile_recovery_required","launch_not_confirmed","bridge_unavailable") else "profile_recovery_required"
    async def restore(self,options,confirm=False):
        async with self.lock:
            if self.busy or not self.release_pending:return {"phase":"idle"}
            if type(options) is not str or len(options.encode())>16384:return {"error":"launch_not_confirmed"}
            try:
                result=await self.bridge.request(self.release_pending,"restore_confirm" if confirm else "restore_plan",options=options)
                if result.get("phase")=="released":
                    self.release_pending=None;self.cleanup_error=None;self.persist()
                return result
            except ValueError as e:
                if str(e)=="session_missing":
                    self.release_pending=None;self.cleanup_error=None;self.persist();return {"phase":"released"}
                self.cleanup_error=self.cleanup_reason(e);return {"error":self.cleanup_error}
            except (OSError,asyncio.TimeoutError) as e:
                self.cleanup_error=self.cleanup_reason(e);return {"error":self.cleanup_error}
    def checkpoint_path(self,run):
        if type(run) is not str or not re.fullmatch(r"[a-f0-9]{32}",run):raise ValueError("invalid run")
        base=self.settings/"fixed-sessions"
        base.mkdir(mode=0o700,exist_ok=True)
        st=base.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.geteuid() or st.st_mode&0o077:raise ValueError("unsafe checkpoints")
        root=base/run
        if root.exists() or root.is_symlink():
            st=root.lstat()
            if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.geteuid() or st.st_mode&0o077:raise ValueError("unsafe checkpoints")
        return root
    def recovered_gameplay(self):
        # A reboot or worker failure may interrupt the live controller. Recover only
        # validated, private checkpoints belonging to this run; never invent FSR data.
        from observation_sync import read_private
        try:root=self.checkpoint_path(self.report["run_id"])
        except (OSError,ValueError,TypeError):return None
        if not root.is_dir():return None
        segments=[]
        for path in sorted(root.glob("*.json"))[:100]:
            if not re.fullmatch(r"[a-f0-9]{32}",path.stem):continue
            try:
                raw=json.loads(read_private(path,65536))
                if raw.get("app_id")==292030 and raw.get("session_id")==path.stem:segments.append(performance(raw))
            except (OSError,ValueError,TypeError,KeyError):continue
        if not segments:return None
        total=len(segments);retained=segments if total<=20 else segments[:10]+segments[-10:]
        return {"duration_s":min(3600,sum(s["duration_s"] for s in segments)),"segments":retained,"segments_total":total,
                "performance_status":"partial" if any(s["sample_count"] for s in retained) else "missing",
                "observation_status":"missing","observation":None}
    async def recover(self):
        try:
            from observation_sync import read_private
            saved=json.loads(read_private(self.state_path,1024*1024+32768))
        except FileNotFoundError:return
        except (ValueError,OSError,TypeError):
            self.phase="save_failed";self.error="invalid_saved_run";return
        # A malformed state file is retained for diagnosis, never overwritten.
        if type(saved) is not dict or set(saved)!={"phase","report","release_pending","receipt"}:
            self.phase="save_failed";self.error="invalid_saved_run";return
        report=saved["report"];pending=saved["release_pending"];receipt=saved["receipt"]
        if (saved["phase"] not in ("idle","preparing","prepared","hardware","fsr","waiting_game","gameplay","close_game","finished","save_failed")
            or pending is not None and (type(pending) is not str or not re.fullmatch(r"[a-f0-9]{32}",pending))
            or receipt is not None and (type(receipt) is not str or not re.fullmatch(r"[a-f0-9]{64}",receipt))
            or type(report) is not dict or type(report.get("run_id")) is not str or not re.fullmatch(r"[a-f0-9]{32}",report["run_id"])
            or type(report.get("stages")) is not dict or set(report["stages"])!=set(STAGES)
            or any(type(v) is not dict or set(v)!={"status","reason","data"} for v in report["stages"].values())
            or type(report.get("started_unix")) is not int or type(report.get("finished_unix")) is not int
            or pending is not None and pending!=report["run_id"]):
            self.phase="save_failed";self.error="invalid_saved_run";return
        self.report=report;self.release_pending=pending;self.receipt=receipt
        self.phase=saved.get("phase","idle")
        if self.report and self.phase!="finished":
            # Never rerun half of a fixed workload after a plugin reload.
            await self.finish("interrupted")
        if self.phase=="finished":await self.release()
    async def idle(self):
        try:return await self.plugin._helper(Path(__file__).with_name("worker.py"),"--idle-check",timeout=6)=="idle"
        except (OSError,ValueError,TypeError):return False
    def record_selection(self,result):
        from fixed_report import environment
        value=result.get("selection")
        if value is None:return
        row=self.report["stages"]["environment"]
        if row.get("data") is None:return
        data={**row["data"],"requested_profile":value}
        environment(data)
        self.slot("environment",row["status"],row["reason"],data)
    async def begin(self,before):
        async with self.lock:
            if before is not None and (type(before) is not str or len(before.encode())>16384):return {"error":"launch_not_confirmed"}
            if self.phase=="prepared" and self.report:
                if before is None:return {"error":"measurement_busy"}
                try:
                    result=await self.bridge.request(self.report["run_id"],"prepare",before=before,consent=True)
                    self.record_selection(result)
                    return result
                except (ValueError,OSError,asyncio.TimeoutError):
                    await self.finish("profile_prepare_failed")
                    return {"error":"profile_prepare_failed"}
            if self.busy or self.phase=="save_failed":return {"error":"measurement_busy"}
            await self.release()
            if self.release_pending:return {"error":"cleanup_pending"}
            # Never overwrite the recovery journal when the durable queue is full.
            try:
                if len(self.box.pending())>=128:return {"error":"outbox_full"}
            except (OSError,ValueError):return {"error":"save_failed"}
            if any(b is not None and b.status()["state"]=="running" for b in (self.plugin.realism_benchmark,self.plugin.fsr_benchmark,getattr(self.plugin,"alpha_probe",None))):
                return {"error":"measurement_busy"}
            self.live_start=not await self.idle();self.stop_requested=False;self.standalone=False;self.render_profiler=None
            await self.plugin.set_recording(False,persist=False)
            self.report={"schema":SCHEMA,"run_id":uuid.uuid4().hex,"started_unix":int(time.time()),"finished_unix":0,
                         "runtime_approved":False,"execution":False,"stages":{s:{"status":"pending","reason":"not_started","data":None} for s in STAGES},"summary":{}}
            self.phase="preparing";self.error=None;self.elapsed=0;self.receipt=None
            self.release_pending=None if self.live_start else self.report["run_id"]
            try:
                self.persist()
            except (OSError,ValueError,TypeError):
                self.phase="save_failed";self.error="save_failed"
                return {"error":"save_failed"}
            try:
                hw=Hardware().sample()
                data={"lab_version":"0.4.63","bridge_protocol":1,"requested_profile":{"app_id":292030,"api":"unknown","scale":"unknown","fg":"unknown"},"hardware":hw}
                self.slot("environment","passed" if hw else "partial","ok" if hw else "missing_sensors",data)
                if self.live_start:
                    self.phase="gameplay";self.persist()
                    self.task=asyncio.create_task(self.run())
                    return {"phase":"gameplay","live":True}
                try:
                    result=await self.bridge.request(self.report["run_id"],"prepare",before=before,consent=True)
                except FileNotFoundError:
                    if before is not None:raise
                    # Missing local socket: no remote preparation could take place.
                    # Standalone Gamescope telemetry needs no graphics adapter.
                    self.release_pending=None;self.standalone=True;self.options=None
                    self.phase="hardware";self.persist()
                    self.task=asyncio.create_task(self.run())
                    return {"phase":"hardware","no_options":True,"standalone":True}
                self.record_selection(result)
                if result.get("no_options") is True:
                    confirmed=await self.bridge.request(self.report["run_id"],"confirm",options=None)
                    if confirmed.get("phase")!="confirmed":raise ValueError("profile_prepare_failed")
                    self.options=None;self.phase="hardware";self.persist()
                    self.task=asyncio.create_task(self.run())
                    return {"phase":"hardware","no_options":True}
                if result.get("phase")!="needs_options" and type(result.get("launch")) is not str:raise ValueError("profile_prepare_failed")
                self.phase="prepared";self.persist();return result
            except (ValueError,OSError,asyncio.TimeoutError) as e:
                self.error="bridge_unavailable" if isinstance(e,(OSError,asyncio.TimeoutError)) or str(e)=="bridge_unavailable" else "profile_prepare_failed"
                await self.finish(self.error);return {"error":self.error}
    async def confirm(self,options):
        async with self.lock:
            if self.phase!="prepared":return {"error":"invalid_phase"}
            try:await self.bridge.request(self.report["run_id"],"confirm",options=options)
            except (ValueError,OSError,asyncio.TimeoutError):return {"error":"launch_not_confirmed"}
            self.options=options;self.phase="hardware";self.persist()
            self.task=asyncio.create_task(self.run());return self.state()
    async def measure_benchmark(self,name,kind,validator):
        self.phase=name;self.slot(name,"running","not_started")
        if not await self.idle():self.slot(name,"blocked","idle_unknown");return
        root=Path(__file__).resolve().parent/("realism-benchmark" if name=="hardware" else "fsr-benchmark")
        self.benchmark=kind(root,self.user,None)
        if name=="fsr":
            profile=((self.report or {}).get("stages",{}).get("environment",{}).get("data") or {}).get("requested_profile",{})
            self.benchmark.managed_profile=profile.get("scale") in ("fsr3","fsr4") and profile.get("fg")=="off"
        try:
            result=self.benchmark.start(True,False)
            if result!="started":
                self.slot(name,"blocked","package_missing" if result=="package_missing" else "benchmark_failed");return
            # Stop the synthetic workload if the user launches a game during it.
            while not self.benchmark.task.done():
                done,_=await asyncio.wait((self.benchmark.task,),timeout=2)
                if not done and not await self.idle():
                    await self.benchmark.stop()
                    self.slot(name,"blocked","game_running");return
            await self.benchmark.task
            report=self.benchmark.report
            if report is None:self.slot(name,"failed","benchmark_failed");return
            try:data=validator(report)
            except (ValueError,TypeError,KeyError):self.slot(name,"failed","benchmark_failed");return
            complete=self.benchmark.state=="complete"
            if name=="fsr" and complete:
                complete=data.get("status")=="passed" and data.get("timing",{}).get("status")=="passed"
            self.slot(name,"passed" if complete else "failed","ok" if complete else "incomplete_timing" if name=="fsr" and data.get("status")=="passed" else "benchmark_failed",data)
        finally:
            await self.benchmark.stop();self.benchmark=None
    async def collector(self):
        # Dedicated store, no legacy per-segment upload. No image capture.
        self.process=await start_worker("/usr/bin/python3","-u",str(Path(__file__).with_name("worker.py")),str(self.store.path/"no-image.json"),str(self.plugin.bridge),
                        stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL,limit=131072)
        try:
            while True:
                line=await asyncio.wait_for(self.process.stdout.readline(),20)
                if not line:break
                data=json.loads(line)
                if data.get("kind")=="focus" and data.get("app")!=292030:
                    self.store.focus(0)
                elif data.get("app")==292030 or data.get("kind")=="error":
                    self.store.ingest(data)
        except (OSError,ValueError,TypeError,asyncio.TimeoutError):self.store.error="collector_error"
        finally:
            p=self.process;self.process=None
            await stop_worker(p);self.store.finish("stopped")
    async def drain_collector(self,worker):
        # Do not cancel the pipe reader until the owned worker has flushed.
        if self.process is not None:
            request_worker_stop(self.process)
            try:
                await asyncio.wait_for(asyncio.shield(worker),4)
                return
            except asyncio.TimeoutError:
                self.store.error="collector_error"
            except (OSError,ValueError,TypeError):
                self.store.error="collector_error"
        worker.cancel()
        try:await worker
        except asyncio.CancelledError:pass
        except (OSError,ValueError,TypeError):self.store.error="collector_error"
    async def vulkan_capability_receipt(self,account):
        from vulkan_capabilities import empty,canonical
        p=None
        if not account.pw_uid or os.geteuid() not in (0,account.pw_uid):return empty()
        try:
            kwargs={}
            if os.geteuid()==0:
                kwargs=dict(user=account.pw_uid,group=account.pw_gid,extra_groups=os.getgrouplist(account.pw_name,account.pw_gid))
            p=await start_worker("/usr/bin/python3","-E","-s",str(Path(__file__).resolve().with_name("vulkan_capabilities.py")),
                stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL,
                env={"HOME":account.pw_dir,"PATH":"/usr/bin:/bin","LANG":"C","VK_LOADER_LAYERS_DISABLE":"~implicit~"},**kwargs)
            out,_=await asyncio.wait_for(p.communicate(),8)
            if p.returncode!=0 or len(out)>8192:return empty()
            return canonical(json.loads(out))
        except (OSError,ValueError,TypeError,KeyError,asyncio.TimeoutError):return empty()
        finally:await stop_worker(p)
    async def material_inventory_receipt(self):
        import pwd
        from material_inventory import empty,canonical
        p=None
        try:
            account=pwd.getpwnam(self.user) if self.user else pwd.getpwuid(os.geteuid())
            if not account.pw_uid or os.geteuid() not in (0,account.pw_uid):return empty()
            kwargs={}
            if os.geteuid()==0:
                kwargs=dict(user=account.pw_uid,group=account.pw_gid,extra_groups=[])
            p=await start_worker("/usr/bin/python3","-E","-s",str(Path(__file__).resolve().with_name("material_inventory.py")),
                stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL,
                env={"HOME":account.pw_dir,"PATH":"/usr/bin:/bin","LANG":"C"},**kwargs)
            out,_=await asyncio.wait_for(p.communicate(),18)
            if p.returncode!=0 or len(out)>128*1024:return empty()
            return canonical(json.loads(out))
        except asyncio.TimeoutError:return empty("timeout")
        except (OSError,ValueError,TypeError,KeyError):return empty()
        finally:await stop_worker(p)
    async def native_route(self):
        import pwd
        from native_route import evidence
        from fixed_report import environment
        from render_inventory import Profiler,static_inventory,canonical
        row=self.report["stages"]["environment"]
        data=row.get("data")
        if not data or data["requested_profile"]["scale"] not in ("stock","unknown"):return
        if self.render_profiler is None:self.render_profiler=Profiler()
        inventory=data.get("render_inventory")
        catalog=data.get("interface_catalog")
        capabilities=data.get("vulkan_capabilities")
        compatibility=data.get("observer_preflight")
        if inventory is not None and len(inventory["runtime_samples"])>=5:return
        try:
            account=pwd.getpwnam(self.user) if self.user else pwd.getpwuid(os.geteuid())
            home=Path(account.pw_dir);uid=account.pw_uid
            profiler=self.render_profiler
            if compatibility is None:
                from observer_preflight import scan as scan_observer
                compatibility=await asyncio.to_thread(scan_observer,home,uid)
            if catalog is None:
                from interface_catalog import scan as scan_catalog
                try:catalog=await asyncio.to_thread(scan_catalog,home)
                except (OSError,ValueError,TypeError,KeyError):pass
            if capabilities is None:capabilities=await self.vulkan_capability_receipt(account)
            def scan():
                base=static_inventory(home) if inventory is None else {k:v for k,v in inventory.items() if k!="runtime_samples"}
                samples=[] if inventory is None else list(inventory["runtime_samples"])
                def capture(p,raw,owner):samples.append(profiler.capture(p,raw,owner))
                route,abi=evidence(home,uid,on_match=capture)
                return route,abi,canonical({**base,"runtime_samples":samples})
            result,abi,inventory=await asyncio.to_thread(scan)
        except (OSError,ValueError,TypeError,KeyError):
            result={"state":"unavailable","api":"unknown","modules":[]}
            abi={"loader_import":"unknown","loader_exports":"unknown","dispatch_verified":False,"imported_symbols":[],"exported_symbols":[]}
        old=data.get("native_route")
        if old and old["state"]=="mapped_game" and (result["state"]!="mapped_game" or not result["modules"]):result=old
        if abi["loader_exports"]=="unknown" and "native_abi" in data:abi=data["native_abi"]
        data={**data,"native_route":result,"native_abi":abi}
        if inventory is not None:data["render_inventory"]=inventory
        if catalog is not None:data["interface_catalog"]=catalog
        if capabilities is not None:data["vulkan_capabilities"]=capabilities
        if compatibility is not None:data["observer_preflight"]=compatibility
        environment(data)
        self.slot("environment",row["status"],row["reason"],data)
    async def final_observation(self,run,ended):
        from observation_transport import final_receipt
        return await final_receipt(self.bridge,run,ended)
    async def measure_game(self):
        self.phase="waiting_game";self.slot("gameplay","running","not_started")
        run=self.report["run_id"]
        attached=False;observation_error=None;native_protocol=False;route_protocol=False;direct_protocol=False;live_protocol=False
        try:
            if self.live_start:
                # Journal the ownership before IPC; an ambiguous response must not strand a session.
                self.release_pending=run;self.persist()
                result=await self.bridge.request(run,"attach")
                self.record_selection(result)
            elif self.standalone:raise ValueError("bridge_unavailable")
            else:result=await self.bridge.request(run,"arm",options=self.options)
            attached=True
            live_protocol=type(result.get("live_readback_protocol")) is int and result["live_readback_protocol"]==1
            direct_protocol=type(result.get("direct_input_protocol")) is int and result["direct_input_protocol"]==1
            route_protocol=type(result.get("route_evidence_protocol")) is int and result["route_evidence_protocol"]==1
            native_protocol=type(result.get("native_evidence_protocol")) is int and result["native_evidence_protocol"]==1
            if result.get("passive"):observation_error=observer_reason(ValueError(result.get("observer_reason") or "observer_not_loaded"))
        except (ValueError,OSError,asyncio.TimeoutError) as e:
            # Standalone performance remains available without the optional FSR observer.
            observation_error=observer_reason(e)
        # Always collect the read-only ABI evidence, even for an immediate stop.
        # Subsequent mapped-module probes can still improve it during gameplay.
        if self.report["stages"]["environment"].get("data") and self.report["stages"]["environment"]["data"]["requested_profile"]["scale"]=="stock":await self.native_route()
        root=self.checkpoint_path(run);root.mkdir(mode=0o700,exist_ok=False)
        self.store=Store(root)
        # Unique absent capture preference in the dedicated run directory.
        self.process=None
        worker=asyncio.create_task(self.collector())
        material_task=None
        first=time.monotonic() if self.live_start else None;deadline=time.monotonic()+(1800 if self.live_start else 900);ended=False
        native_attempts=0;native_next=0;idle_since=None;seen_samples=False
        try:
            # Run the low-priority index reader alongside, never before, frame collection.
            if self.report["stages"]["environment"].get("data",{}).get("requested_profile",{}).get("scale")=="stock":
                material_task=asyncio.create_task(self.material_inventory_receipt())
            while time.monotonic()<deadline and not self.stop_requested:
                if material_task is not None and material_task.done():
                    result=await material_task;material_task=None
                    row=self.report["stages"]["environment"];data={**row["data"],"material_inventory":result}
                    self.slot("environment",row["status"],row["reason"],data)
                if attached:
                    try:p=await self.bridge.request(run,"probe")
                    except (ValueError,OSError,asyncio.TimeoutError) as e:
                        observation_error=observer_reason(e);attached=False;p={}
                else:
                    active=self.store.active
                    running=bool(active and active.get("app_id")==292030)
                    p={"running":running,"seen_running":first is not None and not running and await self.idle()}
                # A launcher/process gap is not a completed game session. Independent
                # collector focus also keeps telemetry alive when the bridge misses it.
                active=self.store.active
                focused=bool(active and active.get("app_id")==292030)
                if focused and active.get("sample_count",0)>0:seen_samples=True
                if p.get("running") is True or focused:
                    idle_since=None
                    # A producer may be qualified only after the actual game launches.
                    if type(p.get("native_evidence_protocol")) is int and p["native_evidence_protocol"]==1:native_protocol=True
                    if first is None:first=time.monotonic();deadline=first+1800
                    self.elapsed=int(time.monotonic()-first)
                    self.phase="close_game" if self.elapsed>=120 else "gameplay"
                    if native_attempts<3 and self.report["stages"]["environment"].get("data",{}).get("requested_profile",{}).get("scale")=="stock" and time.monotonic()>=native_next and not self.stop_requested:
                        native_attempts+=1;native_next=time.monotonic()+30
                        await self.native_route()
                elif first is not None and p.get("seen_running") is True:
                    # Wait for explicit stop or a sustained, independently idle state
                    # AFTER a meaningful session. Short startup gaps remain armed.
                    if seen_samples and self.elapsed>=120 and await self.idle():
                        now=time.monotonic()
                        if idle_since is None:idle_since=now
                        elif now-idle_since>=20:ended=True;break
                    else:idle_since=None
                    self.phase="waiting_game" if self.elapsed<120 else "gameplay"
                await asyncio.sleep(2)
        except (ValueError,OSError,asyncio.TimeoutError) as e:observation_error=observer_reason(e)
        finally:
            if material_task is not None:
                from material_inventory import empty
                if material_task.done():result=await material_task
                else:
                    material_task.cancel()
                    try:await material_task
                    except asyncio.CancelledError:pass
                    result=empty("timeout")
                row=self.report["stages"]["environment"];data={**row["data"],"material_inventory":result}
                self.slot("environment",row["status"],row["reason"],data)
            if first is not None:self.elapsed=max(self.elapsed,min(3600,int(time.monotonic()-first)))
            await self.drain_collector(worker)
            if self.stop_requested and not ended and self.report["stages"]["environment"].get("data",{}).get("requested_profile",{}).get("scale")=="stock":
                await self.native_route()
            self.store.finish("stopped")
        raw=json.loads(self.store.export(limit=100))["reports"]
        segments=[]
        for item in reversed(raw):
            try:
                if item.get("app_id")==292030:segments.append(performance(item))
            except (ValueError,KeyError,TypeError):continue
        total=len(segments);retained=segments if total<=20 else segments[:10]+segments[-10:]
        obs=None;transport=None
        if attached and (ended or self.stop_requested):
            try:
                obs,transport=await self.final_observation(run,ended);observation_encode(obs)
            except (ValueError,OSError,asyncio.TimeoutError,KeyError,TypeError) as e:
                obs=None;observation_error=observer_reason(e)
        pstatus="missing" if not any(s["sample_count"] for s in retained) else "partial" if total>20 or self.store.error else "passed"
        ostatus="missing" if obs is None else "passed" if obs["full_sample_coverage"] else "partial"
        data={"duration_s":min(3600,self.elapsed),"segments":retained,"segments_total":total,"performance_status":pstatus,"observation_status":ostatus,"observation":obs}
        if live_protocol:
            from live_readback_client import receipt as live_receipt
            data.update(await live_receipt(self.bridge,run,attached and (ended or self.stop_requested)))
        if direct_protocol:
            from direct_input_client import receipt as direct_receipt
            data.update(await direct_receipt(self.bridge,run,attached and (ended or self.stop_requested)))
        if route_protocol:
            from observer_route_client import receipt
            data.update(await receipt(self.bridge,run,attached and (ended or self.stop_requested)))
        if transport is not None:
            data["observation_transport"]=transport
            if transport["source"]=="retained_checkpoint":data["observation_status"]=ostatus="partial"
        data["render_inputs"]=render_inputs(data)
        # Backwards compatible: old hosts do not advertise this protocol.
        # Neither the UI nor Lab installs a new adapter, creates a marker or
        # trusts an arbitrary game-folder file. The verified host owns collection.
        data["native_evidence_status"]="not_advertised" if attached else "host_unavailable"
        if attached and native_protocol and (ended or self.stop_requested):
            try:
                from native_render_evidence import canonical as canonical_native
                receipt=(await asyncio.wait_for(self.bridge.request(run,"native_snapshot"),8))["evidence"]
                data["native_render_evidence"]=canonical_native(receipt,run)
                data["native_evidence_status"]="reported" if any(receipt.get(k) for k in ("ffx","semantic","constants","histograms","intervals")) else "empty"
            except asyncio.TimeoutError:data["native_evidence_status"]="timeout"
            except OSError:data["native_evidence_status"]="host_unavailable"
            except (ValueError,KeyError,TypeError):data["native_evidence_status"]="invalid_receipt"
        elif attached and native_protocol:data["native_evidence_status"]="not_finalized"
        data["render_inputs"]=render_inputs(data)
        if live_protocol:
            # Snapshot before release. Missing or incompatible host identity
            # remains incomplete, but all independently valid data is retained.
            try:
                from runtime_identity_schema import canonical
                snap=await asyncio.wait_for(self.bridge.request(run,"runtime_identity_snapshot"),8)
                if snap.get("historical") is True and snap.get("evidence") is not None:
                    data["runtime_identity"]=canonical(snap["evidence"],run)
            except (ValueError,TypeError,KeyError,OSError,RuntimeError,asyncio.TimeoutError):
                pass
        finished=ended or self.stop_requested
        if live_protocol:
            from gameplay_acceptance import evaluate
            data["input_acceptance"]=evaluate(data,run)
            # New protocol success must prove actual GPU data, not the legacy backend.
            from runtime_identity_schema import qualified
            ok=finished and data["input_acceptance"]["complete"] and qualified(data.get("runtime_identity"),run)
        else:ok=finished and self.elapsed>=120 and pstatus==ostatus=="passed"
        reason=("ok" if ok else "game_timeout" if not finished else
                "performance_missing" if pstatus=="missing" and self.elapsed>=120 else
                observation_error if obs is None and observation_error and pstatus!="missing" else
                "short_session" if self.elapsed<120 else "gameplay_incomplete")
        if self.stop_requested and self.elapsed==0 and not retained:
            self.slot("gameplay","cancelled","cancelled",data)
        else:
            self.slot("gameplay","passed" if ok else "partial" if obs or retained else "failed",reason,data)
    async def measure_native_alpha(self):
        # One-button workflow. Separate durable receipt, unchanged fixed schema.
        alpha=getattr(self.plugin,"alpha_probe",None)
        if alpha is None or not alpha.ready() or not await self.idle():return
        if alpha.start(True,False)!="started":return
        self.benchmark=alpha
        try:
            while not alpha.task.done():
                done,_=await asyncio.wait((alpha.task,),timeout=2)
                if not done and not await self.idle():
                    await alpha.stop();return
            await alpha.task
        finally:
            await alpha.stop();self.benchmark=None
    async def run(self):
        reason="not_started"
        try:
            if self.live_start:
                # Explicit fixed-stage results, never run synthetic workloads over a game.
                self.slot("hardware","blocked","game_running")
                self.slot("fsr","blocked","game_running")
            else:
                await self.measure_native_alpha()
                await self.measure_benchmark("hardware",HardwareBenchmark,canonical_hardware)
                await self.measure_benchmark("fsr",FSRBenchmark,canonical_fsr)
            await self.measure_game()
        except asyncio.CancelledError:reason="cancelled"
        except Exception:reason="interrupted"
        finally:await self.finish(reason)
    async def finish(self,reason):
        if not self.report:return
        if self.report["stages"]["gameplay"]["status"] not in TERMINAL:
            data=self.recovered_gameplay()
            if data is not None:
                data["render_inputs"]=render_inputs(data)
                self.report["stages"]["gameplay"]={"status":"partial","reason":"interrupted","data":data}
        for row in self.report["stages"].values():
            if row["status"] not in TERMINAL:row.update(status="cancelled" if reason in ("cancelled","interrupted") else "blocked",reason=reason,data=None)
        if not self.report["finished_unix"]:
            self.report["finished_unix"]=max(self.report["started_unix"],int(time.time()))
        self.report["summary"]={s:r["status"] for s,r in self.report["stages"].items()}
        self.phase="save_failed"
        try:
            self.persist()
            self.receipt=self.box.enqueue(self.report)
            self.phase="finished";self.persist()
            if self.error=="save_failed":self.error=None
        except (OSError,ValueError,TypeError,KeyError):
            # Retain the report in memory and any existing on-disk recovery journal.
            self.phase="save_failed";self.error="save_failed"
            try:self.persist()
            except (OSError,ValueError,TypeError):pass
            return
        try:await self.release()
        except (OSError,ValueError,TypeError):
            self.cleanup_error="profile_recovery_required"
        self.options=None;self.store=None
    async def cancel(self):
        async with self.lock:
            if self.task and not self.task.done():
                if self.phase in ("waiting_game","gameplay","close_game"):
                    self.stop_requested=True
                else:self.task.cancel()
                try:await self.task
                except asyncio.CancelledError:pass
            if self.busy:await self.finish("cancelled")
            return self.state()
