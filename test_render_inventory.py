import tempfile,unittest,os
from pathlib import Path
from unittest.mock import patch
from render_inventory import parse_fdinfo,Profiler,canonical,fixed_name_map,runtime_names,static_inventory
from test_native_abi import fixture,EXPORTS
def fd(gfx=1000000000,mem=128):
    return f"drm-driver:\tamdgpu\ndrm-pdev:\t0000:03:00.0\ndrm-client-id:\t8\ndrm-engine-gfx:\t{gfx} ns\ndrm-engine-compute:\t500 ns\ndrm-resident-vram:\t{mem} MiB\ndrm-memory-vram:\t1 KiB\ndrm-memory-gtt:\t256 KiB\n".encode()
class InventoryTests(unittest.TestCase):
    def test_fdinfo_real_units_and_alias(self):
        key,d=parse_fdinfo(fd())
        self.assertEqual(d["engine_ns"]["gfx"],1000000000)
        self.assertEqual(d["memory_kib"],{"resident_vram":131072,"resident_gtt":256})
        self.assertIsNone(parse_fdinfo(fd()+b"drm-client-id: 9\n"))
        self.assertIsNone(parse_fdinfo(fd().replace(b"amdgpu",b"other")))
    def test_delta_and_no_pid_or_pci_in_receipt(self):
        p=Profiler()
        with patch("render_inventory.process_counters",side_effect=[(("pid",7),dict([parse_fdinfo(fd())])),(("pid",7),dict([parse_fdinfo(fd(1300000000))]))]),patch("render_inventory.time.monotonic_ns",side_effect=[1000000000,2000000000]):
            a=p.capture(None,b"",0);b=p.capture(None,b"",0)
        self.assertIsNone(a["drm"]["interval_ms"]);self.assertEqual(b["drm"]["interval_ms"],1000)
        self.assertEqual(b["drm"]["engine_busy_ms"]["gfx"],300)
        self.assertEqual(b["drm"]["memory_max_kib"]["resident_vram"],131072)
        self.assertNotIn("0000:03:00.0",str(b))
        canonical({"installation":"unknown","files":[],"imports":[],"runtime_samples":[a,b]})
    def test_reset_or_different_client_no_delta(self):
        p=Profiler()
        with patch("render_inventory.process_counters",side_effect=[(("1",1),dict([parse_fdinfo(fd())])),(("1",1),dict([parse_fdinfo(fd(1))])),(("1",2),dict([parse_fdinfo(fd(2))]))]),patch("render_inventory.time.monotonic_ns",side_effect=[1,1000000001,2000000001]):
            a,b,c=[p.capture(None,b"",0) for _ in range(3)]
        self.assertNotIn("gfx",b["drm"]["engine_busy_ms"]);self.assertIsNone(c["drm"]["interval_ms"])
    def test_partial_client_coverage_and_churn(self):
        p=Profiler()
        key,a=parse_fdinfo(fd())
        _,b=parse_fdinfo(fd(1300000000))
        missing={"engine_ns":{},"memory_kib":{}}
        extra=(key[0],9);new=(key[0],10)
        before={key:a,extra:missing}
        after={key:b,new:missing}
        with patch("render_inventory.process_counters",side_effect=[(("pid",7),before),(("pid",7),after)]),patch("render_inventory.time.monotonic_ns",side_effect=[1000000000,2000000000]):
            p.capture(None,b"",0);r=p.capture(None,b"",0)
        self.assertEqual(r["drm"]["engine_busy_ms"]["gfx"],300)
        self.assertEqual(r["drm"]["engine_contributors"]["gfx"],1)
        self.assertEqual(r["drm"]["clients"],2)
        canonical({"installation":"unknown","files":[],"imports":[],"runtime_samples":[r]})
    def test_known_paths_only_case_and_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"Witcher3.exe").write_bytes(b"x");(root/"secret.dll").write_bytes(b"x");(root/"dxgi.dll").symlink_to(root/"secret.dll")
            self.assertEqual(set(fixed_name_map(root)),{"witcher3.exe"})
            (root/"witcher3.exe").write_bytes(b"x")
            self.assertNotIn("witcher3.exe",fixed_name_map(root))
    def test_runtime_only_allowlisted_names(self):
        raw=b"1000-2000 r-xp 0 00:01 2 /home/deck/private/libvulkan_radeon.so\n2000-3000 r-xp 0 00:01 3 /tmp/secret.dll\n"
        self.assertEqual(runtime_names(raw),["libvulkan_radeon.so"])
    def test_inventory_rejects_privacy_and_false_metrics(self):
        p={"installation":"unknown","files":[],"imports":[],"runtime_samples":[]}
        self.assertEqual(canonical(p),p)
        with self.assertRaises(ValueError):canonical({**p,"path":"/home/deck"})
        with self.assertRaises(ValueError):canonical({**p,"files":["secret.dll"]})
    def test_static_real_pe_import(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"witcher3.exe").write_bytes(fixture("direct"))
            with patch("render_inventory.inspect_witcher",return_value={"state":"found","targets":[{"mode":"DX12","folder":str(root)}]}):
                r=static_inventory(root)
            self.assertEqual(r["files"],["witcher3.exe"])
            self.assertEqual(r["imports"][0]["direct"],["amd_fidelityfx_loader_dx12.dll"])
            canonical({**r,"runtime_samples":[]})
if __name__=="__main__":unittest.main()
