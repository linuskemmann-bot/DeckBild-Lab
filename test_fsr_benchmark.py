import asyncio,json,unittest,tempfile,hashlib
from pathlib import Path
from hardware_benchmark import FSRBenchmark
from fsr_benchmark_child import stage,clean_report,COMMIT,MODEL,FILES,proton

class Tests(unittest.IsolatedAsyncioTestCase):
    async def test_guards(self):
        with tempfile.TemporaryDirectory() as d:
            h=FSRBenchmark(d,'deck')
            self.assertEqual(h.start(True,False),'package_missing')
            for n in ('manifest.json','direct-fsr.exe','standalone-fsr-test.py'):(Path(d)/n).touch()
            self.assertEqual(h.start(False,False),'close_games')
            self.assertEqual(h.start(True,True),'close_games')
            async def simulated():
                await asyncio.sleep(60)
            h.run=simulated
            self.assertEqual(h.start(True,False),'started')
            self.assertEqual(h.start(True,False),'already_running')
            await h.stop()
            self.assertEqual(h.status()['state'],'cancelled')
    def test_stage(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'source';root.mkdir();files={}
            for n in FILES:
                p=root/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(n)
                files[n]=hashlib.sha256(n.encode()).hexdigest()
            (root/'manifest.json').write_text(json.dumps(dict(source_commit=COMMIT,model_sha256=MODEL,runtime_approved=False,files=files)))
            stage(root,Path(d)/'ok')
            (root/'direct-fsr.exe').write_text('tamper')
            with self.assertRaises(ValueError):stage(root,Path(d)/'bad')
    def test_proton(self):
        with tempfile.TemporaryDirectory() as d:
            home=Path(d)
            with self.assertRaises(ValueError):proton(home)
            p=home/'.local/share/Steam/compatibilitytools.d/GE-Proton10-32/proton';p.parent.mkdir(parents=True);p.touch()
            self.assertEqual(proton(home)[1],p)
    def test_report(self):
        a=[4098,123,1]
        r=dict(source_commit=COMMIT,model_sha256=MODEL,runtime_approved=False,actual_game_route=False,physical_amd_requested=True,physical_device_reported=True,status='passed',adapter=a,modes={m:dict(frames=6,adapter=a) for m in ('same-off','same-on','on','bypass')},parity=[dict(frame=i,off_vs_bypass_max=0,same_vs_two_list_max=0) for i in range(6)],changed_pixels=[1]*6)
        self.assertEqual(clean_report(r)['frames'],24)
        r['physical_device_reported']=False
        with self.assertRaises(ValueError):clean_report(r)
        r['status']='failed'
        self.assertEqual(clean_report(r)['status'],'failed')
