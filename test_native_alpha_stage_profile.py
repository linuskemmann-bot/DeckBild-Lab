"""Independent profiling scalar, sequence and interruption regressions."""
import tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
import native_alpha_stage_profile as p
from native_alpha_comparison import compare_reports
from native_alpha_probe import canonical,NativeAlphaProbe
from native_alpha_private_probe import ProfilePrivateNativeAlphaProbe
from native_alpha_contents_fetch import DownloadFailure
from native_stage_timing_receipt import SCHEMA
from test_native_alpha_comparison import receipt
from test_native_alpha_specialization import base,comparison
from test_native_alpha_overlay import stream,line
def detail():
    return dict(schema=SCHEMA,frame=0,generation=1,ticks=50000,frequency=10000000,
        stage_ticks=[1000,8000,4000,16000,15000,1000,5000],fixture_only=True,runtime_approved=False,physical_game_approved=False,physical_hardware_attested=False)
def profile():return p.from_legacy(compare_reports(receipt(),receipt(5.),{5173}),detail())
class Receipts(unittest.TestCase):
    def test_exact(self):
        r=profile();self.assertEqual(p.canonical(r),r)
        self.assertEqual(canonical(dict(base(),specialization=comparison(),stage_profile=r))["stage_profile"],r)
    def test_wrong_sum_or_cost(self):
        d=detail();d["stage_ticks"][0]+=1
        with self.assertRaises(ValueError):p.canonical(dict(profile(),timing=d))
        with self.assertRaises(ValueError):p.canonical(dict(profile(),profile_model_ms=4.))
    def test_wrong_identity_or_reference(self):
        r=profile()
        for bad in (dict(r,reference_overlay_sha256="wrong"),dict(r,overlay_sha256="wrong"),dict(r,reference_model_ms=9),dict(r,runtime_approved=True),dict(r,raw_log="private")):
            with self.subTest(bad=bad),self.assertRaises(ValueError):canonical(dict(base(),stage_profile=bad))
    def test_timing_only_on_parity(self):
        b=receipt(5.);b["frame_sha256"]["0"]["probe"]="f"*64
        r=p.from_legacy(compare_reports(receipt(),b,{5173}));self.assertEqual(r["status"],"output_mismatch")
        self.assertNotIn("timing",r)
        with self.assertRaises(ValueError):p.canonical(dict(r,timing=detail()))
    def test_failed_profile_preserves_specialization(self):
        r=canonical(dict(base(),specialization=comparison(),stage_profile=p.failure("probe_invalid")))
        self.assertEqual(r["specialization"],comparison())
class Flow(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.reference=receipt();self.verify=Mock()
        self.verify.verify.side_effect=[self.reference,receipt(5.)]
        self.verify.receipts.return_value=(self.reference["adapters"]["probe"],[])
        self.idle=Mock(return_value=True);self.run=Mock(return_value=0)
    def invoke(self):return p.profile_after_reference(self.root,self.root/"package",self.root/"fused-package",self.root/"stage-timing-overlay.zip",self.verify,self.reference,{5173},self.idle,self.run,None,None,"direct",{})
    def test_reference_then_profile(self):
        with patch.object(p,"stage_profile") as stage,patch.object(p,"read_stage_timing",return_value=detail()) as read:
            r=self.invoke()
        self.assertEqual(r,profile());stage.assert_called_once();read.assert_called_once()
        self.assertEqual([x.args[2] for x in self.run.call_args_list],["bypass","probe"])
    def test_no_profile_after_changed_reference(self):
        self.verify.verify.side_effect=[receipt(7.)]
        with patch.object(p,"stage_profile") as stage:
            self.assertEqual(self.invoke()["failure_code"],"baseline_invalid");stage.assert_not_called();self.run.assert_not_called()
    def test_no_active_probe_after_control_failure(self):
        self.run.return_value=-124
        with patch.object(p,"stage_profile"),patch.object(p,"read_stage_timing") as read:
            self.assertEqual(self.invoke()["failure_code"],"control_failed");read.assert_not_called()
        self.run.assert_called_once()
    def test_no_timing_on_mismatch(self):
        b=receipt(5.);b["frame_sha256"]["0"]["probe"]="f"*64
        self.verify.verify.side_effect=[self.reference,b]
        with patch.object(p,"stage_profile"),patch.object(p,"read_stage_timing") as read:
            r=self.invoke()
        self.assertEqual(r["status"],"output_mismatch");read.assert_not_called()
    def test_unverified_overlay_rejected(self):
        overlay=self.root/"stage-timing-overlay.zip";overlay.write_bytes(b"bad")
        with self.assertRaises(ValueError):p.stage_profile(overlay,self.root/"package",self.root/"fused-package",self.root/"profile-package")
class Supervisor(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.probe=ProfilePrivateNativeAlphaProbe(Path(self.temp.name),"test",Mock())
    async def test_complete_two_checkpoints(self):
        middle=dict(base(),specialization=comparison())
        self.probe.process=stream(line("alpha_probe_checkpoint_json",base()),line("alpha_probe_checkpoint_json",middle),"alpha_probe_progress=profiling",line("alpha_probe_json",dict(middle,stage_profile=profile())))
        await self.probe.read_result();self.assertEqual(self.probe.report["stage_profile"],profile())
    async def test_profile_interruption_preserves_comparison(self):
        middle=dict(base(),specialization=comparison())
        self.probe.process=stream(line("alpha_probe_checkpoint_json",base()),line("alpha_probe_checkpoint_json",middle),"alpha_probe_progress=profiling",exit=1)
        with self.assertRaises(ValueError):await self.probe.read_result()
        r=self.probe.interrupted_report("supervisor_failed")
        self.assertEqual(r["specialization"],comparison());self.assertEqual(r["stage_profile"]["failure_code"],"comparison_interrupted")
    async def test_profile_without_specialization(self):
        self.probe.process=stream(line("alpha_probe_checkpoint_json",base()),"alpha_probe_progress=profiling",line("alpha_probe_json",dict(base(),stage_profile=profile())))
        await self.probe.read_result();self.assertEqual(self.probe.report["stage_profile"],profile())
    async def test_changed_middle_checkpoint_rejected(self):
        bad=dict(base(),model_ms=4.,specialization=__import__("native_alpha_specialization").failure("control_failed"))
        self.probe.process=stream(line("alpha_probe_checkpoint_json",base()),line("alpha_probe_checkpoint_json",bad))
        with self.assertRaises(ValueError):await self.probe.read_result()
    async def test_missing_final_profile_rejected(self):
        middle=dict(base(),specialization=comparison())
        self.probe.process=stream(line("alpha_probe_checkpoint_json",base()),line("alpha_probe_checkpoint_json",middle),"alpha_probe_progress=profiling",line("alpha_probe_json",middle))
        with self.assertRaises(ValueError):await self.probe.read_result()
    async def test_profile_download_failure_preserves_comparison(self):
        d=dict(stage="chunk",reason="http",http_status=403,chunk=0,release_reason="not_attempted",release_http_status=0)
        with patch("native_alpha_overlay_fetch.fetch_overlay",return_value=None),patch("native_alpha_specialization_fetch.fetch_specialized",return_value=None),patch("native_alpha_stage_profile_fetch.fetch_profile",side_effect=DownloadFailure(d)):
            await self.probe.fetch_optional()
        self.probe.process=stream(line("alpha_probe_json",dict(base(),specialization=comparison())))
        await self.probe.read_result();self.assertEqual(self.probe.report["specialization"],comparison());self.assertEqual(self.probe.report["stage_profile"]["download_diagnostic"],d)
if __name__=="__main__":unittest.main(verbosity=2)
