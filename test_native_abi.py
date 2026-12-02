import tempfile,unittest,struct
from pathlib import Path
from native_abi import preflight,inspect_file,InvalidPE,LOADER,EXPORTS
def fixture(import_kind=None,exports=(),forward=False):
    data=bytearray(0x1600)
    def put(off,fmt,*v):struct.pack_into("<"+fmt,data,off,*v)
    def at(r):return r-0x1000+0x200
    data[:2]=b"MZ";put(0x3c,"I",0x80)
    data[0x80:0x84]=b"PE\0\0";put(0x84,"HHIIIHH",0x8664,1,0,0,0,240,0)
    opt=0x98;put(opt,"H",0x20b);put(opt+24,"Q",0x140000000);put(opt+60,"I",0x200);put(opt+108,"I",16)
    put(opt+240+8,"IIII",0x1400,0x1000,0x1400,0x200)
    if import_kind:
        delay=import_kind=="delay";stride=32 if delay else 20
        put(opt+112+(13 if delay else 1)*8,"II",0x1000,stride*2)
        put(at(0x1000),"8I" if delay else "5I",*((1,0x1100,0,0,0,0,0,0) if delay else (0,0,0,0x1100,0)))
        v=LOADER.encode()+b"\0";data[at(0x1100):at(0x1100)+len(v)]=v
        put(at(0x1000)+(16 if delay else 0),"I",0x1120)
        put(at(0x1120),"QQ",0x1140,0)
        data[at(0x1140)+2:at(0x1140)+14]=b"ffxDispatch\0"
    if exports:
        put(opt+112,"II",0x1200,0x200)
        put(at(0x1200)+20,"IIIII",len(exports),len(exports),0x1240,0x1280,0x12c0)
        for i,name in enumerate(exports):
            put(at(0x1240)+4*i,"I",0x1300 if forward else 0x1600+i*4)
            put(at(0x1280)+4*i,"I",0x1400+i*64);put(at(0x12c0)+2*i,"H",i)
            v=name.encode()+b"\0";data[at(0x1400)+i*64:at(0x1400)+i*64+len(v)]=v
    return data
class NativeABI(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.p=Path(t.name)
    def test_direct_and_exports(self):
        (self.p/"witcher3.exe").write_bytes(fixture("direct"))
        (self.p/LOADER).write_bytes(fixture(exports=sorted(EXPORTS)))
        self.assertEqual(preflight(self.p),{"loader_import":"direct","loader_exports":"complete","dispatch_verified":False,"imported_symbols":["ffxDispatch"],"exported_symbols":sorted(EXPORTS)})
    def test_delay_and_missing(self):
        (self.p/"witcher3.exe").write_bytes(fixture("delay"))
        self.assertEqual(preflight(self.p),{"loader_import":"delay","loader_exports":"missing","dispatch_verified":False,"imported_symbols":["ffxDispatch"],"exported_symbols":[]})
    def test_forwarded_not_direct(self):
        (self.p/LOADER).write_bytes(fixture(exports=sorted(EXPORTS),forward=True))
        self.assertEqual(preflight(self.p)["loader_exports"],"incomplete")
    def test_bad_pe_and_symlink(self):
        (self.p/"witcher3.exe").write_bytes(b"MZ")
        (self.p/LOADER).symlink_to(self.p/"witcher3.exe")
        self.assertEqual(preflight(self.p),{"loader_import":"unknown","loader_exports":"unknown","dispatch_verified":False,"imported_symbols":[],"exported_symbols":[]})
    def test_bounded_overlapping_sections(self):
        d=fixture("direct");struct.pack_into("<I",d,0x98+240+12,0);struct.pack_into("<I",d,0x98+112+8,0x100)
        (self.p/"witcher3.exe").write_bytes(d)
        with self.assertRaises(InvalidPE):inspect_file(self.p/"witcher3.exe",lambda p:p.imported_libraries())
if __name__=="__main__":unittest.main()
