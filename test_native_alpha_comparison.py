"""Review-only comparison regression: no physical execution or network."""
import copy,hashlib,math,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
import native_alpha_comparison as c
from native_alpha_probe import canonical,ARCHIVE_SHA

def receipt(ms=3.0):
    a=dict(vendor=4098,device=5173,software_flag=0)
    return dict(status="passed",fixture_only=True,runtime_approved=False,physical_game_approved=False,physical_hardware_attested=False,
        adapters={"bypass":dict(a),"probe":dict(a)},model_ms=ms,within_2ms=ms<=2,last_reset_bit_exact=True,
        frame_sha256={str(i):{m:hashlib.sha256(f"{i}/{m}".encode()).hexdigest() for m in ("bypass","probe")} for i in range(3)})

def lab_result(comparison):
    return dict(schema="lab-native-alpha-probe-v1",status="passed",runtime_approved=False,physical_game_approved=False,
        physical_hardware_attested=False,archive_sha256=ARCHIVE_SHA,adapter=dict(vendor=4098,device=5173,software_flag=0),
        pci_id_corroborated=True,proton="ge_10_32",strategy="direct",model_ms=3.,within_2ms=False,changed_pixels=10,
        mean_rgb_delta=.001,max_rgb_delta=.01,last_reset_bit_exact=True,comparison=comparison)

class Receipts(unittest.TestCase):
    def test_exact(self):
        r=c.canonical(c.compare_reports(receipt(),receipt(1.7),{5173}))
        self.assertEqual(r["status"],"passed");self.assertEqual(r["exact_frames"],6)
        self.assertEqual(canonical(lab_result(r))["comparison"],r)
    def test_mismatch_not_passed(self):
        b=receipt(1.7);b["frame_sha256"]["1"]["probe"]="f"*64
        r=c.canonical(c.compare_reports(receipt(),b,{5173}))
        self.assertEqual((r["status"],r["exact_frames"]),("output_mismatch",5))
    def test_wrong_adapter(self):
        b=receipt();b["adapters"]["probe"]["device"]=1
        with self.assertRaises(ValueError):c.compare_reports(receipt(),b,{5173})
    def test_malformed_hash(self):
        b=receipt();b["frame_sha256"]["1"]["probe"]="not a digest"
        with self.assertRaises(ValueError):c.compare_reports(receipt(),b,{5173})
    def test_bad_timing(self):
        for v in (0,-1,float("nan"),float("inf"),True):
            with self.subTest(v=v),self.assertRaises(ValueError):c.compare_reports(receipt(),receipt(v),{5173})
    def test_forged_approval_or_baseline(self):
        r=c.compare_reports(receipt(),receipt(1.7),{5173})
        with self.assertRaises(ValueError):canonical(lab_result(dict(r,runtime_approved=True)))
        with self.assertRaises(ValueError):canonical(lab_result(dict(r,baseline_model_ms=4.)))
    def test_failure_retains_baseline(self):
        r=canonical(lab_result(c.failure("control_failed")))
        self.assertEqual(r["status"],"passed")
        self.assertEqual(r["comparison"]["status"],"failed")

class Flow(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.reference=receipt()
        self.verify=Mock();self.verify.verify.side_effect=[self.reference,receipt(1.7)]
        self.verify.receipts.return_value=(self.reference["adapters"]["probe"],[])
        self.idle=Mock(return_value=True);self.run=Mock(return_value=0)
    def invoke(self):
        return c.compare_after_baseline(self.root,self.root/"package",self.root/"fused-overlay.zip",self.verify,self.reference,{5173},self.idle,self.run,None,None,"direct",{})
    def test_reference_then_control_then_probe(self):
        with patch.object(c,"stage_fused") as stage:
            r=self.invoke()
        self.assertEqual(r["status"],"passed");stage.assert_called_once()
        self.assertEqual([x.args[2] for x in self.run.call_args_list],["bypass","probe"])
        self.assertEqual(self.verify.read_frame.call_count,3)
    def test_reference_changed_no_launch(self):
        self.verify.verify.side_effect=[receipt(7)]
        with patch.object(c,"stage_fused") as stage:
            self.assertEqual(self.invoke()["failure_code"],"baseline_invalid")
            stage.assert_not_called();self.run.assert_not_called()
    def test_not_idle_no_launch(self):
        self.idle.return_value=False
        with patch.object(c,"stage_fused") as stage:
            self.assertEqual(self.invoke()["failure_code"],"not_idle")
            stage.assert_not_called();self.run.assert_not_called()
    def test_control_failure_no_active_retry(self):
        self.run.return_value=-124
        with patch.object(c,"stage_fused"):
            self.assertEqual(self.invoke()["failure_code"],"control_failed")
            self.run.assert_called_once()
    def test_game_starts_before_probe(self):
        self.idle.side_effect=[True,True,False]
        with patch.object(c,"stage_fused"):
            self.assertEqual(self.invoke()["failure_code"],"not_idle")
            self.run.assert_called_once()
    def test_overlay_rejection_no_launch(self):
        with patch.object(c,"stage_fused",side_effect=ValueError("hash")):
            self.assertEqual(self.invoke()["failure_code"],"overlay_invalid")
            self.run.assert_not_called()
    def test_unverified_overlay_rejected(self):
        p=self.root/"fused-overlay.zip";p.write_bytes(b"bad")
        with self.assertRaises(ValueError):c.stage_fused(p,self.root/"package",self.root/"fused-package")

if __name__=="__main__":unittest.main(verbosity=2)
