import asyncio,tempfile,unittest
from pathlib import Path
from hardware_benchmark import HardwareBenchmark

class Tests(unittest.IsolatedAsyncioTestCase):
    async def test_guards(self):
        with tempfile.TemporaryDirectory() as d:
            h=HardwareBenchmark(d,"deck")
            self.assertEqual(h.start(False,False),"close_games")
            self.assertEqual(h.start(True,True),"close_games")
            self.assertEqual(h.start(True,False),"package_missing")
            self.assertFalse(h.status()["ready"])
            for n in ("hardware-compare.py","chain-bench","SHA256SUMS","COMMIT.txt"):(Path(d)/n).touch()
            self.assertTrue(h.ready())
            (Path(d)/"chain-bench").unlink()
            (Path(d)/"chain-bench").symlink_to("/bin/true")
            self.assertFalse(h.ready())
            self.assertEqual(h.export(),"")
    async def test_lifecycle(self):
        with tempfile.TemporaryDirectory() as d:
            h=HardwareBenchmark(d,"deck")
            for n in ("hardware-compare.py","chain-bench","SHA256SUMS","COMMIT.txt"):(Path(d)/n).touch()
            async def simulated():
                try:await asyncio.sleep(60)
                except asyncio.CancelledError:h.state="cancelled";raise
            h.run=simulated
            self.assertEqual(h.start(True,False),"started")
            self.assertEqual(h.start(True,False),"already_running")
            await asyncio.sleep(0)
            self.assertEqual((await h.stop())["state"],"cancelled")
            self.assertFalse(h.status()["report_available"])
