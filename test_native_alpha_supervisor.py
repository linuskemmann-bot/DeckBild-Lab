"""Native supervisor regression including real isolated non-root Python processes."""
import asyncio,json,os,pwd,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch,AsyncMock,Mock
from native_alpha_probe import NativeAlphaProbe,canonical,ARCHIVE_SHA
from native_alpha_supervisor_diagnostic import StderrSignals,summarize
class Signals(unittest.TestCase):
    def test_fragmented_import(self):
        s=StderrSignals();s.feed(b"ModuleNot");s.feed(b"FoundError: private path")
        d=summarize("child_exit",1,True,s,last_stage="startup")
        self.assertEqual(d["reason"],"import");self.assertNotIn("private",json.dumps(d))
        s.clear();self.assertEqual(s.tail,b"")
    def test_kill(self):
        self.assertEqual(summarize("child_exit",-9,True,StderrSignals(),last_stage="control")["reason"],"killed")
    def test_legacy_and_new(self):
        p=NativeAlphaProbe(Path("/tmp"),"test")
        old=p.failure("supervisor_failed");self.assertEqual(canonical(old),old)
        p.worker_phase("control");p.worker_phase("child_exit");p.worker_exit=-9
        r=p.interrupted_report("supervisor_failed")
        self.assertEqual(r["supervisor_diagnostic"]["last_stage"],"control")
        self.assertEqual(canonical(r),r)
        with self.assertRaises(ValueError):canonical(dict(r,failure_code="payload_download_failed"))
        with self.assertRaises(ValueError):canonical(dict(r,supervisor_diagnostic=dict(r["supervisor_diagnostic"],path="secret")))
    def test_timeout_reason(self):
        p=NativeAlphaProbe(Path("/tmp"),"test");p.worker_phase("probe");p.worker_error(asyncio.TimeoutError())
        d=p.interrupted_report("supervisor_failed")["supervisor_diagnostic"]
        self.assertEqual((d["phase"],d["last_stage"],d["reason"]),("timeout","probe","timeout"))
    def test_cleanup_reason(self):
        p=NativeAlphaProbe(Path("/tmp"),"test");p.worker_phase("cleanup");p.worker_reason="cleanup"
        self.assertEqual(p.interrupted_report("supervisor_failed")["supervisor_diagnostic"]["reason"],"cleanup")
class RealWorker(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        if os.geteuid()==0 or 0 in os.getgroups():self.skipTest("non-root test account required")
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.probe=NativeAlphaProbe(self.root,pwd.getpwuid(os.geteuid()).pw_name);self.probe.ready=lambda:True
    async def launch(self,source=None,timeout=10):
        self.probe.TIMEOUT=timeout
        if source is not None:
            # Put synthetic test script in the test directory only. Never
            # replace the deployed worker or accept a frontend-supplied path.
            with tempfile.NamedTemporaryFile(mode="w",suffix=".py",prefix="supervisor-fixture-",dir=Path(__file__).parent,delete=False) as f:
                f.write(source);p=Path(f.name)
            self.addCleanup(p.unlink,missing_ok=True);self.probe.CHILD=p.name
        self.assertEqual(self.probe.start(True,False),"started")
        await self.probe.task
        self.assertIsNone(self.probe.process)
        return self.probe.report
    async def test_real_missing_report(self):
        r=await self.launch("pass\n")
        self.assertEqual(r["supervisor_diagnostic"]["reason"],"no_report")
        self.assertEqual(r["supervisor_diagnostic"]["exit_code"],0)
    async def test_real_import_failure(self):
        r=await self.launch("print('alpha_probe_progress=entered',flush=True)\nimport nonexistent_deckbild_ci_module\n")
        d=r["supervisor_diagnostic"];self.assertEqual((d["reason"],d["exit_code"],d["worker_entered"]),("import",1,True))
    async def test_real_bad_receipt(self):
        r=await self.launch("print('alpha_probe_progress=entered',flush=True)\nprint('alpha_probe_json={}',flush=True)\n")
        self.assertEqual(r["supervisor_diagnostic"]["reason"],"invalid_receipt")
    async def test_real_killed_control(self):
        r=await self.launch("import os,signal\nprint('alpha_probe_progress=entered',flush=True)\nprint('alpha_probe_progress=control',flush=True)\nos.kill(os.getpid(),signal.SIGKILL)\n")
        d=r["supervisor_diagnostic"];self.assertEqual((d["reason"],d["last_stage"],d["exit_code"]),("killed","control",-9))
    async def test_real_timeout(self):
        r=await self.launch("import time\nprint('alpha_probe_progress=entered',flush=True)\nprint('alpha_probe_progress=probe',flush=True)\ntime.sleep(10)\n",timeout=1)
        d=r["supervisor_diagnostic"];self.assertEqual((d["reason"],d["last_stage"]),("timeout","probe"))
    async def test_real_receipt(self):
        receipt=self.probe.failure("amd_pci_missing")
        r=await self.launch("print('alpha_probe_progress=entered',flush=True)\nprint("+repr("alpha_probe_json="+json.dumps(receipt))+",flush=True)\n")
        self.assertEqual(r,receipt)
    async def test_actual_packaged_worker(self):
        # The CI runner has no AMD GPU. The unmodified physical gate must
        # stop before any actual probe. No fake PCI or successful GPU result.
        if any((p/"vendor").is_file() and (p/"vendor").read_text().strip()=="0x1002" and (p/"class").read_text().strip().startswith("0x03") for p in Path("/sys/bus/pci/devices").glob("*")):self.skipTest("AMD CI host")
        r=await self.launch()
        self.assertIn(r["failure_code"],("amd_pci_missing","idle_or_memory"))
        self.assertTrue(self.probe.worker_entered)
if __name__=="__main__":unittest.main(verbosity=2)
