"""Fault injection and repeated-run qualification for Lab. No real GPU or network."""
import asyncio,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import fixed_measurement as fm
from fixed_report import encode,performance,check_performance
from test_fixed_measurement import Plugin,Peer

class Stability(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup)
        self.root=Path(d.name);self.settings=self.root/"DeckBild Lab";self.settings.mkdir()
        self.c=fm.FixedMeasurement(Plugin(),self.settings,self.root/"runtime","deck");self.c.bridge=Peer()
    async def test_64_consecutive_runs_no_overwrite(self):
        ids=set()
        for i in range(64):
            p=await self.c.begin("%command%")
            self.assertEqual(p["phase"],"prepared")
            await self.c.cancel()
            self.assertEqual(self.c.phase,"finished")
            self.assertNotIn(self.c.receipt,ids);ids.add(self.c.receipt)
            self.assertEqual(len(self.c.box.pending()),i+1)
        self.assertEqual({p.stem for p in self.c.box.pending()},ids)
        for p in self.c.box.pending():
            self.assertEqual(encode(json.loads(p.read_bytes())),p.read_bytes())
    async def test_disk_failure_retry_preserves_report_identity(self):
        await self.c.begin("%command%")
        run=self.c.report["run_id"]
        with patch.object(fm,"atomic",side_effect=OSError("disk full")):
            await self.c.cancel()
        self.assertEqual(self.c.phase,"save_failed")
        self.assertEqual(self.c.report["run_id"],run)
        await self.c.finish("interrupted")
        self.assertEqual(self.c.phase,"finished")
        self.assertEqual(len(self.c.box.pending()),1)
        self.assertEqual(json.loads(self.c.box.pending()[0].read_bytes())["run_id"],run)
    async def test_queue_full_preserves_prior_receipt(self):
        await self.c.begin("%command%");await self.c.cancel()
        old=self.c.receipt
        with patch.object(self.c.box,"pending",return_value=[None]*128):
            self.assertEqual((await self.c.begin("%command%"))["error"],"outbox_full")
        self.assertEqual(self.c.receipt,old)
    async def test_corrupt_state_kept_for_diagnosis(self):
        self.c.state_path.write_text('[]');self.c.state_path.chmod(0o600)
        await self.c.recover()
        self.assertEqual(self.c.phase,"save_failed")
        self.assertEqual(self.c.error,"invalid_saved_run")
        self.assertEqual(self.c.state_path.read_text(),'[]')
    async def test_missing_bridge_can_start_without_game_change(self):
        self.c.bridge=fm.Bridge(self.settings)
        ready=asyncio.Event()
        async def run():
            ready.set()
            await asyncio.sleep(100)
        with patch.object(self.c,"run",run):
            p=await self.c.begin(None)
            self.assertTrue(p["standalone"])
            await asyncio.wait_for(ready.wait(),5)
            await self.c.cancel()
        self.assertEqual(self.c.phase,"finished")
        self.assertFalse(self.c.release_pending)
    async def test_finalizing_rejects_duplicate_start(self):
        await self.c.begin("%command%")
        await self.c.cancel()
        self.c.task=asyncio.create_task(asyncio.sleep(100))
        try:
            self.assertEqual((await self.c.begin("%command%"))["error"],"measurement_busy")
        finally:
            self.c.task.cancel();await asyncio.gather(self.c.task,return_exceptions=True)
    async def test_window_data_canonical_and_privacy(self):
        store=fm.Store(self.root/"test");store.focus(292030)
        store.ingest({"kind":"sample","app":292030,"ms":[20,25,60]})
        store.ingest({"kind":"hardware","app":292030,"metrics":{"gpu_busy_pct":75}})
        raw=store.report();p=performance(raw)
        self.assertEqual(p["windows"][0]["n"],3)
        self.assertEqual(p["windows"][0]["over50"],1)
        self.assertEqual(check_performance(p),p)
        old={k:v for k,v in p.items() if k!="windows"}
        self.assertEqual(check_performance(old),old)
        p["windows"][0]["hardware"]["path"]="/private"
        with self.assertRaises(ValueError):check_performance(p)
