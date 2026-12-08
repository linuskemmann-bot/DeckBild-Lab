"""Next-generation comparison, identity and interruption regression."""
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
from native_alpha_next_receipt import CURRENT_SHA,ORDER,canonical as variant_canonical,from_legacy,failure,run_variant
from native_alpha_comparison import compare_reports
from native_alpha_probe import canonical,NativeAlphaProbe
from native_alpha_private_probe import NextPrivateNativeAlphaProbe
from native_alpha_contents_fetch import DownloadFailure
from native_alpha_outbox import encode
from test_native_alpha_comparison import receipt
from test_native_alpha_specialization import base
from test_native_alpha_stage_profile import detail
from test_native_alpha_overlay import stream,line
def reference():
    return canonical(dict(base(),reference_overlay_sha256=CURRENT_SHA,variants={}))
def variant(k):
    return from_legacy(k,compare_reports(receipt(),receipt(5. if k=="profile" else 1.7),{5173}),detail() if k=="profile" else None)
def result(*keys):
    return dict(reference(),variants={k:variant(k) for k in keys})
class Receipts(unittest.TestCase):
    def test_exact(self):
        r=result(*ORDER);self.assertEqual(canonical(r),r)
        raw=encode(dict(schema="lab-native-alpha-receipt-v1",run_id="a"*32,started_unix=1,finished_unix=2,result=r))
        self.assertLess(len(raw),8192)
    def test_variant_identity(self):
        for k in ORDER:
            r=variant(k)
            for bad in (dict(r,reference_overlay_sha256="wrong"),dict(r,overlay_sha256="wrong"),dict(r,variant="unknown"),dict(r,reference_model_ms=9),dict(r,runtime_approved=True),dict(r,raw_log="private")):
                with self.subTest(k=k,bad=bad),self.assertRaises(ValueError):canonical(dict(reference(),variants={k:bad}))
    def test_mismatch_and_no_timing(self):
        b=receipt(5.);b["frame_sha256"]["0"]["probe"]="f"*64
        r=from_legacy("profile",compare_reports(receipt(),b,{5173}));self.assertEqual(r["status"],"output_mismatch");self.assertNotIn("timing",r)
        with self.assertRaises(ValueError):variant_canonical("profile",dict(r,timing=detail()))
    def test_profile_sum(self):
        d=detail();d["stage_ticks"][0]+=1
        with self.assertRaises(ValueError):variant_canonical("profile",dict(variant("profile"),timing=d))
    def test_no_mix_legacy(self):
        with self.assertRaises(ValueError):canonical(dict(reference(),comparison={}))
        with self.assertRaises(ValueError):canonical(dict(base(),variants={}))
    def test_failed_candidate_keeps_reference(self):
        self.assertEqual(canonical(dict(reference(),variants={"tile":failure("tile","control_failed")}))["model_ms"],3.)
class Flow(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.reference=receipt();self.verify=Mock()
        self.verify.verify.side_effect=[self.reference,receipt(1.7)]
        self.verify.receipts.return_value=(self.reference["adapters"]["probe"],[])
        self.idle=Mock(return_value=True);self.run=Mock(return_value=0)
    def invoke(self,k="pack_stem"):
        return run_variant(k,self.root,self.root/"base",self.root/"current",self.root/"overlay.zip",self.verify,self.reference,{5173},self.idle,self.run,None,None,"direct",{})
    def test_control_then_probe(self):
        with patch("native_alpha_next_receipt.stage_current_pack_stem") as stage:
            r=self.invoke()
        self.assertEqual(r,variant("pack_stem"));stage.assert_called_once()
        self.assertEqual([x.args[2] for x in self.run.call_args_list],["bypass","probe"])
    def test_no_launch_on_changed_reference(self):
        self.verify.verify.side_effect=[receipt(7.)]
        with patch("native_alpha_next_receipt.stage_current_pack_stem") as stage:
            self.assertEqual(self.invoke()["failure_code"],"baseline_invalid");stage.assert_not_called();self.run.assert_not_called()
    def test_control_failure_no_active_retry(self):
        self.run.return_value=-124
        with patch("native_alpha_next_receipt.stage_current_pack_stem"):self.assertEqual(self.invoke()["failure_code"],"control_failed")
        self.run.assert_called_once()
    def test_no_probe_when_game_starts(self):
        self.idle.side_effect=[True,True,False]
        with patch("native_alpha_next_receipt.stage_current_pack_stem"):self.assertEqual(self.invoke()["failure_code"],"not_idle")
        self.run.assert_called_once()
class Supervisor(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.probe=NextPrivateNativeAlphaProbe(Path(self.temp.name),"test",Mock())
    async def test_complete_all(self):
        self.probe.process=stream(line("alpha_probe_checkpoint_json",reference()),"alpha_probe_progress=variant:pack_stem",line("alpha_probe_checkpoint_json",result("pack_stem")),"alpha_probe_progress=variant:tile",line("alpha_probe_checkpoint_json",result("pack_stem","tile")),"alpha_probe_progress=variant:profile",line("alpha_probe_json",result(*ORDER)))
        await self.probe.read_result();self.assertEqual(self.probe.report,result(*ORDER))
    async def test_interruption_preserves_completed(self):
        self.probe.process=stream(line("alpha_probe_checkpoint_json",reference()),"alpha_probe_progress=variant:pack_stem",line("alpha_probe_checkpoint_json",result("pack_stem")),"alpha_probe_progress=variant:tile",exit=1)
        with self.assertRaises(ValueError):await self.probe.read_result()
        r=self.probe.interrupted_report("supervisor_failed")
        self.assertEqual(r["variants"]["pack_stem"],variant("pack_stem"));self.assertEqual(r["variants"]["profile"]["failure_code"],"comparison_interrupted")
    async def test_bad_checkpoint(self):
        self.probe.process=stream(line("alpha_probe_checkpoint_json",reference()),"alpha_probe_progress=variant:pack_stem",line("alpha_probe_checkpoint_json",result("tile")))
        with self.assertRaises(ValueError):await self.probe.read_result()
    async def test_omitted_candidate(self):
        self.probe.process=stream(line("alpha_probe_checkpoint_json",reference()),"alpha_probe_progress=variant:profile",line("alpha_probe_json",result("profile")))
        await self.probe.read_result();self.assertEqual(self.probe.report,result("profile"))
    async def test_missing_final_candidate_rejected(self):
        self.probe.process=stream(line("alpha_probe_checkpoint_json",reference()),"alpha_probe_progress=variant:pack_stem",line("alpha_probe_json",reference()))
        with self.assertRaises(ValueError):await self.probe.read_result()
    async def test_optional_download_failure(self):
        d=dict(stage="chunk",reason="http",http_status=403,chunk=0,release_reason="not_attempted",release_http_status=0)
        with patch("native_alpha_next_fetch.fetch_specialized",return_value=None),patch("native_alpha_next_fetch.fetch_next",side_effect=[None,DownloadFailure(d),None]):
            await self.probe.fetch_optional()
        self.probe.process=stream(line("alpha_probe_json",result("pack_stem","profile")))
        await self.probe.read_result()
        self.assertEqual(self.probe.report["variants"]["tile"]["download_diagnostic"],d)
    async def test_required_reference_failure(self):
        with patch("native_alpha_next_fetch.fetch_specialized",side_effect=ValueError("reference")),patch("native_alpha_next_fetch.fetch_next") as fetch:
            with self.assertRaises(ValueError):await self.probe.fetch_optional()
            fetch.assert_not_called()
if __name__=="__main__":unittest.main(verbosity=2)
