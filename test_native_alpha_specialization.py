"""Specialization receipts and fail-closed sequencing, without physical GPU."""
import asyncio,hashlib,io,tempfile,threading,unittest
from pathlib import Path
from unittest.mock import Mock,patch
import native_alpha_specialization as s
import native_alpha_specialization_fetch as f
from native_alpha_comparison import compare_reports
from native_alpha_probe import canonical,NativeAlphaProbe
from native_alpha_private_probe import SpecializationPrivateNativeAlphaProbe
from native_alpha_contents_fetch import DownloadFailure
from test_native_alpha_comparison import receipt,lab_result
from test_native_alpha_overlay import stream,line
def base():
    r=lab_result(None);del r["comparison"];r["reference_overlay_sha256"]=s.REFERENCE_SHA
    return canonical(r)
def comparison():return s.from_legacy(compare_reports(receipt(),receipt(1.7),{5173}))
class Receipts(unittest.TestCase):
    def test_exact(self):
        r=comparison();self.assertEqual(s.canonical(r),r)
        self.assertEqual(canonical(dict(base(),specialization=r))["specialization"],r)
        self.assertEqual(r["specialized_model_ms"],1.7)
    def test_mismatch(self):
        b=receipt();b["frame_sha256"]["0"]["probe"]="f"*64
        r=s.from_legacy(compare_reports(receipt(),b,{5173}));self.assertEqual((r["status"],r["exact_frames"]),("output_mismatch",5))
    def test_wrong_reference(self):
        r=comparison()
        for bad in (dict(r,reference_overlay_sha256="wrong"),dict(r,overlay_sha256="wrong"),dict(r,reference_model_ms=9),dict(r,runtime_approved=True),dict(r,raw_log="secret")):
            with self.subTest(bad=bad),self.assertRaises(ValueError):canonical(dict(base(),specialization=bad))
    def test_no_mix_legacy(self):
        with self.assertRaises(ValueError):canonical(dict(base(),comparison={}))
        r=base();del r["reference_overlay_sha256"]
        with self.assertRaises(ValueError):canonical(dict(r,specialization=comparison()))
    def test_failed_candidate_keeps_fusion(self):
        self.assertEqual(canonical(dict(base(),specialization=s.failure("control_failed")))["model_ms"],3.)
class Flow(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.reference=receipt();self.verify=Mock()
        self.verify.verify.side_effect=[self.reference,receipt(1.7)]
        self.verify.receipts.return_value=(self.reference["adapters"]["probe"],[])
        self.idle=Mock(return_value=True);self.run=Mock(return_value=0)
    def invoke(self):return s.compare_after_reference(self.root,self.root/"package",self.root/"fused-package",self.root/"specialization-overlay.zip",self.verify,self.reference,{5173},self.idle,self.run,None,None,"direct",{})
    def test_reference_then_candidate(self):
        with patch.object(s,"stage_specialized") as stage:
            r=self.invoke()
        self.assertEqual(r["status"],"passed");stage.assert_called_once()
        self.assertEqual([x.args[2] for x in self.run.call_args_list],["bypass","probe"])
        self.assertTrue(all(x.args[1]==self.root/"specialized-package" for x in self.run.call_args_list))
    def test_reference_changed_no_launch(self):
        self.verify.verify.side_effect=[receipt(7)]
        with patch.object(s,"stage_specialized") as stage:
            self.assertEqual(self.invoke()["failure_code"],"baseline_invalid")
            stage.assert_not_called();self.run.assert_not_called()
    def test_not_idle_no_launch(self):
        self.idle.return_value=False
        with patch.object(s,"stage_specialized") as stage:
            self.assertEqual(self.invoke()["failure_code"],"not_idle")
            stage.assert_not_called();self.run.assert_not_called()
    def test_control_failure_no_active_retry(self):
        self.run.return_value=-124
        with patch.object(s,"stage_specialized"):self.assertEqual(self.invoke()["failure_code"],"control_failed")
        self.run.assert_called_once()
    def test_game_starts_before_probe(self):
        self.idle.side_effect=[True,True,False]
        with patch.object(s,"stage_specialized"):self.assertEqual(self.invoke()["failure_code"],"not_idle")
        self.run.assert_called_once()
    def test_unverified_overlay_rejected(self):
        p=self.root/"specialization-overlay.zip";p.write_bytes(b"bad")
        with self.assertRaises(ValueError):s.stage_specialized(p,self.root/"package",self.root/"fused-package",self.root/"specialized-package")
class Fetch(unittest.TestCase):
    def test_pinned_request(self):
        data=b"synthetic";sync=Mock();sync.config.return_value={"repo":"test","token":"fake"}
        class R(io.BytesIO):status=200
        op=Mock();op.open.return_value=R(data)
        with tempfile.TemporaryDirectory() as name,patch.object(f,"opener",return_value=op),patch.object(f,"OVERLAY_SIZE",len(data)),patch.object(f,"OVERLAY_SHA",hashlib.sha256(data).hexdigest()),patch.object(f,"BLOB",hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()):
            p=f.fetch_specialized(sync,Path(name),threading.Event())
            self.assertEqual(p.name,"specialization-overlay.zip");self.assertEqual(p.read_bytes(),data)
            self.assertEqual(op.open.call_args.args[0].full_url,f.API+f.PATH+"?ref="+f.REF)
        sync.verify_private.assert_called_once()
class Supervisor(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.probe=SpecializationPrivateNativeAlphaProbe(Path(self.temp.name),"test",Mock())
    async def test_checkpoint_retained(self):
        self.probe.process=stream(line("alpha_probe_checkpoint_json",base()),exit=1)
        with self.assertRaises(ValueError):await self.probe.read_result()
        r=self.probe.interrupted_report("supervisor_failed")
        self.assertEqual(r["specialization"]["failure_code"],"comparison_interrupted")
        self.assertEqual({k:v for k,v in r.items() if k!="specialization"},base())
    async def test_final_checkpoint(self):
        self.probe.process=stream(line("alpha_probe_checkpoint_json",base()),line("alpha_probe_json",dict(base(),specialization=comparison())))
        await self.probe.read_result();self.assertEqual(self.probe.report["specialization"],comparison())
    async def test_optional_failure(self):
        d=dict(stage="chunk",reason="http",http_status=403,chunk=0,release_reason="not_attempted",release_http_status=0)
        with patch("native_alpha_overlay_fetch.fetch_overlay",return_value=None),patch("native_alpha_specialization_fetch.fetch_specialized",side_effect=DownloadFailure(d)):
            await self.probe.fetch_optional()
        self.probe.process=stream(line("alpha_probe_json",base()))
        await self.probe.read_result()
        self.assertEqual(self.probe.report["specialization"]["download_diagnostic"],d)
    async def test_reference_download_failure_no_candidate(self):
        with patch("native_alpha_overlay_fetch.fetch_overlay",side_effect=ValueError("reference")),patch("native_alpha_specialization_fetch.fetch_specialized") as download:
            await self.probe.fetch_optional();download.assert_not_called()
if __name__=="__main__":unittest.main(verbosity=2)
