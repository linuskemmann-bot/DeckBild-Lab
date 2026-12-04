import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import private_proton_fixture as p
class PrivateProtonTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);self.trial=self.root/"trial";self.trial.mkdir()
        self.visible=self.trial/"direct";self.visible.mkdir()
        self.backing=self.trial/"forwarded";self.backing.mkdir()
        self.runtime=self.root/"runtime";self.runtime.mkdir()
    def test_only_private_sibling_mounts(self):
        with patch.object(p,"server_socket_mount",return_value=["--bind","/private/runtime","/run/user/1000"]), patch.object(p,"render_nodes",return_value=[Path("/dev/dri/renderD128")]):
            a=p.layout("/usr/bin/bwrap",self.runtime,self.visible,self.backing)
        self.assertIn("--unshare-pid",a);self.assertIn("--unshare-net",a)
        self.assertIn("--ro-bind",a);self.assertIn("--dev-bind",a)
        self.assertEqual(a[-6:],["--bind",str(self.backing),str(self.visible),"--chdir",str(self.runtime),"--"])
    def test_foreign_mount_targets_rejected(self):
        with self.assertRaises(p.Blocked):p.layout("/usr/bin/bwrap",self.runtime,self.visible,self.root)
        with self.assertRaises(p.Blocked):p.layout("/usr/bin/bwrap",self.runtime,self.backing,self.visible)
    def test_snapshot_detects_content_change(self):
        f=self.visible/"original.dll";f.write_bytes(b"original")
        a=p.file_set(self.visible);f.write_bytes(b"changed")
        self.assertNotEqual(a,p.file_set(self.visible))
        (self.visible/"link").symlink_to(f)
        with self.assertRaises(ValueError):p.file_set(self.visible)
    def test_active_game_never_launches(self):
        with patch.object(p,"trusted_bwrap") as b:
            with self.assertRaises(p.Blocked):
                p.qualify(None,None,None,None,None,None,lambda:False)
            b.assert_not_called()
    def test_nested_runtime_blocks_before_trial(self):
        with patch.object(p.os,"geteuid",return_value=1000),patch.object(p,"trusted_bwrap",return_value="/usr/bin/bwrap"),patch.object(Path,"is_dir",return_value=True),patch.object(p,"trial") as t:
            with self.assertRaises(p.Blocked):
                p.qualify(None,None,None,None,(None,None,None,"runtime",None,{}),None,lambda:True)
            t.assert_not_called()

    def test_bounded_launch_diagnosis(self):
        for raw,expected in ((b"bwrap: Creating new namespace failed: Operation not permitted","namespace_denied"),
            (b"OSError: [Errno 30] Read-only file system: /private/path","readonly_path"),
            (b"wineserver: mkdir /run/user/1000/wine","wine_runtime"),
            (b"Traceback (most recent call last):","proton_exception"),
            (b"unknown /private/path","unknown")):
            self.assertEqual(p.classify_start(raw),expected)
        with patch.object(p,"sample",return_value=b"bwrap: mount failed"):
            e=p.start_failure("direct","namespace_start",1,Path("/unused"))
        self.assertEqual(e.diagnostic["outer_exit"],1)
        self.assertEqual(e.category,"mount_failed")
