import hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from fsr_timing_device import stage_timing,run_timing
from fsr_timing_report import canonical_timing
from fsr_gpu_timing import TARGETS,MODES
from fsr_report import receipt,identity
def samples(mode):
    return [dict(frame=i,frequency=1000000,model_ticks=12 if mode=="same-on" else 0,fsr_ticks=30,readback_ticks=5,total_ticks=47 if mode=="same-on" else 35) for i in range(6)]
def case(w,h):
    return dict(extent=[w,h],output_extent=[2*w,2*h],modes={m:samples(m) for m in MODES},changed_pixels=[1]*6)
def compatibility(timing):
    return dict(status="passed",runtime_approved=False,physical_device_reported=True,adapter=[4098,5173,1],frames=24,changed_pixels=[1]*6,parity=[dict(frame=i,off_vs_bypass_max=0,same_vs_two_list_max=0) for i in range(6)],timing=timing)
class TimingDeviceTests(unittest.TestCase):
    def test_receipt_all_extents(self):
        timing=dict(revision="gpu-timing-v1",status="passed",cases=[case(*x) for x in TARGETS],secret="/home/deck/token")
        r=receipt(compatibility(timing),identity())
        self.assertEqual(len(r["timing"]["cases"]),3)
        self.assertNotIn("/home/deck",json.dumps(r))
        self.assertEqual(r["timing"],canonical_timing(r["timing"]))
        timing["cases"][1]["output_extent"]=[1080,1120]
        with self.assertRaises(ValueError):receipt(compatibility(timing),identity())
    def test_partial_does_not_invalidate_compatibility(self):
        t=dict(revision="gpu-timing-v1",status="failed",cases=[case(*TARGETS[0])],failed_extent=list(TARGETS[1]),failure_code="timeout")
        r=receipt(compatibility(t),identity())
        self.assertEqual(r["status"],"passed");self.assertEqual(r["timing"]["status"],"failed")
        self.assertEqual(len(r["timing"]["cases"]),1)
        t["status"]="passed"
        with self.assertRaises(ValueError):canonical_timing(t)
    def test_hash_and_physical_gate(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);exe=p/"timed-fsr.exe";exe.write_bytes(b"fixture")
            (p/"timed-fsr.sha256").write_text(hashlib.sha256(b"fixture").hexdigest())
            stage_timing(p,p/"copy.exe");self.assertEqual((p/"copy.exe").read_bytes(),b"fixture")
            route=(p,p,p/"proton","direct",p/"probe.exe",{})
            calls=[]
            def run(cwd,steam,exe,strategy,probe,env,args,log):
                self.assertEqual(env["DECKBILD_FSR_PHYSICAL_AMD"],"1")
                self.assertEqual(env["DECKBILD_FSR_TIMING"],"1")
                calls.append((int(args[4]),int(args[5]),args[-2]))
                if len(calls)==3:return -124,b"",None
                return 0,b"valid",0
            with patch("fsr_timing_device.inputs",side_effect=lambda p,w,h:p.mkdir()),patch("fsr_timing_device.full_launch",side_effect=run),patch("fsr_timing_device.verify_mode",return_value=[4098,5173,1]),patch("fsr_timing_device.rows",side_effect=lambda raw,m:samples(m)),patch("fsr_timing_device.compare",return_value=[1]*6):
                result=run_timing(p/"timing",p,p,route,lambda:True,[4098,5173,1],p)
            self.assertEqual(calls,[(640,400,"bypass"),(640,400,"same-on"),(560,540,"bypass")])
            self.assertEqual(result["failure_code"],"timeout")
            self.assertEqual(len(result["cases"]),1)
            self.assertFalse((p/"timing/640x400").exists())
            exe.write_bytes(b"tampered")
            with self.assertRaises(ValueError):stage_timing(p,p/"bad.exe")
    def test_reject_ticks(self):
        t=dict(revision="gpu-timing-v1",status="passed",cases=[case(*x) for x in TARGETS])
        t["cases"][0]["modes"]["same-on"][0]["total_ticks"]=1
        with self.assertRaises(ValueError):canonical_timing(t)
