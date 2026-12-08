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
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.package=self.root/"package"
        (self.package/"fixture").mkdir(parents=True)
        for n in ("alpha-native-owner.exe","amd_fidelityfx_loader_dx12.dll"):(self.package/"fixture"/n).write_bytes(b"fixture")
        self.raw=b"NATIVE_REVIEW_BACKEND_OPEN_PASS version=3.1.6\nprobe_child_exit=0\n"
    def run_case(self,init=0,hello=True,full=None):
        target=self.root/"bypass";events=[]
        def stage(src,dst):
            events.append("stage");self.assertEqual(src.name,"fsr-preflight.exe")
            self.assertEqual(dst,target/"launcher/fsr-preflight.exe");dst.write_bytes(b"wrapper")
        def launch(cmd,cwd,env,log,timeout):
            events.append("init")
            self.assertEqual(cmd[:2],["/fake/proton","run"])
            self.assertEqual(cmd[-1],"hello")
            self.assertEqual(cwd,target/"launcher")
            self.assertEqual(env["WINEDLLOVERRIDES"],"dxgi,d3d12,d3d12core=n")
            self.assertEqual(env["STEAM_COMPAT_DATA_PATH"],str(target/"prefix"))
            self.assertNotIn("DISPLAY",env)
            return init
        def preflight(base,steam,exe,strategy,probe,e,mode):
            events.append("hello");self.assertEqual(mode,"hello");self.assertEqual(probe,target/"launcher/fsr-preflight.exe")
            return dict(passed=hello,exit=0 if hello else 5)
        def native(base,steam,exe,strategy,probe,e,args,log):
            events.append("native")
            self.assertEqual(args[0],child.win(target/"alpha-native-owner.exe"))
            self.assertEqual(args[-5:],["853","533","1280","800","bypass"])
            self.assertEqual(probe,target/"launcher/fsr-preflight.exe")
            self.assertEqual(e["STEAM_COMPAT_INSTALL_PATH"],str(target))
            return full if full is not None else (0,self.raw,0)
        with patch.object(child,"stage_probe",side_effect=stage),patch.object(child,"launch",side_effect=launch),patch.object(child,"stage_run",side_effect=preflight),patch.object(child,"full_launch",side_effect=native):
            rc=child.run_mode(self.root,self.package,"bypass",Path("/fake/steam"),Path("/fake/proton"),"direct",{"HOME":self.temp.name})
        return rc,events,(target/"stdout.log").read_bytes()
    def test_control_uses_initialized_wrapper(self):
        rc,events,raw=self.run_case()
        self.assertEqual((rc,events,raw),(0,["stage","init","hello","native"],self.raw))
    def test_outer_success_without_actual_receipt_rejected(self):
        rc,events,_=self.run_case(full=(0,b"not a child receipt",None))
        self.assertEqual(rc,-125);self.assertEqual(events.count("native"),1)
    def test_actual_child_failure_not_success(self):
        rc,_,_=self.run_case(full=(0,b"probe_child_exit=42",42));self.assertEqual(rc,42)
    def test_initialization_failure_no_native_launch(self):
        rc,events,_=self.run_case(init=-124);self.assertEqual((rc,events),(-124,["stage","init"]))
    def test_failed_hello_no_native_launch(self):
        rc,events,_=self.run_case(hello=False);self.assertEqual((rc,events),(-125,["stage","init","hello"]))
    def test_actual_timeout_not_success(self):
        rc,_,_=self.run_case(full=(25,b"probe_child_exit=24",24));self.assertEqual(rc,-124)
if __name__=="__main__":unittest.main(verbosity=2)
