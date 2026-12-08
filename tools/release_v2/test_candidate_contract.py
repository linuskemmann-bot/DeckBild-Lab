"""Exercise the actual candidate package's source and immutable routing."""
import hashlib,sys,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
PACKAGE=Path(sys.argv.pop(1)).resolve()
class Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        with zipfile.ZipFile(PACKAGE) as z:z.extractall(cls.tmp.name)
        sys.path.insert(0,str(Path(cls.tmp.name)/"DeckBild Lab"))
        import native_alpha_next_review as r,native_alpha_next_receipt as receipt,native_alpha_next_fetch as fetch,native_alpha_candidate_contract as c
        cls.r=r;cls.receipt=receipt;cls.fetch=fetch;cls.c=c
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def test_existing_order(self):
        self.assertEqual(self.r.ORDER,("pack_stem","tile","profile"))
        self.assertEqual(self.receipt.ORDER,self.r.ORDER)
        self.assertNotIn(self.c.ID,self.r.ORDER)
    def test_pins_match(self):
        for k,s in self.r.VARIANTS.items():
            ref,blob,size,h,path=self.fetch._PINS[s["fetch_key"]]
            self.assertEqual((size,h,path.rsplit("/",1)[1]),(s["size"],s["sha256"],s["file"]))
            self.assertEqual(self.receipt.PINS[k],h)
    def test_stage_dispatch(self):
        for k,s in self.r.VARIANTS.items():
            self.assertEqual(s["stage"].__name__,{"pack_stem":"stage_current_pack_stem","tile":"stage_current_tile","profile":"stage_current_profile"}[k])
    def test_scope(self):
        q=self.c.contract()
        for k in ("device_handoff_verified","runtime_approved","physical_game_approved","publication_authorized"):self.assertIs(q[k],False)
        self.assertTrue(q["review_only"])
    def test_unknown_candidate(self):
        with self.assertRaises(ValueError):self.c.stage_bound_candidate("unreviewed",None,None,None,None)
    def test_actual_fixed_slot(self):
        with tempfile.TemporaryDirectory() as name:
            d=Path(name);ref=d/"ref";f=ref/"fixture";f.mkdir(parents=True)
            data={"dxgi.dll":b"old","alpha-native-owner.exe":b"caller","shared.ini":b"same"}
            for n,b in data.items():(f/n).write_bytes(b)
            expected={n:hashlib.sha256(b).hexdigest() for n,b in data.items()}
            dll=d/"candidate.dll";dll.write_bytes(b"new")
            pin=hashlib.sha256(b"new").hexdigest()
            self.c._stage_raw(ref,d/"target",dll,expected,pin,3)
            self.assertEqual((d/"target/fixture/dxgi.dll").read_bytes(),b"new")
            self.assertEqual((f/"dxgi.dll").read_bytes(),b"old")
            self.assertEqual((d/"target/fixture/shared.ini").read_bytes(),b"same")
            with self.assertRaises(ValueError):self.c._stage_raw(ref,d/"bad",dll,expected,"a"*64,3)
            self.assertFalse((d/"bad").exists())
            with self.assertRaises(ValueError):self.c._stage_raw(ref,d/"target",dll,expected,pin,3)
    def test_candidate_pin(self):
        self.assertEqual(self.c.contract()["dll_sha256"],"dd41e84837bb79bd691181ab495c2d8328b1a50891cc8b11c8d1643b5f608b8a")
        self.assertEqual(self.c.contract()["reference_dll_sha256"],self.r.CURRENT["candidate_dll_sha256"])
if __name__=="__main__":unittest.main()
