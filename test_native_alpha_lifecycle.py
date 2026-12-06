"""Lifecycle and transport regressions. All worker and network actions mocked."""
import asyncio,base64,hashlib,json,sys,tempfile,types,unittest,urllib.error
from pathlib import Path
from unittest.mock import patch,AsyncMock
from native_alpha_probe import NativeAlphaProbe,canonical
from native_alpha_outbox import NativeAlphaOutbox,encode
from hardware_benchmark import HardwareBenchmark
from native_alpha_probe_package import ARCHIVE_SHA
from observation_sync import REPO,REPO_ID

def result():
    return dict(schema="lab-native-alpha-probe-v1",status="passed",runtime_approved=False,physical_game_approved=False,
                physical_hardware_attested=False,archive_sha256=ARCHIVE_SHA,adapter=dict(vendor=4098,device=1234,software_flag=0),
                pci_id_corroborated=True,proton="experimental",strategy="runtime",model_ms=1.5,within_2ms=True,
                changed_pixels=100,mean_rgb_delta=.001,max_rgb_delta=.01,last_reset_bit_exact=True)
def receipt(rid="a"*32):
    return dict(schema="lab-native-alpha-receipt-v1",run_id=rid,started_unix=100,finished_unix=101,result=result())

class Outbox(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.box=NativeAlphaOutbox(Path(self.temp.name)/"DeckBild Lab")
    def test_journal_recovery(self):
        self.box.begin("a"*32,100)
        self.box.recover_active(101)
        r,_=self.box.latest()
        self.assertEqual(r["result"]["failure_code"],"interrupted")
        self.assertIsNone(self.box.active())
        self.box.recover_active(102)
        self.assertEqual(len(self.box.pending()),1)
    def test_recover_after_enqueued(self):
        self.box.begin("a"*32,100)
        key=self.box.enqueue(receipt())
        self.box.recover_active(102)
        self.assertEqual(len(self.box.pending()),1)
        self.assertEqual(self.box.latest()[0],receipt())
        self.assertEqual(self.box.delivery(key),"pending")
    def test_identical_measurements_distinct(self):
        self.assertNotEqual(self.box.enqueue(receipt()),self.box.enqueue(receipt("b"*32)))
    def test_nonprivate_denied(self):
        self.box.enqueue(receipt())
        cfg=dict(repo=REPO,token="x"*32)
        with patch.object(self.box.sync,"config",return_value=cfg),patch.object(self.box.sync,"request",return_value=dict(id=REPO_ID,private=False,visibility="public",full_name=REPO)) as req:
            with self.assertRaises(ValueError):self.box.send_one()
            self.assertEqual(req.call_count,1)
        self.assertEqual(len(self.box.pending()),1)
    def test_verified_send(self):
        key=self.box.enqueue(receipt());raw=encode(receipt())
        cfg=dict(repo=REPO,token="x"*32)
        path="deckbild-lab/native-alpha-hardware/"+key+".json"
        def request(c,method,suffix="",data=None):
            self.assertEqual(c,cfg)
            if suffix=="":return dict(id=REPO_ID,private=True,visibility="private",full_name=REPO,default_branch="main")
            if method=="GET":raise urllib.error.HTTPError("https://example.invalid",404,"not found",{},None)
            self.assertEqual(method,"PUT");self.assertEqual(suffix,"/contents/"+path)
            self.assertEqual(base64.b64decode(data["content"]),raw)
            return dict(content=dict(path=path,sha=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()))
        with patch.object(self.box.sync,"config",return_value=cfg),patch.object(self.box.sync,"request",side_effect=request):
            self.assertEqual(self.box.send_one(),"uploaded")
        self.assertEqual(self.box.delivery(key),"uploaded");self.assertEqual(self.box.pending(),[])
    def test_bad_remote_receipt_retained(self):
        self.box.enqueue(receipt());cfg=dict(repo=REPO,token="x"*32)
        with patch.object(self.box.sync,"config",return_value=cfg),patch.object(self.box.sync,"verify_private",return_value="main"),patch.object(self.box.sync,"request",return_value={"type":"file","content":base64.b64encode(b"wrong").decode()}):
            with self.assertRaises(ValueError):self.box.send_one()
        self.assertEqual(len(self.box.pending()),1)
    def test_no_connection_no_request(self):
        self.box.enqueue(receipt())
        with patch.object(self.box.sync,"config",return_value=None),patch.object(self.box.sync,"request") as req:
            self.assertEqual(self.box.send_one(),"waiting_connection");req.assert_not_called()

class Lifecycle(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.box=NativeAlphaOutbox(self.root/"DeckBild Lab")
        self.probe=NativeAlphaProbe(self.root,"test",self.box)
        self.probe.ready=lambda:True
    async def test_cancel_before_worker_starts(self):
        self.assertEqual(self.probe.start(True,False),"started")
        self.assertIsNotNone(self.box.active())
        await self.probe.stop()
        self.assertEqual(self.probe.report["failure_code"],"cancelled")
        self.assertEqual(self.probe.delivery(),"pending")
        self.assertIsNone(self.box.active())
        self.assertEqual(len(self.box.pending()),1)
        await self.probe.stop()
        self.assertEqual(len(self.box.pending()),1)
    async def test_cancel_running(self):
        started=asyncio.Event()
        async def run(p):
            started.set();await asyncio.Event().wait()
        with patch.object(HardwareBenchmark,"run",run):
            self.assertEqual(self.probe.start(True,False),"started");await started.wait()
            self.assertEqual(self.probe.start(True,False),"already_running")
            await self.probe.stop()
        self.assertEqual(self.probe.report["failure_code"],"cancelled")
        self.assertIsNone(self.box.active())
    async def test_success_and_reload(self):
        async def run(p):p.report=result();p.state="complete"
        with patch.object(HardwareBenchmark,"run",run):
            self.assertEqual(self.probe.start(True,False),"started");await self.probe.task
        other=NativeAlphaProbe(self.root,"test",self.box);other.recover()
        self.assertEqual(other.report,result());self.assertEqual(other.delivery(),"pending")
    async def test_save_failed_retry(self):
        async def run(p):p.report=result();p.state="complete"
        with patch.object(HardwareBenchmark,"run",run),patch.object(self.box,"enqueue",side_effect=OSError("disk")):
            self.assertEqual(self.probe.start(True,False),"started");await self.probe.task
        self.assertEqual(self.probe.delivery(),"save_failed")
        self.assertEqual(self.probe.start(True,False),"save_failed")
        self.probe.persist();self.assertEqual(self.probe.delivery(),"pending")
        self.assertIsNone(self.box.active())
    async def test_supervisor_failure(self):
        async def run(p):p.state="failed"
        with patch.object(HardwareBenchmark,"run",run):
            self.probe.start(True,False);await self.probe.task
        self.assertEqual(self.probe.report["failure_code"],"supervisor_failed")
    async def test_no_consent_no_journal(self):
        self.assertEqual(self.probe.start(False,False),"close_games")
        self.assertIsNone(self.box.active())

class Controller(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # Load the actual RPC implementation from whichever package/source
        # directory the qualification runner selected. Only Decky is stubbed.
        import importlib.util
        from native_alpha_probe import __file__ as source
        self.decky=types.ModuleType("decky")
        self.decky.logger=types.SimpleNamespace(warning=lambda *a,**k:None,info=lambda *a,**k:None,error=lambda *a,**k:None)
        self.modpatch=patch.dict(sys.modules,{"decky":self.decky});self.modpatch.start();self.addCleanup(self.modpatch.stop)
        spec=importlib.util.spec_from_file_location("probe_controller_review",Path(source).with_name("main.py"))
        mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
        self.plugin=mod.Plugin()
        p=self.plugin
        p.lock=asyncio.Lock();p.fixed=types.SimpleNamespace(lock=asyncio.Lock(),busy=False,phase="idle",release_pending=None,idle=AsyncMock(return_value=True))
        p.enabled=False;p.store=types.SimpleNamespace(active=None)
        p.realism_benchmark=types.SimpleNamespace(status=lambda:{"state":"idle"})
        p.fsr_benchmark=types.SimpleNamespace(status=lambda:{"state":"idle"})
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        p.alpha_probe=NativeAlphaProbe(Path(self.temp.name),"test",None);p.alpha_probe.ready=lambda:True
        p.alpha_watch=None;p.alpha_sync_error=None
        self.addAsyncCleanup(p.stop_native_alpha_probe)
    async def test_confirmation_and_fixed_cleanup_gate(self):
        p=self.plugin
        self.assertEqual(await p.start_native_alpha_probe(False),"confirmation_required")
        p.fixed.release_pending="pending"
        self.assertEqual(await p.start_native_alpha_probe(True),"measurement_running")
        p.fixed.release_pending=None;p.fixed.busy=True
        self.assertEqual(await p.start_native_alpha_probe(True),"measurement_running")
        p.fixed.busy=False;p.fixed.idle.return_value=False
        self.assertEqual(await p.start_native_alpha_probe(True),"close_games")
    async def test_parallel_start_and_conflicting_benchmarks(self):
        p=self.plugin
        async def hold(probe):await asyncio.Event().wait()
        with patch.object(HardwareBenchmark,"run",hold):
            replies=await asyncio.gather(p.start_native_alpha_probe(True),p.start_native_alpha_probe(True))
            self.assertCountEqual(replies,["started","already_running"])
            self.assertEqual(await p.start_realism_benchmark(True),"already_running")
            self.assertEqual(await p.start_fsr_benchmark(True),"already_running")
            await p.stop_native_alpha_probe()
    async def test_old_watch_cannot_cancel_new_task(self):
        p=self.plugin
        old=asyncio.create_task(asyncio.sleep(0));await old
        new=asyncio.create_task(asyncio.Event().wait())
        p.alpha_probe.task=new
        try:
            p.fixed.idle.return_value=False
            await p._watch_alpha_probe(old)
            self.assertFalse(new.done())
        finally:
            new.cancel()
            try:await new
            except asyncio.CancelledError:pass
    async def test_status_stays_running_during_cleanup(self):
        p=self.plugin.alpha_probe
        task=asyncio.create_task(asyncio.Event().wait())
        p.task=task;p.state="complete"
        try:self.assertEqual(p.status()["state"],"running")
        finally:
            task.cancel()
            try:await task
            except asyncio.CancelledError:pass

if __name__=="__main__":unittest.main(verbosity=2)
