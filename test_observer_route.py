import asyncio,json,unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from observer_route_client import receipt,validate_fields
from observer_route_schema import empty
from fixed_report import gameplay
from fixed_measurement import render_inputs
RUN="a"*32
class RouteReceiptTests(unittest.IsolatedAsyncioTestCase):
    async def test_reported_even_without_dispatch(self):
        e=empty(RUN);e.update(polls=1,log_read=True,backend_marker_max=1,malformed_max=1)
        b=SimpleNamespace(request=AsyncMock(return_value={"evidence":e}))
        result=await receipt(b,RUN,True)
        d={"duration_s":150,"segments":[],"segments_total":0,"performance_status":"missing",
           "observation_status":"missing","observation":None,**result}
        d["render_inputs"]=render_inputs(d)
        self.assertEqual(gameplay(d),d)
        self.assertEqual(d["observer_route_status"],"reported")
        self.assertEqual(d["observation_status"],"missing")
        self.assertEqual(d["render_inputs"]["depth"]["status"],"unavailable")
        with self.assertRaises(ValueError):validate_fields(d,"b"*32)
    async def test_invalid_receipt_and_old_host(self):
        for e in ({**empty(RUN),"private_path":"/secret"},empty("b"*32),{**empty(RUN),"proxy_gate_exact_polls":1}):
            b=SimpleNamespace(request=AsyncMock(return_value={"evidence":e}))
            self.assertEqual(await receipt(b,RUN,True),{"observer_route_status":"invalid_receipt"})
        b=SimpleNamespace(request=AsyncMock(side_effect=OSError("/private/path")))
        self.assertEqual(await receipt(b,RUN,True),{"observer_route_status":"host_unavailable"})
        self.assertEqual(await receipt(b,RUN,False),{"observer_route_status":"not_finalized"})
        validate_fields({})
    async def test_empty_never_promoted(self):
        b=SimpleNamespace(request=AsyncMock(return_value={"evidence":empty(RUN)}))
        d=await receipt(b,RUN,True)
        self.assertEqual(d["observer_route_status"],"empty")
        with self.assertRaises(ValueError):validate_fields({**d,"observer_route_status":"reported"})
