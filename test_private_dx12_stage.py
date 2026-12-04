import hashlib,os,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import private_dx12_stage as s
def sha(data):return hashlib.sha256(data).hexdigest()
class StageTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.game=self.root/"game";self.game.mkdir(mode=0o700)
        self.scratch=self.root/"scratch";self.scratch.mkdir(mode=0o700)
        self.candidate=self.root/"candidate.dll";self.candidate.write_bytes(b"proxy")
        self.files={s.EXE:b"exe",s.ORIGINAL:b"loader",s.PROVIDER:b"provider","resource.bin":b"resource"}
        for n,b in self.files.items():(self.game/n).write_bytes(b)
        (self.game/"sub").mkdir();(self.game/"sub"/"config").write_bytes(b"configuration")
        self.plan=SimpleNamespace(folder=self.game,candidate=self.candidate,exe_sha=sha(b"exe"),
            loader_sha=sha(b"loader"),provider_sha=sha(b"provider"),candidate_sha=sha(b"proxy"))
        self.ev=dict(status="matched",isolated_device_parity=True,runtime_approved=False,
                     installation_authorized=False,exe_sha256=self.plan.exe_sha,report_sha256="a"*64)
    def contents(self):
        return {str(p.relative_to(self.game)):p.read_bytes() for p in self.game.rglob("*") if p.is_file()}
    def test_exact_private_copy_and_cleanup(self):
        before=self.contents()
        with s.stage(self.plan,self.scratch,self.ev) as view:
            self.assertEqual((view/s.BACKUP).read_bytes(),b"loader")
            self.assertEqual((view/s.ORIGINAL).read_bytes(),b"proxy")
            self.assertEqual((view/"sub"/"config").read_bytes(),b"configuration")
            self.assertNotEqual((view/s.BACKUP).stat().st_ino,(self.game/s.ORIGINAL).stat().st_ino)
            (view/"resource.bin").write_bytes(b"private change")
            self.assertEqual(self.contents(),before)
        self.assertFalse(view.exists())
        self.assertFalse(list(self.scratch.iterdir()))
    def test_wrong_hash_and_evidence_block(self):
        for attr in ("exe_sha","loader_sha","provider_sha","candidate_sha"):
            old=getattr(self.plan,attr);setattr(self.plan,attr,"b"*64)
            with self.assertRaises(s.StageConflict):
                with s.stage(self.plan,self.scratch,self.ev):self.fail("staged")
            setattr(self.plan,attr,old)
        with self.assertRaises(s.StageConflict):
            with s.stage(self.plan,self.scratch,dict(self.ev,runtime_approved=True)):pass
        self.assertFalse(list(self.scratch.iterdir()))
    def test_symlinks_hardlinks_and_existing_transaction_block(self):
        for name,make in (("link",lambda p:p.symlink_to(self.candidate)),
                          ("hard",lambda p:os.link(self.candidate,p)),
                          (s.JOURNAL,lambda p:p.write_text("{}"))):
            p=self.game/name;make(p)
            with self.assertRaises(s.StageConflict):
                with s.stage(self.plan,self.scratch,self.ev):pass
            p.unlink()
        self.assertFalse(list(self.scratch.iterdir()))
    def test_case_collision_and_size_limit(self):
        p=self.game/"RESOURCE.BIN";p.write_bytes(b"x")
        with self.assertRaises(s.StageConflict):
            with s.stage(self.plan,self.scratch,self.ev):pass
        p.unlink()
        with patch.object(s,"MAX_BYTES",4):
            with self.assertRaises(s.StageConflict):
                with s.stage(self.plan,self.scratch,self.ev):pass
    def test_source_change_after_copy_blocks(self):
        original=s.inventory
        def changing(fd,dest=None):
            rows=original(fd,dest)
            if dest is not None:(self.game/"resource.bin").write_bytes(b"steam update")
            return rows
        with patch.object(s,"inventory",side_effect=changing):
            with self.assertRaises(s.StageConflict):
                with s.stage(self.plan,self.scratch,self.ev):pass
        self.assertEqual((self.game/"resource.bin").read_bytes(),b"steam update")
        self.assertFalse(list(self.scratch.iterdir()))
