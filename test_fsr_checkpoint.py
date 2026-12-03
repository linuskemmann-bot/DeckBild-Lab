"""Fault injection for the real extracted FSR supervisor and receipt path."""
import asyncio,json,unittest
from unittest.mock import patch
from hardware_benchmark import FSRBenchmark,HardwareBenchmark
from fsr_report import identity,canonical
from test_fixed_measurement import fsr
from fixed_provider_trial import result

class FakeProcess:
    def __init__(self,lines,exit_code):
        self.stdout=asyncio.StreamReader(limit=131072)
        for label,value in lines:
            self.stdout.feed_data((label+"="+json.dumps(value)+"\n").encode())
        self.stdout.feed_eof();self.exit_code=exit_code
    async def wait(self):return self.exit_code

class Checkpoints(unittest.IsolatedAsyncioTestCase):
    async def run_case(self,lines,exit_code):
        reports=[];h=FSRBenchmark("/unused","deck",reports.append);h.ident=identity()
        h.process=FakeProcess(lines,exit_code)
        async def run(s):
            try:await s.read_result();s.state="complete"
            except Exception:s.state="failed"
        with patch.object(HardwareBenchmark,"run",run):await h.run()
        self.assertEqual(len(reports),1)
        self.assertEqual(canonical(h.report),h.report)
        return h.report
    def checkpoints(self):
        timed=fsr();base={k:v for k,v in timed.items() if k!="timing"}
        return [("fsr_checkpoint_compat_json",base),("fsr_checkpoint_timing_json",timed)],timed
    async def test_optional_crash_preserves_timing_and_parity(self):
        lines,timed=self.checkpoints()
        report=await self.run_case(lines,1)
        self.assertEqual(report["status"],"passed")
        self.assertEqual(report["timing"],timed["timing"])
        self.assertEqual(report["parity"],timed["parity"])
        self.assertEqual(report["provider_trial"]["status"],"failed")
        self.assertEqual(report["supervisor_diagnostic"],{"phase":"child_exit","checkpoint":"timing","child_exit":1})
    async def test_invalid_final_is_not_allowed_to_erase_checkpoint(self):
        lines,timed=self.checkpoints()
        report=await self.run_case(lines+[("fsr_report_json",dict(timed,provider_trial={"secret":"/private/path"}))],0)
        self.assertEqual(report["supervisor_diagnostic"]["phase"],"invalid_receipt")
        self.assertNotIn("/private/path",json.dumps(report))
        self.assertEqual(report["timing"],timed["timing"])
    async def test_compat_checkpoint_survives_timing_crash(self):
        lines,timed=self.checkpoints()
        report=await self.run_case(lines[:1],1)
        self.assertEqual(report["frames"],24)
        self.assertNotIn("timing",report)
    async def test_normal_completion(self):
        lines,timed=self.checkpoints();timed=dict(timed,provider_trial=result("ok",1,"3.1.2"))
        report=await self.run_case(lines+[("fsr_report_json",timed)],0)
        self.assertEqual(report["provider_trial"]["status"],"passed")
        self.assertNotIn("supervisor_diagnostic",report)
    async def test_private_crash_preserves_successful_provider(self):
        from namespace_trial_receipt import result as ns_result
        lines,timed=self.checkpoints();timed=dict(timed,provider_trial=result("ok",1,"3.1.5"))
        lines.append(("fsr_checkpoint_provider_json",timed))
        report=await self.run_case(lines,1)
        self.assertEqual(report["provider_trial"],timed["provider_trial"])
        self.assertEqual(report["namespace_trial"]["stage"],"supervisor_interrupted")
        self.assertEqual(report["timing"],timed["timing"])
        normal=await self.run_case(lines+[("fsr_report_json",dict(timed,namespace_trial=ns_result("ok","3.1.5",1)))],0)
        self.assertEqual(normal["namespace_trial"]["status"],"passed")
    async def test_no_checkpoint_failure_is_explicit(self):
        report=await self.run_case([],1)
        self.assertEqual(report["failure_code"],"supervisor_failed")
        self.assertEqual(report["supervisor_diagnostic"]["checkpoint"],"none")
