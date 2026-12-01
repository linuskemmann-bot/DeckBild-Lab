import asyncio,hashlib,os,sys,tempfile,unittest
from hardware_benchmark_child import stage_bundle,FILES,EXPECTED_COMMIT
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

    async def test_real_group_cleanup(self):
        # Actual leader and descendant, not merely a simulated asyncio task.
        if os.name!="posix":self.skipTest("POSIX only")
        with tempfile.TemporaryDirectory() as d:
            h=HardwareBenchmark(d,"deck")
            h.process=await asyncio.create_subprocess_exec(sys.executable,"-u","-c",
                "import subprocess,sys,time; p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(120)']); print(p.pid,flush=True); time.sleep(120)",
                stdout=asyncio.subprocess.PIPE,start_new_session=True)
            leader=h.process
            pid=int(await asyncio.wait_for(leader.stdout.readline(),5))
            await h.terminate()
            self.assertIsNotNone(leader.returncode)
            for _ in range(50):
                try:
                    state=Path(f"/proc/{pid}/stat").read_text().rsplit(")",1)[1].split()[0]
                    if state=="Z":break
                except FileNotFoundError:break
                await asyncio.sleep(.02)
            else:self.fail("benchmark descendant remained alive")
    async def test_stage_bundle(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/"src";source.mkdir()
            rows=[]
            for name in sorted(FILES):
                data=(EXPECTED_COMMIT+"\n").encode() if name=="COMMIT.txt" else name.encode()
                (source/name).write_bytes(data);rows.append(hashlib.sha256(data).hexdigest()+"  "+name)
            (source/"SHA256SUMS").write_text("\n".join(rows)+"\n")
            stage_bundle(source,root/"out")
            self.assertEqual((root/"out"/"chain-bench").stat().st_mode&0o777,0o700)
            (source/"chain-bench").write_bytes(b"corrupt")
            with self.assertRaises(ValueError):stage_bundle(source,root/"bad")
