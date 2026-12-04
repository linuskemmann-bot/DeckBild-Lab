import os,tempfile,unittest
from pathlib import Path
from private_runtime_identity import capture,still_owned
from qualified_ffx_producer import NAMES,digest

class PrivateIdentityTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        self.view=root/"view";self.view.mkdir()
        self.visible=root/"game";self.visible.mkdir()
        self.proc=root/"proc";self.p=self.proc/"123";self.p.mkdir(parents=True)
        (self.p/"ns").mkdir();(self.p/"ns"/"mnt").symlink_to("mnt:[200]")
        self.root=self.p/"root";self.root.mkdir()
        target=self.root/self.visible.relative_to("/")
        target.parent.mkdir(parents=True);target.symlink_to(self.view,target_is_directory=True)
        self.target=target
        for i,n in enumerate(NAMES):(self.view/n).write_bytes(bytes([i+1])*32)
        self.hashes={n:digest(self.view/n,os.geteuid())[0] for n in NAMES}
        self.start(42);self.maps()
    def start(self,n):
        (self.p/"stat").write_text("123 (witcher3.exe) S "+"0 "*18+str(n)+" 0\n")
    def maps(self,exclude=None):
        rows=[]
        for i,n in enumerate(NAMES):
            if n==exclude:continue
            s=(self.view/n).stat()
            rows.append(f"{0x1000+i*0x1000:x}-{0x2000+i*0x1000:x} r-xp 0 {os.major(s.st_dev):x}:{os.minor(s.st_dev):x} {s.st_ino} /alias/{n}\n")
        (self.p/"maps").write_text("".join(rows))
    def capture(self):
        return capture(123,self.view,self.visible,self.hashes,self.proc,"mnt:[100]")
    def owned(self,i):
        return still_owned(i,self.view,self.visible,self.hashes,self.proc,"mnt:[100]")
    def test_exact_view_maps_and_process_identity(self):
        i=self.capture();self.assertIsNotNone(i);self.assertTrue(self.owned(i))
        self.start(43);self.assertFalse(self.owned(i))
    def test_host_namespace_is_not_private(self):
        p=self.p/"ns"/"mnt";p.unlink();p.symlink_to("mnt:[100]")
        self.assertIsNone(self.capture())
    def test_missing_mapping_rejected(self):
        for n in NAMES:
            self.maps(n);self.assertIsNone(self.capture())
    def test_wrong_namespace_visible_tree_rejected(self):
        self.target.unlink();self.target.symlink_to(self.visible,target_is_directory=True)
        for n in NAMES:(self.visible/n).write_bytes((self.view/n).read_bytes())
        self.assertIsNone(self.capture())
    def test_changed_binary_or_missing_proc_root_rejected(self):
        i=self.capture();self.assertIsNotNone(i)
        (self.view/NAMES[0]).write_bytes(b"changed")
        self.assertFalse(self.owned(i))
        self.target.unlink();self.assertIsNone(self.capture())
