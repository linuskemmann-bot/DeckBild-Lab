"""Synthetic PE and proc fixtures only. No game files or loaded graphics code."""
import os,struct,tempfile,unittest,shutil
from pathlib import Path
from unittest.mock import patch
from qualified_ffx_producer import QualifiedFFXProducer,NAMES,LOADER,ORIGINAL,PROVIDER,digest,Conflict
from native_session_host import MARKER
from native_abi import EXPORTS,InvalidPE
from qualify_ffx_forwarder import qualify,build_definition
from test_native_abi import fixture
from test_native_dispatch_receipt import row,line,RUN
def binary(extra=0,base=1,names=sorted(EXPORTS)):
    b=fixture(exports=names)
    struct.pack_into("<I",b,0x400+16,base);b[-1]=extra;return b
class QualifiedTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);self.folder=self.root/"game";self.folder.mkdir()
        self.proc=self.root/"proc";self.proc.mkdir();self.p=self.proc/"123";self.p.mkdir()
        for name,data in (("witcher3.exe",fixture("direct")),(LOADER,binary(1)),(ORIGINAL,binary()),(PROVIDER,binary(2))):
            (self.folder/name).write_bytes(data)
        self.hashes={n:digest(self.folder/n,os.geteuid())[0] for n in NAMES}
        self.p.joinpath("comm").write_bytes(b"witcher3.exe\n")
        self.p.joinpath("cmdline").write_bytes(b"witcher3.exe\0")
        self.start(42);self.maps()
        info={"state":"found","targets":[{"mode":"DX12","folder":str(self.folder)}]}
        for module in ("qualified_ffx_producer","native_route"):
            m=patch(module+".inspect_witcher",return_value=info);m.start();self.addCleanup(m.stop)
        self.authorized=True
        self.host=QualifiedFFXProducer(self.root,self.folder,self.hashes,lambda:self.authorized,self.proc)
        self.selection={"app_id":292030,"scale":"stock","api":"unknown","fg":"unknown"}
    def start(self,n):
        self.p.joinpath("stat").write_text("123 (witcher3.exe) S "+"0 "*18+str(n)+" 0\n")
    def maps(self,exclude=None):
        rows=[]
        for i,n in enumerate(NAMES):
            if n==exclude:continue
            s=(self.folder/n).stat()
            rows.append(f"{0x1000+i*0x1000:x}-{0x2000+i*0x1000:x} r-xp 0 {os.major(s.st_dev):x}:{os.minor(s.st_dev):x} {s.st_ino} /proton/alias/{n}\n")
        self.p.joinpath("maps").write_text("".join(rows))
    def test_exact_abi_and_runtime_then_frozen_report(self):
        self.assertIn("ffxDispatch @",build_definition(self.folder/ORIGINAL))
        q=qualify(self.folder/ORIGINAL,self.folder/LOADER)
        self.assertTrue(q["names_ordinals_equal"]);self.assertFalse(q["game_qualified"])
        lease=self.host.begin(RUN,self.selection);self.assertIsNotNone(lease)
        (self.folder/lease.filename).write_bytes(line(row()))
        result=self.host.freeze(lease)
        self.assertEqual(result["ffx"],[row()]);self.assertFalse((self.folder/MARKER).exists())
        self.host.close(lease)
    def test_missing_original_mapping_denied(self):
        self.maps(ORIGINAL)
        self.assertIsNone(self.host.begin(RUN,self.selection))
        self.assertFalse((self.folder/MARKER).exists())
    def test_explicit_authorization_and_profile(self):
        self.authorized=False
        self.assertIsNone(self.host.begin(RUN,self.selection))
        self.authorized=True
        self.assertIsNone(self.host.begin(RUN,{**self.selection,"scale":"fsr3"}))
    def test_wrong_digest_or_ordinal_denied(self):
        (self.folder/LOADER).write_bytes(binary(9))
        self.assertIsNone(self.host.begin(RUN,self.selection))
        (self.folder/LOADER).write_bytes(binary(9,base=2))
        with self.assertRaises(InvalidPE):qualify(self.folder/ORIGINAL,self.folder/LOADER)
    def test_pid_reuse_revokes_without_reporting(self):
        lease=self.host.begin(RUN,self.selection);self.assertIsNotNone(lease)
        (self.folder/lease.filename).write_bytes(line(row()))
        self.start(43)
        with self.assertRaises(Conflict):self.host.freeze(lease)
        self.assertFalse((self.folder/MARKER).exists());self.host.close(lease)
    def test_game_exit_keeps_complete_report(self):
        lease=self.host.begin(RUN,self.selection);self.assertIsNotNone(lease)
        (self.folder/lease.filename).write_bytes(line(row()))
        shutil.rmtree(self.p)
        self.assertEqual(self.host.freeze(lease)["ffx"],[row()])
        self.host.close(lease)
if __name__=="__main__":unittest.main()
