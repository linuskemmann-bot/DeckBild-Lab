import tempfile,unittest,struct
from pathlib import Path
from unittest.mock import patch
from interface_catalog import scan,canonical,driver,selected_imports,assets
from native_abi import inspect_file
from test_native_abi import fixture,EXPORTS
from vulkan_capabilities import canonical as vulkan,empty,query
class CatalogTests(unittest.TestCase):
    def test_imports_named_direct_and_delay(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.exe"
            for kind in ("direct","delay"):
                p.write_bytes(fixture(kind))
                rows=inspect_file(p,lambda pe:selected_imports(pe,kind=="delay"))
                self.assertEqual(rows,[{"library":"amd_fidelityfx_loader_dx12.dll","symbols":["ffxDispatch"],"ordinal_count":0}])
    def test_full_catalog_does_not_export_paths_or_unknown_symbols(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);folder=root/"bin/x64_dx12";folder.mkdir(parents=True)
            (folder/"witcher3.exe").write_bytes(fixture("direct"))
            (folder/"amd_fidelityfx_loader_dx12.dll").write_bytes(fixture(exports=sorted(EXPORTS)))
            (folder/"other.dll").write_bytes(b"private")
            (root/"bin/shaders").mkdir()
            with patch("interface_catalog.inspect_witcher",return_value={"state":"found","targets":[{"mode":"DX12","folder":str(folder)}]}):
                r=scan(root,root)
            self.assertEqual(r["assets"],["shader_sources"])
            self.assertEqual(len(r["entry_points"]),2)
            self.assertEqual(r["entry_points"][0]["exports"],sorted(EXPORTS))
            self.assertNotIn(str(root),str(r))
            self.assertNotIn("other.dll",str(r))
            self.assertEqual(canonical(r),r)
            r["entry_points"][1]["direct"][0]["symbols"].append("arbitrary")
            with self.assertRaises(ValueError):canonical(r)
    def test_symlink_asset_not_followed(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"bin").mkdir();(root/"bin/shaders").symlink_to(root/"bin",target_is_directory=True)
            self.assertEqual(assets(root),[])
    def test_driver_supported_and_missing(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"sys/class/drm/card1/device";p.mkdir(parents=True)
            (p/"vendor").write_text("0x1002\n");(p/"mem_busy_percent").write_text("86\n");(p/"gpu_metrics").write_bytes(struct.pack("<HBB",128,2,4)+b"\0"*124)
            q=root/"sys/bus/event_source/devices/amd_df";q.mkdir(parents=True);(q/"type").write_text("9")
            r=driver(root)
            self.assertEqual(r["memory_busy_pct"],86);self.assertEqual(r["gpu_metrics_revision"],[2,4]);self.assertEqual(r["pmu_candidates"],["amd_df"])
            (p/"mem_busy_percent").write_text("999")
            self.assertIsNone(driver(root)["memory_busy_pct"])
            x=root/"sys/class/drm/card2/device";x.mkdir(parents=True);(x/"vendor").write_text("0x1002\n")
            self.assertEqual(driver(root)["amd_device"],"ambiguous")
            self.assertIsNone(driver(root)["memory_busy_pct"])
    def test_vulkan_schema(self):
        r={"status":"observed","api_version":[1,3,200],"extensions":["VK_EXT_memory_budget","VK_KHR_performance_query"],"queues":[{"graphics":True,"compute":True,"transfer":True,"count":1,"timestamp_bits":64}]}
        self.assertEqual(vulkan(r),r)
        for k,v in (("extensions",["private"]),("queues",[{"timestamp_bits":65}]),("api_version",[0,0,0])):
            with self.assertRaises(ValueError):vulkan({**r,k:v})
        with self.assertRaises(ValueError):vulkan({**empty(),"extensions":["VK_EXT_memory_budget"]})
    def test_vulkan_refuses_root(self):
        with patch("vulkan_capabilities.os.geteuid",return_value=0),patch("vulkan_capabilities.C.CDLL",side_effect=AssertionError):
            self.assertEqual(query(),empty())
    def test_report_backwards_compatible(self):
        from fixed_report import environment
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with patch("interface_catalog.inspect_witcher",return_value={"state":"not_found"}):
                result=scan(root,root)
        data={"lab_version":"0.4.35","bridge_protocol":1,"requested_profile":{"app_id":292030,"api":"unknown","scale":"stock","fg":"unknown"},"hardware":{},"interface_catalog":result,"vulkan_capabilities":empty()}
        self.assertEqual(environment(data),data)
        old={k:v for k,v in data.items() if k not in ("interface_catalog","vulkan_capabilities")};old["lab_version"]="0.4.34"
        self.assertEqual(environment(old),old)
if __name__=="__main__":unittest.main()
