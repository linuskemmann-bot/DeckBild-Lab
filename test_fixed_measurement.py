"""Fixed protocol regression; real validators and disk queue, simulated hardware/game."""
import asyncio,base64,hashlib,json,tempfile,time,unittest,urllib.error
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import fixed_measurement as fm
from fixed_report import STAGES,encode,FixedOutbox
from game_observation import reduce
from hardware_benchmark_child import ARCH_MODELS,ARCH_ORDER,ARCH_HASHES,ARCH_STAGES,ARCH_COMMIT
from fsr_report import receipt,identity
from fsr_gpu_timing import TARGETS,MODES
from observation_sync import REPO,REPO_ID
A="DeckBild Realism backend: stage=actual_fsr_before_dispatch feature_frame=12 render=640x400 target=1280x800 color_fmt=10 depth_fmt=41 motion_fmt=34 output_fmt=10 color_size=640x400 depth_size=640x400 motion_size=640x400 output_size=1280x800 color_state=4 depth_state=4 motion_state=4 output_state=2 declared_read=1 direct_list=1 device_ok=1 fg_config_off=1 exposure_present=0 reactive_present=0 composition_present=0 reset=0 extension_chain=0 pre_exposure=1 motion_scale=-2,2 jitter=0.25,-0.5 native_id_verified=0 actual_states_verified=0 queue_verified=0 pre_ui_verified=0 execution=0"
B="DeckBild Realism bindings: stage=fsr_host_bindings feature_frame=12 binding_generation=5 reset_observed=1 bindings_known=1 owner_verified=0 lifetime_verified=0 restore_verified=0 execution=0"
L="DeckBild Realism lifecycle: stage=fsr_list_lifecycle event=first_submit generation=9 feature_frame=12 submissions=1 observed_only=1 future_queue_verified=0 fence_verified=0 native_id_verified=0 execution=0"
S="DeckBild Realism submission: stage=actual_fsr_submission feature_frame=12 batch_lists=2 list_matched=1 direct_queue=1 same_device=1 close_observed=1 future_queue_verified=0 generation_verified=0 fence_verified=0 native_id_verified=0 execution=0"
D="DeckBild Realism context: stage=fsr_context_details feature_frame=12 provider=3.1.6 context_flags=8 dispatch_flags=0 camera_finite=1 camera=100,0.1,1,1 color_shape=1,1,1,3 depth_shape=1,1,1,3 motion_shape=1,1,1,3 output_shape=1,1,1,3 output_scaling=0 custom_exposure=0 sharpening=0 overlay_possible=0 execution=0"
def hardware():
    runs=[]
    for n in ARCH_ORDER:
        w,d,f,p=ARCH_MODELS[n]
        v=dict(vendor_id=4098,device_type=1,device_id=123,hardware_mode=True,enabled=True,full=[1280,800],samples=20,width=w,depth=d,factor=f,parameters=p,owned_buffer_image_allocation_bytes=100000)
        for stage in ARCH_STAGES:v[stage]={"median_ms":1.0,"p95_ms":1.2}
        runs.append(dict(model=n,model_sha256=ARCH_HASHES[n],metrics=v))
    return dict(schema=2,commit=ARCH_COMMIT,started_utc="2026-12-02T18:00:00+00:00",kernel="6.12.0-valve",software_test=False,complete=True,runs=runs)
def fsr():
    cases=[]
    for w,h in TARGETS:
        modes={}
        for mode in MODES:
            m=1 if mode=="same-on" else 0
            modes[mode]=[dict(frame=i,frequency=1000000,model_ticks=m,fsr_ticks=10,readback_ticks=1,total_ticks=11+m) for i in range(6)]
        cases.append(dict(extent=[w,h],output_extent=[w*2,h*2],modes=modes,changed_pixels=[1]*6))
    return receipt(dict(status="passed",physical_device_reported=True,frames=24,adapter=[4098,123,1],parity=[dict(frame=i,off_vs_bypass_max=0,same_vs_two_list_max=0) for i in range(6)],changed_pixels=[1]*6,timing=dict(revision="gpu-timing-v1",status="passed",cases=cases)),identity())
class Plugin:
    def __init__(self):
        self.realism_benchmark=self.fsr_benchmark=SimpleNamespace(status=lambda:{"state":"idle"})
        self.bridge="unused"
    async def set_recording(self,*a,**k):return {}
    async def _helper(self,*a,**k):return "idle"
class Peer:
    def __init__(self):self.ops=[];self.probes=iter((False,True,True,False,False,False));self.seen=False
    async def request(self,run,op,**kw):
        self.ops.append(op)
        if op=="prepare":return {"phase":"prepared","launch":"DIAG %command%"}
        if op=="probe":
            v=next(self.probes);self.seen|=v
            return {"running":v,"seen_running":self.seen}
        if op=="collect":return {"report":reduce(("\n".join((A,B,L,S,D))+"\n").encode())}
        return {"phase":"released" if op=="release" else op}
class Test(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup)
        self.root=Path(d.name);self.settings=self.root/"DeckBild Lab";self.settings.mkdir()
        self.c=fm.FixedMeasurement(Plugin(),self.settings,self.root/"runtime","deck");self.peer=Peer();self.c.bridge=self.peer
    async def test_fixed_order_single_receipt(self):
        from fixed_provider_trial import result as provider_result
        fsr_data=fsr();fsr_data["provider_trial"]=provider_result("ok",1)
        events=[]
        def benchmark(name,report):
            class Fake:
                def __init__(self,*args):self.report=report;self.progress="";self.state="complete"
                def start(self,*args):
                    events.append(name);self.task=asyncio.create_task(asyncio.sleep(0));return "started"
                async def stop(self):pass
            return Fake
        async def collector():
            self.c.store.focus(292030)
            self.c.store.ingest({"kind":"sample","app":292030,"ms":[20,22,18]})
            self.c.store.ingest({"kind":"hardware","app":292030,"metrics":{"gpu_busy_pct":75}})
            self.c.store.checkpoint()
            await real_sleep(100)
        original=self.peer.request
        async def request(run,op,**kw):
            v=await original(run,op,**kw)
            if op=="probe" and v["seen_running"] and not v["running"]:self.c.store.focus(0)
            return v
        self.peer.request=request
        real_sleep=asyncio.sleep
        async def instant(_):await real_sleep(0)
        tick=iter(range(0,4000,70))
        fake_time=SimpleNamespace(time=time.time,monotonic=lambda:next(tick))
        with patch.object(fm,"HardwareBenchmark",benchmark("hardware",hardware())),patch.object(fm,"FSRBenchmark",benchmark("fsr",fsr_data)),patch.object(fm,"time",fake_time),patch.object(fm.asyncio,"sleep",instant),patch.object(self.c,"collector",collector),patch.object(fm.Hardware,"sample",return_value={"gpu_busy_pct":0.0}):
            p=await self.c.begin("%command%");self.assertEqual(p["phase"],"prepared")
            await self.c.confirm(p["launch"]);await self.c.task
        self.assertEqual(events,["hardware","fsr"])
        self.assertEqual(self.peer.ops,["prepare","confirm","arm"]+["probe"]*5+["collect","release"])
        self.assertEqual(set(self.c.report["stages"]),set(STAGES))
        self.assertTrue(all(v=="passed" for v in self.c.report["summary"].values()),self.c.report["summary"])
        self.assertEqual(len(self.c.box.pending()),1)
        raw=self.c.box.pending()[0].read_bytes();self.assertEqual(raw,encode(json.loads(raw)))
        self.assertNotIn(b"DIAG %command%",raw);self.assertFalse(json.loads(raw)["execution"])
        self.assertEqual(json.loads(raw)["stages"]["fsr"]["data"]["provider_trial"],fsr_data["provider_trial"])
        self.assertEqual(self.c.box.enqueue(self.c.report),self.c.receipt)
    async def test_startup_process_gap_keeps_session_until_real_frames(self):
        from unittest.mock import AsyncMock
        ready=asyncio.Event();probes=0
        async def collector():
            await ready.wait()
            self.c.store.focus(292030)
            self.c.store.ingest({"kind":"sample","app":292030,"ms":[20,22,18]})
            self.c.store.checkpoint()
            await real_sleep(100)
        async def peer(run,op,**kw):
            nonlocal probes
            if op=="prepare":return {"phase":"prepared","no_options":True,"selection":{"app_id":292030,"api":"unknown","scale":"stock","fg":"unknown"}}
            if op=="confirm":return {"phase":"confirmed"}
            if op=="arm":return {"phase":"armed","passive":True,"observer_reason":"observer_not_loaded"}
            if op=="probe":
                probes+=1
                if probes==5:
                    self.assertTrue(self.c.busy)
                    self.assertEqual(len(self.c.box.pending()),0)
                    ready.set()
                if probes==7:self.c.stop_requested=True
                return {"running":probes in (2,5,6,7),"seen_running":probes>=2}
            if op=="snapshot":raise ValueError("observer_not_loaded")
            if op=="release":return {"phase":"released"}
            raise AssertionError(op)
        self.c.bridge.request=peer
        async def benchmark(name,kind,validator):
            self.c.slot(name,"passed","ok",validator(hardware() if name=="hardware" else fsr()))
        real_sleep=asyncio.sleep
        async def instant(_):await real_sleep(0)
        from material_inventory import empty
        with patch.object(self.c,"measure_benchmark",benchmark),patch.object(self.c,"collector",collector),patch.object(self.c,"native_route",AsyncMock()),patch.object(self.c,"material_inventory_receipt",AsyncMock(return_value=empty())),patch.object(fm.asyncio,"sleep",instant):
            p=await self.c.begin(None);self.assertEqual(p["phase"],"hardware")
            await asyncio.wait_for(self.c.task,10)
        self.assertEqual(probes,7)
        row=self.c.report["stages"]["gameplay"]
        self.assertEqual(row["status"],"partial")
        self.assertEqual(row["reason"],"observer_not_loaded")
        self.assertEqual(sum(v["sample_count"] for v in row["data"]["segments"]),3)
        self.assertEqual(len(self.c.box.pending()),1)
        self.assertEqual(self.c.report["summary"]["hardware"],"passed")
        self.assertEqual(self.c.report["summary"]["fsr"],"passed")
    async def test_immediate_cancel_and_restart(self):
        p=await self.c.begin("%command%");await self.c.confirm(p["launch"]);await self.c.cancel()
        self.assertEqual(self.c.phase,"finished")
        self.assertEqual(self.c.report["summary"]["hardware"],"cancelled")
        self.assertEqual(set(self.c.report["summary"]),set(STAGES))
        key=self.c.receipt
        other=fm.FixedMeasurement(Plugin(),self.settings,self.root/"runtime","deck");other.bridge=Peer();await other.recover()
        self.assertEqual(other.receipt,key);self.assertEqual(len(other.box.pending()),1)
    async def test_profile_failure_has_all_slots(self):
        async def broken(*a,**kw):raise OSError()
        self.c.bridge.request=broken
        r=await self.c.begin("%command%")
        self.assertEqual(r["error"],"bridge_unavailable");self.assertEqual(self.c.phase,"finished")
        self.assertEqual(self.c.report["summary"]["gameplay"],"blocked")
        self.assertEqual(len(self.c.box.pending()),1)
    async def test_live_start_stop_retains_sample_and_marks_benchmarks_blocked(self):
        async def busy():return False
        self.c.idle=busy
        ready=asyncio.Event()
        async def collector():
            self.c.store.focus(292030)
            self.c.store.ingest({"kind":"sample","app":292030,"ms":[20,22,18]})
            self.c.store.checkpoint()
            ready.set()
            await asyncio.sleep(100)
        async def bridge(run,op,**kw):
            self.peer.ops.append(op)
            if op=="probe":return {"running":True,"seen_running":True}
            if op=="snapshot":return {"report":reduce(("\n".join((A,B,L,S,D))+"\n").encode())}
            return {"phase":op}
        self.c.bridge.request=bridge
        with patch.object(self.c,"collector",collector):
            r=await self.c.begin("%command%")
            self.assertTrue(r["live"])
            await asyncio.wait_for(ready.wait(),5)
            await asyncio.wait_for(self.c.cancel(),10)
        self.assertEqual(self.c.phase,"finished")
        self.assertEqual(self.c.report["summary"]["hardware"],"blocked")
        self.assertEqual(self.c.report["summary"]["fsr"],"blocked")
        data=self.c.report["stages"]["gameplay"]["data"]
        self.assertGreater(sum(x["sample_count"] for x in data["segments"]),0)
        self.assertIsNotNone(data["observation"])
        self.assertIn("snapshot",self.peer.ops)
        self.assertNotIn("prepare",self.peer.ops)
        self.assertEqual(len(self.c.box.pending()),1)
    async def test_missing_observer_preserves_live_performance(self):
        async def busy():return False
        self.c.idle=busy
        ready=asyncio.Event()
        async def collector():
            self.c.store.focus(292030)
            self.c.store.ingest({"kind":"sample","app":292030,"ms":[20,22,18]})
            self.c.store.checkpoint()
            ready.set()
            await asyncio.sleep(100)
        async def bridge(run,op,**kw):
            if op=="attach":raise ValueError("profile_not_confirmed")
            if op=="release":raise ValueError("session_missing")
            raise AssertionError("Unexpected bridge call")
        self.c.bridge.request=bridge
        with patch.object(self.c,"collector",collector):
            result=await self.c.begin("%command%")
            self.assertTrue(result["live"])
            await asyncio.wait_for(ready.wait(),5)
            await asyncio.wait_for(self.c.cancel(),10)
        row=self.c.report["stages"]["gameplay"]
        self.assertEqual(row["reason"],"observer_not_loaded")
        self.assertEqual(row["status"],"partial")
        self.assertGreater(sum(x["sample_count"] for x in row["data"]["segments"]),0)
        self.assertEqual(len(self.c.box.pending()),1)
    async def test_stock_live_measurement_records_selection(self):
        async def busy():return False
        self.c.idle=busy
        ready=asyncio.Event()
        async def collector():
            self.c.store.focus(292030)
            self.c.store.ingest({"kind":"sample","app":292030,"ms":[20,22,18]})
            ready.set()
            await asyncio.sleep(100)
        async def bridge(run,op,**kw):
            if op=="attach":return {"phase":"armed","passive":True,"selection":{"app_id":292030,"api":"unknown","scale":"stock","fg":"unknown"}}
            if op=="probe":return {"running":True,"seen_running":True}
            if op=="snapshot":raise ValueError("observer_not_loaded")
            if op=="release":return {"phase":"released"}
            raise AssertionError(op)
        self.c.bridge.request=bridge
        with patch.object(self.c,"collector",collector):
            result=await self.c.begin("%command%")
            self.assertTrue(result["live"])
            await asyncio.wait_for(ready.wait(),5)
            await asyncio.wait_for(self.c.cancel(),10)
        self.assertEqual(self.c.report["stages"]["environment"]["data"]["requested_profile"]["scale"],"stock")
        self.assertEqual(self.c.report["stages"]["gameplay"]["reason"],"observer_not_loaded")
        self.assertGreater(sum(x["sample_count"] for x in self.c.report["stages"]["gameplay"]["data"]["segments"]),0)
        self.assertFalse(self.c.state()["cleanup_pending"])
        self.assertEqual(len(self.c.box.pending()),1)
    async def test_deferred_cleanup_survives_reload_and_upload(self):
        calls=[]
        async def bridge(run,op,**kw):
            calls.append(op)
            if op=="prepare":return {"phase":"prepared","launch":"DIAG %command%"}
            if op=="release":return {"phase":"restore_pending"}
            if op=="restore_plan":
                if kw["options"]=="DIAG %command%":return {"phase":"restore_prepared","launch":"%command%"}
                raise ValueError("profile_changed")
            if op=="restore_confirm":return {"phase":"released"}
            return {"phase":op}
        self.c.bridge.request=bridge
        await self.c.begin("%command%")
        await self.c.cancel()
        self.assertTrue(self.c.state()["cleanup_pending"])
        self.assertEqual(len(self.c.box.pending()),1)
        other=fm.FixedMeasurement(Plugin(),self.settings,self.root/"runtime","deck")
        other.bridge.request=bridge
        await other.recover()
        self.assertTrue(other.state()["cleanup_pending"])
        self.assertEqual((await other.begin("%command%"))["error"],"cleanup_pending")
        self.assertEqual((await other.restore("foreign"))["error"],"profile_changed")
        self.assertTrue(other.state()["cleanup_pending"])
        self.assertEqual((await other.restore("DIAG %command%"))["launch"],"%command%")
        await other.restore("%command%",True)
        self.assertFalse(other.state()["cleanup_pending"])
        self.assertEqual(len(other.box.pending()),1)
    async def test_restart_recovers_checkpoint_without_native_observer(self):
        p=await self.c.begin("%command%")
        run=self.c.report["run_id"]
        root=self.c.checkpoint_path(run)
        root.mkdir(mode=0o700)
        store=fm.Store(root)
        store.focus(292030)
        store.ingest({"kind":"sample","app":292030,"ms":[20,22,18]})
        store.checkpoint()
        self.c.phase="gameplay"
        self.c.slot("gameplay","running","not_started")
        other=fm.FixedMeasurement(Plugin(),self.settings,self.root/"new-runtime","deck")
        other.bridge=Peer()
        await other.recover()
        row=other.report["stages"]["gameplay"]
        self.assertEqual(row["reason"],"interrupted")
        self.assertEqual(row["status"],"partial")
        self.assertEqual(sum(x["sample_count"] for x in row["data"]["segments"]),3)
        self.assertIsNone(row["data"]["observation"])
        self.assertEqual(len(other.box.pending()),1)
    async def test_graceful_stop_retains_last_worker_batch(self):
        import sys
        root=self.c.checkpoint_path("a"*32);root.mkdir(mode=0o700)
        self.c.store=fm.Store(root)
        # A real owned child emits the final sample only on SIGTERM.
        script=("import signal,time,json\n"
                "def end(*args):\n"
                " print(json.dumps({'kind':'sample','app':292030,'ms':[19,20,21]}),flush=True)\n"
                " raise SystemExit(0)\n"
                "signal.signal(signal.SIGTERM,end)\n"
                "print(json.dumps({'kind':'focus','app':292030}),flush=True)\n"
                "while True: time.sleep(.1)\n")
        real_start=fm.start_worker
        async def spawn(*args,**kw):
            return await real_start(sys.executable,"-u","-c",script,**kw)
        with patch.object(fm,"start_worker",spawn):
            task=asyncio.create_task(self.c.collector())
            try:
                for _ in range(100):
                    if self.c.store.active:break
                    await asyncio.sleep(.02)
                self.assertIsNotNone(self.c.store.active)
                await self.c.drain_collector(task)
            finally:
                if not task.done():
                    task.cancel()
                    await asyncio.gather(task,return_exceptions=True)
        data=json.loads(self.c.store.export())["reports"]
        self.assertEqual(sum(r["sample_count"] for r in data),3)
        self.assertIsNone(self.c.process)
    async def test_stock_start_without_steam_options(self):
        calls=[]
        async def bridge(run,op,**kw):
            calls.append((op,kw))
            if op=="prepare":
                self.assertIsNone(kw["before"])
                return {"phase":"prepared","no_options":True,"selection":{"app_id":292030,"api":"unknown","scale":"stock","fg":"unknown"}}
            if op=="confirm":
                self.assertIsNone(kw["options"]);return {"phase":"confirmed"}
            if op=="release":return {"phase":"released"}
            raise AssertionError(op)
        self.c.bridge.request=bridge
        ready=asyncio.Event()
        async def run():
            ready.set()
            try:await asyncio.sleep(100)
            except asyncio.CancelledError:await self.c.finish("cancelled")
        with patch.object(self.c,"run",run):
            p=await self.c.begin(None)
            self.assertTrue(p["no_options"])
            await asyncio.wait_for(ready.wait(),5)
            await self.c.cancel()
        self.assertEqual(self.c.report["stages"]["environment"]["data"]["requested_profile"]["scale"],"stock")
        self.assertEqual([x[0] for x in calls],["prepare","confirm","release"])
        self.assertFalse(self.c.state()["cleanup_pending"])
        self.assertEqual(len(self.c.box.pending()),1)
    async def test_managed_preflight_reuses_run(self):
        calls=[]
        async def bridge(run,op,**kw):
            calls.append((run,op))
            if op=="prepare":
                if kw["before"] is None:return {"phase":"needs_options"}
                return {"phase":"prepared","launch":"DIAG %command%"}
            if op=="release":return {"phase":"released"}
            raise AssertionError(op)
        self.c.bridge.request=bridge
        self.assertEqual((await self.c.begin(None))["phase"],"needs_options")
        self.assertEqual((await self.c.begin("%command%"))["launch"],"DIAG %command%")
        await self.c.cancel()
        self.assertEqual(len(set(x[0] for x in calls)),1)
        self.assertEqual(len(self.c.box.pending()),1)
    async def test_private_upload_retry(self):
        p=await self.c.begin("%command%");await self.c.cancel()
        box=self.c.box;key=self.c.receipt
        class Sync:
            def __init__(self):self.files={};self.fail=True
            def config(self):return {"repo":REPO,"token":"fake_test_only"}
            def verify_private(self,cfg):return "main"
            def request(self,cfg,method,suffix,data=None):
                path=suffix.split("?")[0]
                if method=="GET":
                    if path not in self.files:raise urllib.error.HTTPError("",404,"",None,None)
                    return {"type":"file","content":base64.b64encode(self.files[path]).decode()}
                if self.fail:raise TimeoutError()
                raw=base64.b64decode(data["content"]);self.files[path]=raw
                return {"content":{"path":path.removeprefix("/contents/"),"sha":hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()}}
        sync=Sync();box.sync=sync
        with self.assertRaises(TimeoutError):box.send_one()
        self.assertEqual(len(box.pending()),1);sync.fail=False
        self.assertEqual(box.send_one(),"uploaded");self.assertEqual(box.send_one(key),"uploaded")
        self.assertEqual(list(sync.files),[box.folder+key+".json"])
        self.assertNotIn(b"fake_test_only",next(iter(sync.files.values())))
if __name__=="__main__":unittest.main(verbosity=2)
