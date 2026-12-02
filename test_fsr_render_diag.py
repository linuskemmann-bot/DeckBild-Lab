import tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
from fsr_render_diag import evidence,canonical_attempts,REVISION
from fsr_full_test import run_full
from fsr_report import receipt,identity
class RenderTests(unittest.TestCase):
    def test_exact_operation_and_profile(self):
        raw=b"fixture_frame_begin=0\nfixture_shader=pack\nfixture_stage=create_pso\nfixture_pso_profile=sm51 hr=2147500037\nfixture_pso_profile=sm50 hr=2147942487\nfixture_fail_line=128 expression=hr\nD3D12 HRESULT 2147942487\n/home/deck/private-token\n"
        d=evidence("same-off",raw,25,1,"process_failed")
        self.assertEqual(d["operation"],"CreateComputePipelineState");self.assertEqual(d["hresult"],2147942487)
        self.assertEqual(d["frame"],0);self.assertEqual(d["shader"],"pack")
        self.assertEqual(len(d["pso"]),2)
        r=receipt(dict(status="failed",failure_code="process_failed",fixture_revision=REVISION,render_attempts=[dict(d,secret="/home/deck/token")]),identity())
        self.assertNotIn("/home/deck",json.dumps(r));self.assertEqual(r["render_attempts"],[d])
    def test_invalid_claims(self):
        with self.assertRaises(ValueError):canonical_attempts([dict(mode="bypass",reason="passed",frames_seen=5,child_exit=0)])
        with self.assertRaises(ValueError):canonical_attempts([dict(mode="bypass",reason="process_failed",operation="secret")])
        with self.assertRaises(ValueError):receipt(dict(status="failed",failure_code="process_failed",fixture_revision="unapproved",render_attempts=[dict(mode="bypass",reason="process_failed")]),identity())
    def test_bypass_first_and_collect_other_modes(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);payload=base/"payload";payload.mkdir()
            route=(base,base,base/"proton","direct",base/"probe.exe",{})
            order=[]
            def run(cwd,steam,exe,strategy,probe,env,args,log):
                mode=args[-2];order.append(mode)
                raw=b"fixture_revision=precompiled-dxbc-v1\n"+b"".join(f"sequence_frame={i} reset=0\n".encode() for i in range(6))
                if mode=="same-off":return 25,b"fixture_stage=create_pso\nD3D12 HRESULT 2147500037\n",1
                return 0,raw,0
            with patch("fsr_full_test.full_launch",side_effect=run),patch("fsr_full_test.verify_mode",return_value=[4098,5173,1]),patch("fsr_full_test.data",return_value=[0.1]*4):
                r=run_full(base/"result",payload,base/"sdk",route,lambda:True)
            self.assertEqual(order,["bypass","same-off","same-on","on"])
            self.assertEqual(set(r["modes"]),{"bypass","same-on","on"});self.assertEqual(r["status"],"failed")
            self.assertEqual(canonical_attempts(r["render_attempts"]),r["render_attempts"])
    def test_stop_after_timeout(self):
        with tempfile.TemporaryDirectory() as d:
            b=Path(d);route=(b,b,b/"proton","direct",b/"probe",{})
            with patch("fsr_full_test.full_launch",return_value=(-124,b"",None)) as mock:
                r=run_full(b/"result",b,b/"sdk",route,lambda:True)
            mock.assert_called_once();self.assertEqual(r["render_attempts"][0]["reason"],"timeout")
