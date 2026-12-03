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
    def cost(self,generation=1,ticks=800):
        return {"generation":generation,"duration_ticks":ticks,"timestamp_frequency":1000000,"logical_buffer_bytes":848,"allocation_estimate_bytes":196608,"full_texture_copy_bytes":0}
    def test_timing_and_memory_aggregation(self):
        import copy
        d=self.evidence()
        first=d["histograms"][0];first["cost"]=self.cost()
        second=copy.deepcopy(first);second["cost"]=self.cost(2,1200)
        third=copy.deepcopy(first);del third["cost"]
        d["histograms"]=[first,second,third]
        result=summarize(d,RUN)
        c=result["compact_pass_cost"]
        self.assertEqual((c["timed_passes"],c["untimed_passes"]),(2,1))
        self.assertAlmostEqual(c["dispatch_barrier_ms_total"],2)
        self.assertAlmostEqual(c["dispatch_barrier_ms_mean"],1)
        self.assertEqual(c["max_single_pass_buffer_allocation_estimate_bytes"],196608)
        self.assertFalse(c["full_frame_overhead_measured"])
        self.assertFalse(c["total_gpu_memory_measured"])
        self.assertEqual(result["semantic"]["roles"]["Roughness"]["timed_passes"],2)
    def test_cost_is_optional(self):
        self.assertIsNone(summarize(self.evidence(),RUN)["compact_pass_cost"])
    def test_invalid_cost_rejected(self):
        for key,value in (("timestamp_frequency",0),("duration_ticks",-1),("duration_ticks",61000000),("generation",True),("logical_buffer_bytes",847),("allocation_estimate_bytes",1048577),("full_texture_copy_bytes",1)):
            d=self.evidence();d["histograms"][0]["cost"]={**self.cost(),key:value}
            with self.subTest(key=key),self.assertRaises(ValueError):canonical(d,RUN)
    def test_duplicate_generation_rejected(self):
        import copy
        d=self.evidence();d["histograms"][0]["cost"]=self.cost()
        d["histograms"].append(copy.deepcopy(d["histograms"][0]))
        with self.assertRaises(ValueError):canonical(d,RUN)
if __name__=="__main__":unittest.main()
