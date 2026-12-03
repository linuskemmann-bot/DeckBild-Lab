import tempfile,unittest,os,struct,hashlib
from pathlib import Path
from unittest.mock import patch
from observer_preflight import scan,canonical,empty,SDK_ORDINALS,LOADER,PROVIDER
from test_native_abi import fixture
class ObserverPreflight(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);self.folder=self.root/"game";self.folder.mkdir()
        b=fixture(exports=list(SDK_ORDINALS));struct.pack_into("<I",b,0x400+16,1)
        (self.folder/LOADER).write_bytes(b);(self.folder/PROVIDER).write_bytes(b"provider fixture")
        p=patch("observer_preflight.inspect_witcher",return_value={"state":"found","targets":[{"mode":"DX12","folder":str(self.folder)}]})
        p.start();self.addCleanup(p.stop)
    def scan(self):return scan(self.root,os.geteuid())
    def test_exact_ordinal_but_unknown_binary(self):
        d=self.scan();self.assertEqual(d["ordinals"],SDK_ORDINALS)
        self.assertTrue(d["abi_match"]);self.assertFalse(d["sdk_exact"]);self.assertFalse(d["game_qualified"])
        self.assertNotIn(str(self.root),str(d))
    def test_sdk_exact_never_game_qualified(self):
        with patch("observer_preflight.SDK_LOADER",hashlib.sha256((self.folder/LOADER).read_bytes()).hexdigest()),patch("observer_preflight.SDK_PROVIDER",hashlib.sha256((self.folder/PROVIDER).read_bytes()).hexdigest()):
            d=self.scan();self.assertTrue(d["sdk_exact"]);self.assertFalse(d["game_qualified"])
    def test_wrong_ordinal_surface(self):
        p=self.folder/LOADER;b=bytearray(p.read_bytes());struct.pack_into("<I",b,0x400+16,17);p.write_bytes(b)
        d=self.scan();self.assertEqual(d["export_status"],"exact_five");self.assertFalse(d["abi_match"])
    def test_malformed_and_symlink(self):
        p=self.folder/LOADER;p.write_bytes(b"MZ")
        d=self.scan();self.assertEqual(d["export_status"],"unavailable");self.assertEqual(d["loader"]["status"],"read")
        p.unlink();p.symlink_to(self.folder/PROVIDER)
        d=self.scan();self.assertEqual(d["loader"]["status"],"unavailable")
    def test_missing_and_no_install(self):
        (self.folder/PROVIDER).unlink();self.assertEqual(self.scan()["upscaler"]["status"],"missing")
        with patch("observer_preflight.inspect_witcher",return_value={"state":"ambiguous","targets":[]}):self.assertEqual(self.scan(),empty())
    def test_no_fabricated_match_or_paths(self):
        d=self.scan()
        for change in ({"sdk_exact":True},{"game_qualified":True},{"path":str(self.root)},{"ordinals":{"unknown":1}}):
            with self.assertRaises(ValueError):canonical({**d,**change})
    def test_report_versions(self):
        from fixed_report import environment
        d={"lab_version":"0.4.37","bridge_protocol":1,"requested_profile":{"app_id":292030,"api":"unknown","scale":"stock","fg":"unknown"},"hardware":{},"observer_preflight":self.scan()}
        self.assertEqual(environment(d),d)
        old={k:v for k,v in d.items() if k!="observer_preflight"};old["lab_version"]="0.4.36"
        self.assertEqual(environment(old),old)
if __name__=="__main__":unittest.main()
