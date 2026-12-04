import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from live_readback_client import receipt,validate_fields
from live_readback_schema import empty,summarize
from fixed_report import gameplay,render_inputs
RUN="a"*32
C=[256,256,256,256,4194304,43776,16384,49151,171,0,0,0,0,256,0,0,0,0,0,0,0,0,0,0,0,0,0,256,0,0,0,0,0,0,0,0,0,0,0,0,0,27392,0,0,34048]
ROW={"generation":1,"render":[853,533],"depth":[853,533],"motion":[853,533],"grid":[16,16],
     "scale":[853,533],"copy_bytes":109184,"readback_bytes":114688,"counters":C,
     "fence_verified":True,"reset_verified":True,"raw_buffer_exported":False,"model_execution":False}
def data():
    return {"duration_s":150,"segments":[],"segments_total":0,"performance_status":"missing",
            "observation_status":"missing","observation":None}
class Tests(unittest.IsolatedAsyncioTestCase):
    async def test_real_statistics_not_legacy_backend(self):
        e=empty(RUN);e["rows"]=[ROW]
        d=data();d.update(await receipt(SimpleNamespace(request=AsyncMock(return_value={"evidence":e})),RUN,True))
        d["render_inputs"]=render_inputs(d)
        self.assertEqual(gameplay(d),d)
        self.assertEqual(d["render_inputs"]["depth"]["status"],"producer_reported_statistics")
        self.assertEqual(d["render_inputs"]["depth"]["mean"],1.0)
        self.assertEqual(d["render_inputs"]["motion"]["status"],"producer_reported_statistics")
        self.assertAlmostEqual(d["render_inputs"]["motion"]["mean"],171/32,places=5)
        self.assertEqual(d["observation_status"],"missing")
        with self.assertRaises(ValueError):validate_fields(d,"b"*32)
    async def test_invalid_is_not_motion_zero(self):
        e=empty(RUN);c=[0]*45;c[0]=256;e["rows"]=[{**ROW,"counters":c}]
        d=data();d.update(await receipt(SimpleNamespace(request=AsyncMock(return_value={"evidence":e})),RUN,True))
        r=render_inputs(d)
        self.assertIsNone(r["motion"]["mean"])
        self.assertEqual(r["depth"]["mean"],0)
        self.assertIsNone(summarize(c)["depth_mean"])
    async def test_wrong_schema_and_old_host(self):
        e=empty(RUN);e["rows"]=[{**ROW,"reset_verified":False}]
        self.assertEqual(await receipt(SimpleNamespace(request=AsyncMock(return_value={"evidence":e})),RUN,True),{"live_readback_status":"invalid_receipt"})
        old=data();self.assertEqual(render_inputs(old)["motion"]["status"],"unavailable")
        validate_fields({})
