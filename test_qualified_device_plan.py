import unittest
from types import SimpleNamespace
from unittest.mock import patch
from qualified_device_plan import bind
from provider_trial_receipt import result,CANDIDATE,LOADER_HASH,PROVIDER_HASH
from test_provider_gate_analysis import report

class DeviceEvidenceTests(unittest.TestCase):
    def plan(self,**changes):
        return SimpleNamespace(**dict(dict(loader_sha=LOADER_HASH,provider_sha=PROVIDER_HASH,
            candidate_sha=CANDIDATE,exe_sha="d"*64,sdk_exact=False),**changes))
    def test_matched_device_report_never_grants_live_access(self):
        with patch("qualified_device_plan.encode",return_value=b"validated"):
            v=bind(report(result("ok",1,"3.1.5")),self.plan())
        self.assertEqual(v["status"],"matched")
        self.assertEqual(v["version"],"3.1.5")
        self.assertTrue(v["isolated_device_parity"])
        for k in ("game_qualified","runtime_approved","installation_authorized"):
            self.assertIs(v[k],False)
        self.assertEqual(v["next_gate"],"exclusive_launch_install_lease_and_explicit_consent")
    def test_changed_binary_blocks(self):
        for k in ("loader_sha","provider_sha","candidate_sha","exe_sha"):
            with patch("qualified_device_plan.encode",return_value=b"validated"):
                v=bind(report(result("ok",1,"3.1.5")),self.plan(**{k:"invalid"}))
            self.assertEqual(v["reason"],"current_files_differ")
            self.assertFalse(v["installation_authorized"])
    def test_failed_or_absent_report_blocks(self):
        for trial in (None,result("trial_failed")):
            with patch("qualified_device_plan.encode",return_value=b"validated"):
                v=bind(report(trial),self.plan())
            self.assertFalse(v["isolated_device_parity"])
            self.assertIsNone(v["report_sha256"])
    def test_validation_cannot_be_bypassed(self):
        with patch("qualified_device_plan.encode",side_effect=ValueError("invalid")):
            with self.assertRaises(ValueError):bind(report(result("ok",1)),self.plan())
    def test_release_environment_versions(self):
        from fixed_report import environment
        for ver in ("0.4.42","0.4.43"):
            env={"lab_version":ver,"bridge_protocol":1,"requested_profile":{"app_id":292030,"api":"unknown","scale":"stock","fg":"unknown"},"hardware":{}}
            self.assertEqual(environment(env),env)
