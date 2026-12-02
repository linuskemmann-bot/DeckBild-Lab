import hashlib,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from fsr_graphics_env import graphics_env,prefix_dlls,canonical_graphics,session_env
from fsr_preflight import parse,canonical_preflight
from fsr_launch_matrix import canonical_matrix
class GraphicsTests(unittest.TestCase):
    def test_native_overrides_and_allowlist(self):
        with patch("fsr_graphics_env.session_env",return_value={"DISPLAY":":1","WAYLAND_DISPLAY":"wayland-0"}):
            e,g=graphics_env({"HOME":"/home/deck","DISPLAY":":9","WINEDLLOVERRIDES":"dxgi=b"},Path("/steam"),Path("/home/deck"),1000)
        self.assertEqual(e["DISPLAY"],":1")
        self.assertEqual(e["WINEDLLOVERRIDES"],"dxgi,d3d12,d3d12core=n")
        self.assertEqual(g,dict(display=True,wayland=True,xauthority=False,native_only=True))
        self.assertEqual(canonical_graphics(dict(g,secret="/home/deck/private")),g)
        with self.assertRaises(ValueError):canonical_graphics({"display":":1"})
    def test_no_session_no_guess(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);self.assertEqual(session_env(p,p,os.geteuid(),p,proc=p),{})
    def test_prefix_native_hash(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);proton=p/"proton";prefix=p/"prefix"
            native=p/"files/lib/wine/dxvk/x86_64-windows/dxgi.dll";native.parent.mkdir(parents=True)
            native.write_bytes(b"native")
            dst=prefix/"pfx/drive_c/windows/system32/dxgi.dll";dst.parent.mkdir(parents=True)
            dst.write_bytes(b"builtin")
            self.assertFalse(prefix_dlls(prefix,proton)["dxgi_match"])
            dst.write_bytes(b"native")
            self.assertTrue(prefix_dlls(prefix,proton)["dxgi_match"])
            self.assertFalse(prefix_dlls(prefix,proton)["d3d12_match"])
    def test_vulkan_diagnostic_never_passes_dxgi_failure(self):
        raw=b"probe_entered=1\nprobe_vk_loaded=1\nprobe_vk_instance_rc=0\nprobe_vk_enum_rc=0\nprobe_vk_devices=1\nprobe_vk_amd=1 probe_vk_device=5173\nprobe_dxgi_loaded=1 probe_d3d12_loaded=1\nprobe_factory_hr=2289696772\nprobe_factory2_hr=0\nprobe_default_device_hr=0\n"
        row=parse("d3d12",5,raw)
        self.assertFalse(row["passed"]);self.assertEqual(row["markers"]["vk_device"],5173)
        self.assertEqual(row["markers"]["factory_hr"],2289696772)
        self.assertEqual(row["markers"]["default_device_hr"],0)
        hello=parse("hello",0,b"probe_entered=1\nprobe_hello=1\n");hello["receipt"]=True
        row["receipt"]=True
        q=canonical_matrix([dict(proton="ge_10_32",strategy="direct",init_exit=0,stages=[hello,row],graphics={"display":True,"native_only":True,"dxgi_match":False,"secret":"no"})])
        self.assertEqual(q[0]["graphics"],dict(display=True,native_only=True,dxgi_match=False))
        self.assertEqual(q[0]["stages"][1]["markers"]["vk_device"],5173)
