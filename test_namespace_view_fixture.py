import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import namespace_view_fixture as v
class NamespaceViewTests(unittest.TestCase):
    def test_stage_has_exact_candidate_and_original_without_host_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            game,view=v.build_fixture(Path(tmp))
            self.assertEqual((game/v.ORIGINAL).read_bytes(),v.ORIGINAL_BYTES)
            self.assertFalse((game/v.BACKUP).exists())
            self.assertEqual(v.snapshot(view),v.expected_view())
            cmd=v.command("/usr/bin/bwrap",game,view)
            self.assertEqual(cmd[cmd.index("--bind")+1:cmd.index("--bind")+3],[str(view),str(game)])
            self.assertIn("--die-with-parent",cmd)
            self.assertIn("--ro-bind",cmd)
    def test_unavailable_never_claims_verified(self):
        with patch.object(v.shutil,"which",return_value=None):
            r=v.probe()
        self.assertEqual(r["status"],"blocked")
        self.assertFalse(r["view_identity_verified"])
        self.assertFalse(r["runtime_approved"])
    def test_simulated_private_view_preserves_original(self):
        def run(cmd,**kw):
            view=Path(cmd[cmd.index("--bind")+1])
            (view/v.MARKER).write_bytes(b"fixture")
            return SimpleNamespace(returncode=0,stdout=json.dumps(v.expected_view()).encode())
        with patch.object(v.shutil,"which",return_value="/usr/bin/bwrap"),patch.object(v.os,"geteuid",return_value=1000),patch.object(v.subprocess,"run",side_effect=run):
            r=v.probe()
        self.assertEqual(r["status"],"passed")
        self.assertTrue(r["host_unchanged"])
        self.assertFalse(r["actual_game_route"])
        self.assertFalse(r["installation_authorized"])
    def test_wrong_view_never_passes(self):
        with patch.object(v.shutil,"which",return_value="/usr/bin/bwrap"),patch.object(v.os,"geteuid",return_value=1000),patch.object(v.subprocess,"run",return_value=SimpleNamespace(returncode=0,stdout=b"{}")):
            r=v.probe()
        self.assertEqual(r["status"],"failed")
    def test_host_mutation_is_failure(self):
        def run(cmd,**kw):
            game=Path(cmd[cmd.index("--bind")+2])
            (game/v.ORIGINAL).write_bytes(b"changed")
            return SimpleNamespace(returncode=0,stdout=json.dumps(v.expected_view()).encode())
        with patch.object(v.shutil,"which",return_value="/usr/bin/bwrap"),patch.object(v.os,"geteuid",return_value=1000),patch.object(v.subprocess,"run",side_effect=run):
            r=v.probe()
        self.assertEqual(r["reason"],"host_changed")
