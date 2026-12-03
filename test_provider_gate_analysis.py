import unittest
from provider_gate_analysis import assess
from fixed_provider_trial import result,LOADER_HASH,PROVIDER_HASH

def report(provider=None):
    data={"adapter":[4098,5173,1],"physical_device_reported":True,
          "actual_game_route":False,"timing":{"status":"passed"}}
    if provider is not None:data["provider_trial"]=provider
    return {"stages":{"environment":{"status":"passed","data":{"observer_preflight":{
             "abi_match":True,"loader":{"sha256":LOADER_HASH},"upscaler":{"sha256":PROVIDER_HASH}}}},
             "fsr":{"status":"passed","data":data}}}

class ProviderGateAnalysisTests(unittest.TestCase):
    def test_old_and_failed_receipts_never_advance(self):
        for p in (None,result("trial_failed"),result("bundle_missing")):
            r=assess(report(p))
            self.assertFalse(r["isolated_device_parity"])
            self.assertEqual(r["next_gate"],"isolated_exact_game_provider")
    def test_pass_isolated_only_not_runtime(self):
        r=assess(report(result("ok",2,"3.1.2")))
        self.assertTrue(r["isolated_device_parity"])
        self.assertEqual(r["version"],"3.1.2")
        self.assertFalse(r["runtime_approved"])
        self.assertFalse(r["game_qualified"])
    def test_independent_mismatch_blocks(self):
        for k,v in (("adapter",[4098,123,1]),("actual_game_route",True),("physical_device_reported",False)):
            data=report(result("ok",1));data["stages"]["fsr"]["data"][k]=v
            self.assertFalse(assess(data)["isolated_device_parity"])
        data=report(result("ok",1));data["stages"]["environment"]["data"]["observer_preflight"]["loader"]["sha256"]="0"*64
        self.assertEqual(assess(data)["reason"],"independent_evidence_mismatch")
    def test_diagnostics_retained_without_claiming_success(self):
        d={"mode":"direct","stage":"query","outer_exit":25,"child_exit":1}
        r=assess(report(result("trial_failed",version="auto",diagnostic=d)))
        self.assertEqual(r["diagnostic"],d)
        self.assertFalse(r["runtime_approved"])
