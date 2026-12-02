import unittest
from pathlib import Path
from native_route import parse_maps,process_candidate,MAX_MAP
from fixed_report import environment
class NativeRouteTests(unittest.TestCase):
    def setUp(self):
        self.folder=Path("/fake/steamapps/common/Witcher 3/bin/x64_dx12")
        self.targets=[("DX12",self.folder)]
    def maps(self,*paths):
        return "".join("7f000-7f100 r-xp 00000000 00:01 1 "+str(p)+"\n" for p in paths).encode()
    def test_native_mapped_library_only(self):
        result=parse_maps(self.maps(self.folder/"witcher3.exe",self.folder/"ffx_fsr2_api_dx12_x64.dll",Path("/another/OptiScaler.dll")),self.targets)
        self.assertEqual(result,{"state":"mapped_game","api":"dx12","modules":["fsr2_dx12"]})
        self.assertNotIn("/fake",str(result))
    def test_split_loader_and_proton_comm(self):
        self.assertTrue(process_candidate(b"Main Thread\n",b"Z:\\home\\deck\\Witcher 3\\bin\\x64_dx12\\witcher3.exe\0"))
        self.assertFalse(process_candidate(b"wine64",b"/tmp/witcher3.exe.backup\0"))
        result=parse_maps(self.maps(self.folder/"witcher3.exe",self.folder/"amd_fidelityfx_loader_dx12.dll",self.folder/"amd_fidelityfx_upscaler_dx12.dll"),self.targets)
        self.assertEqual(result["modules"],["ffx_loader_dx12","ffx_upscaler_dx12"])
    def test_no_shared_library_does_not_infer_fsr(self):
        self.assertEqual(parse_maps(self.maps(self.folder/"witcher3.exe"),self.targets)["modules"],[])
    def test_foreign_process_rejected(self):
        self.assertIsNone(parse_maps(self.maps(Path("/another/witcher3.exe"),self.folder/"ffx_fsr2_api_dx12_x64.dll"),self.targets))
        self.assertIsNone(parse_maps(b"x"*(MAX_MAP+1),self.targets))
    def test_proton_mount_alias_matches_inode(self):
        names=(self.folder/"witcher3.exe",self.folder/"amd_fidelityfx_loader_dx12.dll")
        raw=b"1000-2000 r-xp 00000000 00:01 123 /run/host/game/witcher3.exe\n2000-3000 r-xp 00000000 00:01 124 /run/host/game/amd_fidelityfx_loader_dx12.dll\n"
        self.assertEqual(parse_maps(raw,self.targets,{names[0]:(0,1,123),names[1]:(0,1,124)}),{"state":"mapped_game","api":"dx12","modules":["ffx_loader_dx12"]})
        self.assertIsNone(parse_maps(raw,self.targets,{names[0]:(0,1,999)}))
    def test_receipt_rejects_raw_paths(self):
        data={"lab_version":"0.4.31","bridge_protocol":1,"requested_profile":{"app_id":292030,"api":"unknown","scale":"stock","fg":"unknown"},"hardware":{},"native_route":{"state":"mapped_game","api":"dx12","modules":["fsr2_dx12"]}}
        self.assertEqual(environment(data),data)
        data["native_abi"]={"loader_import":"direct","loader_exports":"incomplete","dispatch_verified":False,"imported_symbols":["ffxDispatch"],"exported_symbols":["ffxDispatch"]}
        self.assertEqual(environment(data),data)
        data["native_abi"]["dispatch_verified"]=True
        with self.assertRaises(ValueError):environment(data)
        data["native_abi"]["dispatch_verified"]=False
        data["native_route"]["modules"]=["/private/path.dll"]
        with self.assertRaises(ValueError):environment(data)
if __name__=="__main__":unittest.main()
