import copy,unittest
from gameplay_acceptance import evaluate
from fixed_report import gameplay,render_inputs
from direct_input_schema import empty as empty_direct
from live_readback_schema import empty as empty_live
from test_live_readback import RUN,ROW,C,data
from test_direct_input import ROW as DIRECT
def fixture():
    # Synthetic contract, never a game/device receipt.
    d=data();d.update(performance_status="passed",segments=[{"sample_count":100,"fps_from_mean":40,"mean_frametime_ms":25,"hardware":{"gpu_busy_pct":{"n":10,"mean":70},"vram_total_mib":{"mean":1024},"gtt_used_mib":{"mean":2048}}}])
    direct=empty_direct(RUN)
    p={**DIRECT,"depth_fmt":28,"motion_fmt":18,"motion_scale":[853,533],"camera_far":6500}
    direct["rows"]=[p,{**p,"route":3}]
    live=empty_live(RUN)
    c=C.copy();c[4]-=1;c[7]+=1
    live["rows"]=[{**ROW,"generation":i,"counters":c.copy()} for i in range(1,4)]
    d.update(direct_input_status="reported",direct_input_evidence=direct,live_readback_status="reported",live_readback_evidence=live)
    return d
class Tests(unittest.TestCase):
    def test_complete_even_without_legacy(self):
        r=evaluate(fixture(),RUN);self.assertTrue(r["complete"],r)
        self.assertEqual(r["readbacks"],3);self.assertEqual(r["sample_count"],768)
        self.assertAlmostEqual(r["depth"]["mean"],(4194304-1)/(65535*256))
        self.assertEqual(r["motion"]["mean_magnitude"],171/32)
    def test_native_depth_plane_receipt(self):
        d=fixture()
        for row in d["live_readback_evidence"]["rows"]:
            row.update(native_depth_format=19,depth_row_pitch=3584,copy_bytes=1873188,readback_bytes=1967616)
        self.assertTrue(evaluate(d,RUN)["complete"])
        d["live_readback_evidence"]["rows"][0]["depth_row_pitch"]=3412
        self.assertFalse(evaluate(d,RUN)["complete"])
    def test_admission_never_substitutes_for_gpu_values(self):
        d=fixture();e=d["live_readback_evidence"]
        e["rows"]=[];e["admission"]=[{"revision":2,"sequence":1,"code":17,"mask":123,"phase":0,"lease_bound":True}]
        d["live_readback_status"]="empty"
        self.assertFalse(evaluate(d,RUN)["complete"])
        self.assertEqual(evaluate(d,RUN)["readbacks"],0)
    def test_reject_incomplete(self):
        for k in ("direct_input_evidence","live_readback_evidence","segments"):
            d=fixture();d.pop(k);self.assertFalse(evaluate(d,RUN)["complete"],k)
        d=fixture();self.assertFalse(evaluate(d,"b"*32)["complete"])
        d=fixture();d["live_readback_evidence"]["rows"][0]["scale"]=[1,1]
        self.assertFalse(evaluate(d,RUN)["complete"])
        d=fixture();d["live_readback_evidence"]["rows"]=d["live_readback_evidence"]["rows"][:1]
        self.assertFalse(evaluate(d,RUN)["complete"])
    def test_report_derived_summary_cannot_be_forged(self):
        d=data();d.update(live_readback_status="empty",live_readback_evidence=empty_live(RUN))
        d["render_inputs"]=render_inputs(d)
        d["input_acceptance"]=evaluate(d,RUN);gameplay(d)
        d["input_acceptance"]["complete"]=True
        with self.assertRaises(ValueError):gameplay(d)
if __name__=="__main__":unittest.main()
