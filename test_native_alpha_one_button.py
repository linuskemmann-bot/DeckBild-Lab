"""One-button and private Contents regressions: no actual game, GPU or network."""
import asyncio,base64,hashlib,io,json,tempfile,threading,unittest,urllib.error
from pathlib import Path
from unittest.mock import patch,Mock,AsyncMock
import native_alpha_contents_fetch as f
from fixed_measurement import FixedMeasurement
from native_alpha_probe import NativeAlphaProbe,canonical

class Transport(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.sync=Mock();self.sync.config.return_value={"repo":f.REPO,"token":"synthetic"}
        self.stop=threading.Event()
    def test_bad_repo_no_fallback(self):
        self.sync.verify_private.side_effect=ValueError("not private")
        with patch.object(f,"release_fetch") as fallback:
            with self.assertRaises(f.DownloadFailure) as ctx:f.fetch_any(self.sync,self.root,self.stop)
            fallback.assert_not_called()
        self.assertEqual(ctx.exception.diagnostic["stage"],"repository")
    def test_manifest_http_and_release_failure(self):
        self.sync.request.side_effect=urllib.error.HTTPError(f.API,403,"private",{},None)
        with patch.object(f,"release_fetch",side_effect=TimeoutError()):
            with self.assertRaises(f.DownloadFailure) as ctx:f.fetch_any(self.sync,self.root,self.stop)
        d=ctx.exception.diagnostic
        self.assertEqual((d["stage"],d["http_status"],d["release_reason"]),("manifest",403,"timeout"))
        r=NativeAlphaProbe(self.root,"test").failure("payload_download_failed")
        self.assertEqual(canonical(dict(r,download_diagnostic=d))["download_diagnostic"],d)
        with self.assertRaises(ValueError):canonical(dict(r,download_diagnostic=dict(d,token="forbidden")))
    def test_fallback_success(self):
        self.sync.request.side_effect=ValueError("bad manifest")
        with patch.object(f,"release_fetch",return_value=self.root/"verified") as fallback:
            self.assertEqual(f.fetch_any(self.sync,self.root,self.stop),self.root/"verified")
            fallback.assert_called_once()
    def test_cancel_no_fallback(self):
        self.stop.set()
        with patch.object(f,"release_fetch") as fallback:
            with self.assertRaises(f.DownloadFailure) as ctx:f.fetch_any(self.sync,self.root,self.stop)
            self.assertEqual(ctx.exception.diagnostic["reason"],"cancelled");fallback.assert_not_called()
    def test_exact_chunk_and_hash(self):
        data=b"abc";blob=hashlib.sha1(b"blob 3\0"+data).hexdigest();sha=hashlib.sha256(data).hexdigest()
        c=dict(name="part-00.bin",size=3,sha256=sha,blob=blob)
        self.sync.request.return_value={"type":"file","encoding":"base64","content":base64.b64encode(b"manifest").decode()}
        class R(io.BytesIO):
            status=200
        op=Mock();op.open.return_value=R(data)
        with patch.object(f,"manifest",return_value=[c]),patch.object(f,"opener",return_value=op),patch.object(f,"ARCHIVE_SHA",sha),patch.object(f,"ARCHIVE_SIZE",3):
            self.assertEqual(f.fetch_contents(self.sync,self.root,self.stop).read_bytes(),data)
        req=op.open.call_args.args[0]
        self.assertTrue(req.full_url.startswith(f.API+"/contents/"))
        self.assertEqual(req.get_header("Authorization"),"Bearer synthetic")
        self.assertFalse((self.root/"contents.part").exists())
    def test_wrong_chunk_never_promoted(self):
        data=b"abc";sha=hashlib.sha256(data).hexdigest()
        c=dict(name="part-00.bin",size=3,sha256=sha,blob=hashlib.sha1(b"blob 3\0"+data).hexdigest())
        self.sync.request.return_value={"type":"file","encoding":"base64","content":"eA=="}
        class R(io.BytesIO):status=200
        op=Mock();op.open.return_value=R(b"bad")
        with patch.object(f,"manifest",return_value=[c]),patch.object(f,"opener",return_value=op),patch.object(f,"ARCHIVE_SHA",sha),patch.object(f,"ARCHIVE_SIZE",3):
            with self.assertRaises(f.DownloadFailure) as ctx:f.fetch_contents(self.sync,self.root,self.stop)
        self.assertEqual(ctx.exception.diagnostic["chunk"],0)
        self.assertFalse((self.root/"contents.part").exists());self.assertFalse((self.root/"hardware-review.zip").exists())

class Flow(unittest.IsolatedAsyncioTestCase):
    def controller(self,idle=True):
        f=FixedMeasurement.__new__(FixedMeasurement);f.plugin=Mock();f.benchmark=None;f.idle=AsyncMock(return_value=idle)
        a=f.plugin.alpha_probe;a.ready.return_value=True;a.stop=AsyncMock()
        return f,a
    async def test_native_first_in_fixed_run(self):
        f,a=self.controller();f.live_start=False
        order=[]
        async def native():order.append("native")
        async def bench(name,*args):order.append(name)
        async def game():order.append("game")
        f.measure_native_alpha=native;f.measure_benchmark=bench;f.measure_game=game;f.finish=AsyncMock()
        await f.run()
        self.assertEqual(order,["native","hardware","fsr","game"])
        f.finish.assert_awaited_once()
    async def test_skip_when_game_running(self):
        f,a=self.controller(False)
        await f.measure_native_alpha()
        a.start.assert_not_called();a.stop.assert_not_awaited()
    async def test_start_then_stop_and_clear(self):
        f,a=self.controller()
        def start(*args):
            a.task=asyncio.create_task(asyncio.sleep(0));return "started"
        a.start.side_effect=start
        await f.measure_native_alpha()
        a.start.assert_called_once_with(True,False);a.stop.assert_awaited_once();self.assertIsNone(f.benchmark)
    async def test_failed_start_not_stopped(self):
        f,a=self.controller();a.start.return_value="save_failed"
        await f.measure_native_alpha()
        a.stop.assert_not_awaited();self.assertIsNone(f.benchmark)
    async def test_cancel_propagates_and_stops(self):
        f,a=self.controller()
        entered=asyncio.Event()
        async def worker():entered.set();await asyncio.Event().wait()
        def start(*args):a.task=asyncio.create_task(worker());return "started"
        async def stop():
            a.task.cancel()
            try:await a.task
            except asyncio.CancelledError:pass
        a.start.side_effect=start;a.stop.side_effect=stop
        t=asyncio.create_task(f.measure_native_alpha());await entered.wait();t.cancel()
        with self.assertRaises(asyncio.CancelledError):await t
        self.assertTrue(a.task.done());self.assertIsNone(f.benchmark)
if __name__=="__main__":unittest.main(verbosity=2)
