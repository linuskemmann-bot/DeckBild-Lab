import unittest
from native_render_evidence import canonical,empty,summarize
from test_semantic_evidence import batch,histogram
from test_native_dispatch_receipt import row,RUN
class NativeRenderEnvelope(unittest.TestCase):
    def evidence(self):
        d=empty(RUN);d["ffx"]=[row()]
        b=batch()
        b["rows"][6]["size"]=[1280,800]
        d["semantic"]=[{"offset_ms":100,"batch":b}]
        d["histograms"]=[{"offset_ms":110,"semantic_index":0,"sample":histogram()}]
        return d
    def test_complete_metadata_and_histograms(self):
        d=self.evidence();self.assertEqual(canonical(d,RUN),d)
        s=summarize(d,RUN);self.assertEqual(s["histogram_count"],1)
        self.assertEqual(s["semantic"]["roles"]["Roughness"]["reported_grid_points"],64)
        self.assertEqual(s["ffx"]["dispatch_samples"],1)
        self.assertFalse(s["independent_gpu_execution_verified"])
    def test_foreign_run_rejected(self):
        with self.assertRaises(ValueError):canonical(self.evidence(),"c"*32)
    def test_unmatched_dimensions_or_role_rejected(self):
        for change in ({"size":[1,1]},{"role":72}):
            d=self.evidence();d["histograms"][0]["sample"].update(change)
            with self.assertRaises(ValueError):canonical(d,RUN)
    def test_no_fixture_or_future_tag(self):
        d=self.evidence();d["semantic"][0]["batch"]["source"]="synthetic_sdk_fixture"
        with self.assertRaises(ValueError):canonical(d,RUN)
        d=self.evidence();d["semantic"][0]["offset_ms"]=120
        with self.assertRaises(ValueError):canonical(d,RUN)
    def test_empty_and_duplicate_dispatch(self):
        self.assertEqual(summarize(empty(RUN),RUN)["histogram_count"],0)
        d=self.evidence();d["ffx"].append(row())
        with self.assertRaises(ValueError):canonical(d,RUN)
if __name__=="__main__":unittest.main()
