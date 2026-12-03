import json,unittest
from namespace_trial_receipt import result,canonical
from provider_trial_runner import decode
from fsr_report import canonical as fsr_canonical
from test_fixed_measurement import fsr
from provider_trial_receipt import result as provider_result
class NamespaceReceiptTests(unittest.TestCase):
    def test_strict_separate_scope(self):
        r=result("ok","3.1.5",1)
        self.assertEqual(canonical(r),r)
        for k in ("actual_game_route","game_qualified","runtime_approved","installation_authorized"):
            with self.assertRaises(ValueError):canonical(dict(r,**{k:True}))
        with self.assertRaises(ValueError):canonical(dict(r,path="/private"))
    def test_namespace_needs_regular_provider_proof(self):
        r=fsr();r["namespace_trial"]=result("ok","3.1.5",1)
        with self.assertRaises(ValueError):fsr_canonical(r)
        r["provider_trial"]=provider_result("ok",1,"3.1.5")
        self.assertEqual(fsr_canonical(r)["namespace_trial"],r["namespace_trial"])
    def test_independent_worker_protocol(self):
        r=result("ok","3.1.5",1)
        raw=b"provider_worker_stage=worker_cleanup\nprovider_worker_result="+json.dumps(r).encode()+b"\n"
        self.assertEqual(decode(raw,0,private=True),r)
        self.assertEqual(decode(raw,0)["status"],"failed")
        self.assertEqual(decode(b"provider_worker_stage=worker_import\n",1,private=True)["stage"],"worker_import")

    def test_start_diagnostic_retains_outer_exit_without_paths(self):
        d={"mode":"direct","outer_exit":1,"category":"readonly_path"}
        r=result("trial_failed",stage="prefix_init",diagnostic=d)
        self.assertEqual(canonical(r),r)
        for bad in (dict(d,category="/private/path"),dict(d,outer_exit=True),dict(d,extra="/private")):
            with self.assertRaises(ValueError):canonical(dict(r,diagnostic=bad))
        self.assertEqual(canonical(result("trial_failed",stage="launch"))["stage"],"launch")
