import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from direct_input_client import receipt,validate_fields
from direct_input_schema import empty
from fixed_report import gameplay
from fixed_measurement import render_inputs
RUN="a"*32
ROW={"route":1,"sequence":1,"render":[853,533],"target":[1280,800],
     "depth_size":[853,533],"motion_size":[853,533],"depth_fmt":13,"motion_fmt":21,
     "depth_state":4,"motion_state":4,"dispatch_flags":0,"motion_scale":[853,-533],
     "jitter":[.25,-.5],"pre_exposure":1,"camera_near":.1,"camera_far":None,
     "vertical_fov":1,"world_scale":1,"reset":False,"optional_mask":1}
class Tests(unittest.IsolatedAsyncioTestCase):
    async def test_real_input_descriptor_without_backend(self):
        e=empty(RUN);e["rows"]=[ROW]
        b=SimpleNamespace(request=AsyncMock(return_value={"evidence":e}))
        d={"duration_s":150,"segments":[],"segments_total":0,"performance_status":"missing",
           "observation_status":"missing","observation":None,**await receipt(b,RUN,True)}
        d["render_inputs"]=render_inputs(d)
        self.assertEqual(gameplay(d),d)
        self.assertEqual(d["direct_input_evidence"]["rows"][0]["motion_scale"],[853,-533])
        self.assertFalse(d["direct_input_evidence"]["gpu_contents_verified"])
        self.assertEqual(d["observation_status"],"missing")
        with self.assertRaises(ValueError):validate_fields(d,"b"*32)
    async def test_wrong_schema_no_gpu_promotion(self):
        for e in ({**empty(RUN),"gpu_contents_verified":True},empty("b"*32),{**empty(RUN),"raw":"/private/path"}):
            b=SimpleNamespace(request=AsyncMock(return_value={"evidence":e}))
            self.assertEqual(await receipt(b,RUN,True),{"direct_input_status":"invalid_receipt"})
        validate_fields({})
