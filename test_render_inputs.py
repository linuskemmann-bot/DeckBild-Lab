import unittest
from fixed_report import render_inputs,gameplay
from game_observation import reduce
from test_fixed_measurement import A,B,L,S,D
class RenderInputs(unittest.TestCase):
    def data(self):
        return {"duration_s":120,"segments":[],"segments_total":0,"performance_status":"missing","observation_status":"missing","observation":None}
    def test_missing_is_explicit(self):
        d=self.data();d["render_inputs"]=render_inputs(d)
        for v in d["render_inputs"].values():
            self.assertEqual(v["status"],"unavailable");self.assertIsNone(v["mean"]);self.assertFalse(v["raw_buffer_captured"])
        self.assertEqual(gameplay(d),d)
    def test_dispatch_metadata_not_vectors(self):
        d=self.data();d["observation"]=reduce(("\n".join((A,B,L,S,D))+"\n").encode())
        d["observation_status"]="passed"
        d["render_inputs"]=render_inputs(d)
        self.assertEqual(d["render_inputs"]["depth"]["dispatch_descriptors"],[{"width":640,"height":400,"format_id":41}])
        self.assertEqual(d["render_inputs"]["motion"]["dispatch_descriptors"],[{"width":640,"height":400,"format_id":34,"motion_scale":[-2.0,2.0]}])
        self.assertEqual(d["render_inputs"]["motion"]["status"],"dispatch_metadata")
        self.assertIsNone(d["render_inputs"]["motion"]["mean"])
        self.assertEqual(gameplay(d),d)
        d["render_inputs"]["motion"]["raw_buffer_captured"]=True
        with self.assertRaises(ValueError):gameplay(d)
    def test_candidate_not_semantic_depth(self):
        d=self.data();d["segments"]=[{"adapter_samples":[{"producer":"reshade_metadata","depth_candidate_bound":True,"depth_valid_fraction":1,"buffers":{"depth":True}}]}]
        self.assertEqual(render_inputs(d)["depth"]["status"],"candidate_only")
    def test_adapter_stats_need_explicit_buffer(self):
        d=self.data();d["segments"]=[{"adapter_samples":[{"producer":"fsr_dispatch","motion_mean_px":3,"buffers":{"motion":True}},{"producer":"fsr_dispatch","motion_mean_px":9,"buffers":{"motion":False}}]}]
        row=render_inputs(d)["motion"]
        self.assertEqual(row["status"],"producer_reported_statistics")
        self.assertEqual(row["mean"],3);self.assertEqual(row["statistic_samples"],1)
