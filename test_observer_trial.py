"""Trial orchestration regressions on temporary files only."""
import os,tempfile,unittest,shutil
from pathlib import Path
from unittest.mock import patch
from observer_trial import preflight,status,install,restore,producer,CANDIDATE_SCHEMA,EXE,PROVIDER
from native_loader_transaction import ORIGINAL,BACKUP,JOURNAL,Conflict
from qualified_ffx_producer import digest
from test_qualified_ffx_producer import binary
from test_native_abi import fixture
class TrialTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);self.game=self.root/"game";self.game.mkdir()
        self.proc=self.root/"proc";self.proc.mkdir()
        self.candidate=self.root/"candidate.dll"
        self.candidate.write_bytes(binary(1))
        (self.game/ORIGINAL).write_bytes(binary())
        (self.game/PROVIDER).write_bytes(binary(2))
        (self.game/EXE).write_bytes(fixture("direct"))
        self.info={"state":"found","targets":[{"mode":"DX12","folder":str(self.game),"proxies":[],"addon_present":False}]}
        for m in ("observer_trial","qualified_ffx_producer","native_route"):
            p=patch(m+".inspect_witcher",return_value=self.info);p.start();self.addCleanup(p.stop)
        self.manifest={"schema":CANDIDATE_SCHEMA,"qualification_run":47065504504,
            "original_sha256":self.sha(self.game/ORIGINAL),"provider_sha256":self.sha(self.game/PROVIDER),
            "candidate_sha256":self.sha(self.candidate)}
        self.auth=True;self.exclusive=True
    def sha(self,p):return digest(p,os.geteuid())[0]
    def plan(self):return preflight(self.root,self.candidate,self.manifest)
    def install(self,plan):return install(plan,self.manifest,lambda:self.auth,lambda:self.exclusive,self.proc)
    def restore(self,plan):return restore(plan,lambda:self.exclusive,self.proc)
    def test_read_only_preflight_and_reversible_roundtrip(self):
        before={p.name:p.read_bytes() for p in self.game.iterdir()}
        p=self.plan();self.assertEqual(status(p),{"abi_equal":True,"sdk_exact":True,"game_qualified":False,"physical_test_needed":True})
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.game.iterdir()})
        self.assertEqual(self.install(p),"installed")
        self.assertEqual(self.sha(self.game/ORIGINAL),p.candidate_sha)
        self.assertEqual(self.sha(self.game/BACKUP),p.loader_sha)
        self.assertIsNotNone(producer(p,lambda:self.auth,self.proc))
        self.auth=False
        self.assertEqual(self.restore(p),"restored")
        self.assertEqual({n:(self.game/n).read_bytes() for n in before},before)
        self.assertFalse((self.game/JOURNAL).exists())
        self.assertFalse((self.game/BACKUP).exists())
    def test_abi_equal_unknown_provider_not_installable(self):
        (self.game/PROVIDER).write_bytes(binary(3))
        p=self.plan();self.assertFalse(p.sdk_exact)
        with self.assertRaises(Conflict):self.install(p)
        self.assertFalse((self.game/BACKUP).exists())
    def test_requires_explicit_owner_lease_and_authorization(self):
        p=self.plan()
        self.auth=False
        with self.assertRaises(Conflict):self.install(p)
        self.auth=True;self.exclusive=False
        with self.assertRaises(Conflict):self.install(p)
        self.assertFalse((self.game/JOURNAL).exists())
    def test_changed_game_or_candidate_refused(self):
        p=self.plan()
        (self.game/EXE).write_bytes(fixture("delay"))
        with self.assertRaises(Conflict):self.install(p)
        self.candidate.write_bytes(binary(9))
        with self.assertRaises(Conflict):self.plan()
    def test_existing_mod_or_marker_refused(self):
        self.info["targets"][0]["proxies"]=["dxgi.dll"]
        with self.assertRaises(Conflict):self.plan()
        self.info["targets"][0]["proxies"]=[]
        (self.game/".deckbild-native-session").write_bytes(b"foreign")
        with self.assertRaises(Conflict):self.plan()
    def test_restore_refuses_live_or_ambiguous_runtime(self):
        p=self.plan();self.install(p)
        for state in ("mapped_game","ambiguous","unavailable"):
            with patch("observer_trial.probe",return_value={"state":state}):
                with self.assertRaises(Conflict):self.restore(p)
        self.assertEqual(self.sha(self.game/ORIGINAL),p.candidate_sha)
        self.restore(p)
if __name__=="__main__":unittest.main()
