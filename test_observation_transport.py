import unittest
from unittest.mock import AsyncMock
from types import SimpleNamespace
from observation_transport import final_receipt,canonical
from test_fixed_measurement import A,B,L,S,D
from game_observation import reduce

class ObservationTransportTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.report=reduce(("\n".join((A,B,L,S,D))+"\n").encode())
    async def test_old_host_compatible(self):
        bridge=SimpleNamespace(request=AsyncMock(return_value={"report":self.report}))
        r,t=await final_receipt(bridge,"a"*32,True)
        self.assertEqual(r,self.report)
        self.assertEqual(t,{"source":"legacy","cache":"unknown","attempts":1})
    async def test_retry_and_checkpoint(self):
        bridge=SimpleNamespace(request=AsyncMock(side_effect=[ValueError("bridge_failed"),
            {"report":self.report,"observation_source":"retained_checkpoint","observation_cache":"write_failed"}]))
        r,t=await final_receipt(bridge,"a"*32,False)
        self.assertEqual(r,self.report)
        self.assertEqual(t,{"source":"retained_checkpoint","cache":"write_failed","attempts":2})
        self.assertEqual(bridge.request.await_count,2)
    async def test_profile_failure_not_retried(self):
        bridge=SimpleNamespace(request=AsyncMock(side_effect=ValueError("observer_profile_check_failed")))
        with self.assertRaisesRegex(ValueError,"observer_profile_check_failed"):
            await final_receipt(bridge,"a"*32,True)
        self.assertEqual(bridge.request.await_count,1)
    async def test_profile_read_boundaries_retry_once(self):
        for code in ("observer_profile_read_failed","observer_game_lookup_failed","observer_patch_check_failed"):
            bridge=SimpleNamespace(request=AsyncMock(side_effect=[ValueError(code),{"report":self.report}]))
            r,t=await final_receipt(bridge,"a"*32,True)
            self.assertEqual(r,self.report)
            self.assertEqual(t["attempts"],2)
            bridge=SimpleNamespace(request=AsyncMock(side_effect=ValueError(code)))
            with self.assertRaisesRegex(ValueError,"^"+code+"$"):
                await final_receipt(bridge,"a"*32,True)
            self.assertEqual(bridge.request.await_count,2)
    async def test_integrity_errors_never_retry(self):
        for code in ("profile_changed","profile_not_confirmed","observer_profile_record_invalid","observer_pin_unavailable"):
            bridge=SimpleNamespace(request=AsyncMock(side_effect=ValueError(code)))
            with self.assertRaisesRegex(ValueError,"^"+code+"$"):
                await final_receipt(bridge,"a"*32,False)
            self.assertEqual(bridge.request.await_count,1)
    def test_profile_error_codes_are_serializable(self):
        from fixed_measurement import observer_reason
        from fixed_report import REASONS
        for code in ("observer_pin_unavailable","observer_profile_read_failed","observer_profile_record_invalid",
                     "observer_game_lookup_failed","observer_patch_check_failed"):
            self.assertEqual(observer_reason(ValueError(code)),code)
            self.assertIn(code,REASONS)
    async def test_invalid_receipt_never_accepted(self):
        for response in ({"report":self.report,"observation_source":"final_log"},
                         {"report":self.report,"observation_source":"private/path","observation_cache":"saved"},
                         {"report":{},"observation_source":"final_log","observation_cache":"saved"}):
            bridge=SimpleNamespace(request=AsyncMock(return_value=response))
            with self.assertRaisesRegex(ValueError,"observation_invalid_receipt"):
                await final_receipt(bridge,"a"*32,True)
    def test_partial_checkpoint_cannot_be_promoted(self):
        from fixed_report import gameplay
        from fixed_measurement import render_inputs
        d={"duration_s":120,"segments":[],"segments_total":0,"performance_status":"missing",
           "observation_status":"partial","observation":self.report,
           "observation_transport":{"source":"retained_checkpoint","cache":"saved","attempts":1}}
        d["render_inputs"]=render_inputs(d)
        gameplay(d)
        d["observation_status"]="passed"
        with self.assertRaises(ValueError):gameplay(d)
