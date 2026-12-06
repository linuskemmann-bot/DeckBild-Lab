"""Synthetic diagnostics and direct offscreen route regression."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from native_alpha_probe_diagnostic import diagnose,canonical_diagnostic
from native_alpha_probe import canonical,NativeAlphaProbe
import native_alpha_probe_child as child

class Diagnostic(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.log=Path(self.temp.name)/"stdout.log"
    def d(self,raw,mode="bypass",rc=1):
        self.log.write_bytes(raw)
        return diagnose(self.log,mode,"ge_10_32","direct",rc,{"display":False,"wayland":False})
    def test_headless_backend_receipt(self):
        d=self.d(b"available_provider=3.1.6 id=17700776140660019206\r\ncreate_rc=0\r\nNATIVE_REVIEW_BACKEND_OPEN_PASS version=3.1.6\r\nNATIVE_REVIEW_ADAPTER vendor=4098 device=5173 software_flag=0\r\nNATIVE_ALPHA_FRAME mode=bypass frame=0 recorded=0\r\n")
        self.assertTrue(d["provider_listed"]);self.assertTrue(d["context_created"]);self.assertTrue(d["backend_open"])
        self.assertEqual(d["frames_seen"],1);self.assertEqual(d["adapter_kind"],"amd_candidate")
        self.assertFalse(d["display"]);self.assertFalse(d["wayland"])
    def test_software_flag_not_sufficient(self):
        d=self.d(b"NATIVE_REVIEW_ADAPTER vendor=65541 device=0 software_flag=0\n")
        self.assertEqual(d["adapter_kind"],"software");self.assertEqual(d["signal"],"adapter")
    def test_timeout_and_export_failure(self):
        self.assertEqual(self.d(b"official API exports missing",rc=-124)["signal"],"timeout")
        self.assertEqual(self.d(b"official API exports missing")["signal"],"loader_exports")
    def test_no_paths_or_log(self):
        d=self.d(b"/home/deck/private-token\nnative DLL exact alpha route\n")
        self.assertEqual(d["signal"],"route")
        self.assertNotIn("/home",json.dumps(d))
        with self.assertRaises(ValueError):canonical_diagnostic(dict(d,raw="/home/deck"))
    def test_phase_mismatch(self):
        d=self.d(b"native DLL FFX dispatch",mode="probe")
        r=NativeAlphaProbe(Path("."),"test").failure("control_failed")
        with self.assertRaises(ValueError):canonical(dict(r,diagnostic=d))
        r["failure_code"]="probe_failed"
        self.assertEqual(canonical(dict(r,diagnostic=d))["diagnostic"],d)
    def test_tail_read(self):
        d=self.d(b"x"*200000+b"\nNATIVE_REVIEW_BACKEND_OPEN_PASS version=3.1.6\nnative retired cost receipt\n")
        self.assertTrue(d["backend_open"]);self.assertEqual(d["signal"],"retirement")

class DirectRoute(unittest.TestCase):
    def test_control_uses_explicit_native_direct_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);package=root/"package";(package/"fixture").mkdir(parents=True)
            (package/"fixture"/"alpha-native-owner.exe").write_bytes(b"fixture")
            (package/"fixture"/"amd_fidelityfx_loader_dx12.dll").write_bytes(b"fixture")
            def launch(cmd,**kwargs):
                self.assertEqual(cmd[:2],["/fake/proton","run"])
                self.assertIn("bypass",cmd)
                self.assertEqual(kwargs["env"]["WINEDLLOVERRIDES"],"dxgi,d3d12,d3d12core=n")
                self.assertEqual(kwargs["cwd"],root/"bypass")
                self.assertEqual(kwargs["env"]["STEAM_COMPAT_DATA_PATH"],str(root/"bypass"/"prefix"))
                self.assertNotIn("DISPLAY",kwargs["env"])
                return type("Exit",(),{"returncode":0})()
            with patch.object(child.subprocess,"run",side_effect=launch):
                self.assertEqual(child.run_mode(root,package,"bypass",Path("/fake/steam"),Path("/fake/proton"),"direct",{"HOME":tmp}),0)
            self.assertTrue((root/"bypass/prefix").is_dir())
if __name__=="__main__":unittest.main(verbosity=2)
