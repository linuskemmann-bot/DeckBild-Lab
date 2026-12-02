import tempfile,unittest,struct
from pathlib import Path
from forwarder_abi import inspect,parity,definition,export_surface,InvalidPE
from test_native_abi import fixture
def image(names,base=17):
    d=fixture(exports=names)
    struct.pack_into("<I",d,0x400+16,base)
    return d
class ForwarderABI(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.p=Path(t.name)/"test.dll"
    def read(self,d):
        self.p.write_bytes(d);return inspect(self.p)
    def test_exact_names_ordinals_hash_and_definition(self):
        a=self.read(image(["slSetTagForFrame","D3D12CreateDevice"]))
        self.assertEqual(len(a["sha256"]),64)
        self.assertEqual(a["exports"][17]["names"],["slSetTagForFrame"])
        self.assertEqual(definition(a["exports"],{"slSetTagForFrame"},"DeckBildSemanticOriginal"),"EXPORTS\n    slSetTagForFrame @17\n    D3D12CreateDevice=DeckBildSemanticOriginal.D3D12CreateDevice @18\n")
        b=self.read(image(["slSetTagForFrame","D3D12CreateDevice"],18))
        self.assertFalse(parity(a["exports"],b["exports"]))
    def test_ordinal_only_and_alias_not_silently_removed(self):
        a=image(["one","two"])
        struct.pack_into("<H",a,0x4c0+2,0)
        d=self.read(a)["exports"]
        self.assertEqual(d[17]["names"],["one","two"])
        self.assertEqual(d[18]["names"],[])
        with self.assertRaises(InvalidPE):definition(d,{"one"},"DeckBildNativeOriginal")
    def test_forwarded_export_counted_in_surface(self):
        a=image(["one"]);struct.pack_into("<I",a,0x440,0x1300)
        a[0x500:0x50c]=b"other.one\0\0\0"
        b=self.read(a)["exports"]
        self.assertTrue(b[17]["forwarded"])
        self.assertTrue(parity(b,self.read(image(["one"]))["exports"]))
    def test_missing_intercept_and_arbitrary_sibling_rejected(self):
        a=self.read(image(["one"]))["exports"]
        with self.assertRaises(InvalidPE):definition(a,{"two"},"DeckBildNativeOriginal")
        with self.assertRaises(InvalidPE):definition(a,{"one"},"arbitrary")
if __name__=="__main__":unittest.main()
