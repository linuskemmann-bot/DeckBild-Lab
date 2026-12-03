"""Check isolated parity failures without launching a game or real graphics code."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from game_provider_trial import trial, deck_trial, LOADER, PROVIDER, RUN
from test_native_dispatch_receipt import row, line
from test_qualified_ffx_producer import binary


class GameProviderTrialTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.game = self.root / "game"
        self.game.mkdir()
        self.candidate = self.root / "candidate.dll"
        self.fixture = self.root / "fixture.exe"
        self.shader = self.root / "shader.hlsl"
        for path, data in ((self.game / LOADER, binary()),
                           (self.game / PROVIDER, binary(2)),
                           (self.candidate, binary(3))):
            path.write_bytes(data)
        self.hashes = {name: hashlib.sha256(path.read_bytes()).hexdigest()
                       for name, path in ((LOADER, self.game / LOADER),
                                          (PROVIDER, self.game / PROVIDER),
                                          ("candidate", self.candidate))}
        self.before = {p.name: p.read_bytes() for p in self.game.iterdir()}

    def runner(self, fixture, shader, dll, prefix, env):
        self.assertEqual(env["DECKBILD_PHYSICAL_D3D12"], "1")
        self.assertEqual(env["DECKBILD_SESSION_FIXTURE"], "1")
        self.assertEqual(env["DECKBILD_PROVIDER_VERSION"], "3.1.6")
        self.assertNotEqual(dll.parent, self.game)
        (prefix.parent / "output-3.1.6.bin").write_bytes(b"valid-output")
        if dll.parent.name == "forwarded":
            (prefix.parent / (".deckbild-native-" + RUN + ".jsonl")).write_bytes(line(row()))
        return 0

    def test_exact_copied_binaries_parity_and_no_game_write(self):
        report = trial(self.game, self.candidate, self.fixture, self.shader,
                       self.hashes, "3.1.6", self.runner)
        self.assertTrue(report["output_equal"])
        self.assertFalse(report["game_qualified"])
        self.assertEqual(report["dispatch_samples"], 1)
        self.assertEqual({p.name: p.read_bytes() for p in self.game.iterdir()}, self.before)

    def test_wrong_game_hash_blocks_before_runner(self):
        changed = dict(self.hashes, **{LOADER: "a" * 64})
        with self.assertRaises(ValueError), patch.object(self, "runner", side_effect=AssertionError("ran")):
            trial(self.game, self.candidate, self.fixture, self.shader,
                  changed, "3.1.6", self.runner)
        self.assertEqual({p.name: p.read_bytes() for p in self.game.iterdir()}, self.before)

    def test_mismatch_and_absent_receipt_fail_closed(self):
        def mismatch(*args):
            self.runner(*args)
            if args[2].parent.name == "forwarded":
                (args[3].parent / "output-3.1.6.bin").write_bytes(b"wrong")
            return 0
        with self.assertRaisesRegex(ValueError, "output mismatch"):
            trial(self.game, self.candidate, self.fixture, self.shader,
                  self.hashes, "3.1.6", mismatch)
        def missing(*args):
            self.runner(*args)
            if args[2].parent.name == "forwarded":
                (args[3].parent / (".deckbild-native-" + RUN + ".jsonl")).unlink()
            return 0
        with self.assertRaisesRegex(ValueError,"isolated provider failed"):
            trial(self.game, self.candidate, self.fixture, self.shader,
                  self.hashes, "3.1.6", missing)

    def test_deck_route_uses_separate_prefix_and_keeps_game_untouched(self):
        def fake_launch(base, steam, exe, strategy, probe, env, args, log):
            self.assertEqual(env["DECKBILD_PHYSICAL_D3D12"], "1")
            self.assertEqual(env["DECKBILD_SESSION_FIXTURE"], "1")
            self.assertEqual(env["DECKBILD_PROVIDER_VERSION"], "3.1.6")
            self.assertNotIn(str(self.game), args[2])
            prefix = Path(args[3][2:].replace("\\", "/"))
            (prefix.parent / "output-3.1.6.bin").write_bytes(b"valid-output")
            if prefix.parent.name == "forwarded":
                (prefix.parent / (".deckbild-native-" + RUN + ".jsonl")).write_bytes(line(row()))
            return 0, b"", 0
        route = (self.root / "prefix", self.root / "steam", self.root / "proton",
                 "direct", self.root / "probe", {"STEAM_COMPAT_DATA_PATH": "private"})
        with patch("fsr_launch_matrix.full_launch", side_effect=fake_launch):
            report = deck_trial(self.game, self.candidate, self.fixture, self.shader,
                                self.hashes, "3.1.6", route, self.root)
        self.assertTrue(report["output_equal"])
        self.assertEqual({p.name: p.read_bytes() for p in self.game.iterdir()}, self.before)


    def test_fixed_trial_blocks_missing_bundle_and_running_game(self):
        from fixed_provider_trial import run_fixed
        self.assertEqual(run_fixed(self.root/"missing", self.root, None, lambda: True)["reason"], "bundle_missing")
        self.assertEqual(run_fixed(self.root/"missing", self.root, None, lambda: False)["reason"], "idle_or_memory")

    def test_fixed_trial_rejects_bad_bundle_and_receipt(self):
        from fixed_provider_trial import run_fixed, canonical, result
        bundle=self.root/"provider-qualification";bundle.mkdir()
        (bundle/"manifest.json").write_text("{}")
        self.assertEqual(run_fixed(bundle,self.root,None,lambda:True)["reason"], "bundle_invalid")
        self.assertEqual(canonical(result("ok",1))["status"],"passed")
        for forged in (dict(result("ok",1),game_qualified=True),
                       dict(result("ok",1),runtime_approved=True),
                       dict(result("ok",1),path="/private"),
                       result("ok",0), result("trial_failed",1)):
            with self.assertRaises(ValueError):canonical(forged)

    def test_deck_route_does_not_launch_when_game_starts(self):
        route = (self.root/"prefix",self.root/"steam",self.root/"proton",
                 "direct",self.root/"probe",{})
        with patch("fsr_launch_matrix.full_launch") as launch:
            with self.assertRaises(ValueError):
                deck_trial(self.game,self.candidate,self.fixture,self.shader,
                           self.hashes,"3.1.6",route,self.root,idle=lambda:False)
            launch.assert_not_called()


    def test_fixed_trial_exact_identity_and_private_staging(self):
        import fixed_provider_trial as f
        bundle=self.root/"provider-qualification";bundle.mkdir()
        files={"provider-fixture.exe":b"fixture","BufferStatistics.hlsl":b"shader",
               "NativeSessionForwarder.dll":self.candidate.read_bytes()}
        hashes={}
        for name,data in files.items():
            (bundle/name).write_bytes(data)
            hashes[name]=hashlib.sha256(data).hexdigest()
        (bundle/"manifest.json").write_text(json.dumps(hashes))
        info={"state":"found","targets":[{"mode":"DX12","folder":str(self.game)}]}
        pre={"abi_match":True,"loader":{"sha256":self.hashes[LOADER]},
             "upscaler":{"sha256":self.hashes[PROVIDER]}}
        def invoke(game,candidate,fixture,shader,expected,version,route,home,idle):
            self.assertEqual(game,self.game)
            self.assertEqual(expected,self.hashes)
            self.assertEqual(version,"auto")
            self.assertTrue(idle())
            for path in (candidate,fixture,shader):
                self.assertNotEqual(path.parent,bundle)
                self.assertEqual(path.parent.parent,self.root)
                self.assertEqual(path.read_bytes(),files[path.name])
            return {"output_equal":True,"game_qualified":False,"dispatch_samples":2,
                    "version":"3.1.2","loader_sha256":expected[LOADER],
                    "provider_sha256":expected[PROVIDER],"candidate_sha256":expected["candidate"],
                    "scope":"copied_game_binaries_isolated_physical_d3d12"}
        import provider_trial_receipt as schema
        with patch.multiple(schema,CANDIDATE=self.hashes["candidate"],LOADER_HASH=self.hashes[LOADER],PROVIDER_HASH=self.hashes[PROVIDER]), \
             patch.multiple(f,CANDIDATE=self.hashes["candidate"],
                            LOADER_HASH=self.hashes[LOADER],PROVIDER_HASH=self.hashes[PROVIDER]), \
             patch.object(f,"inspect_witcher",return_value=info), \
             patch.object(f,"scan",return_value=pre), \
             patch.object(f,"deck_trial",side_effect=invoke) as launch:
            result=f.run_fixed(bundle,self.root,None,lambda:True)
            self.assertEqual(result["status"],"passed")
            self.assertEqual(result["dispatch_samples"],2)
            self.assertEqual(result["version"],"3.1.2")
            self.assertEqual(result["loader_sha256"],self.hashes[LOADER])
            self.assertFalse(result["game_qualified"])
            launch.assert_called_once()
            launch.reset_mock()
            pre["loader"]["sha256"]="0"*64
            self.assertEqual(f.run_fixed(bundle,self.root,None,lambda:True)["reason"],"game_identity_changed")
            launch.assert_not_called()
        self.assertEqual({p.name:p.read_bytes() for p in self.game.iterdir()},self.before)
        self.assertFalse(list(self.root.glob(".deckbild-provider-bundle-*")))

    def test_auto_selects_exact_direct_version_for_forwarder(self):
        seen=[]
        def runner(fixture,shader,dll,prefix,env):
            seen.append(env["DECKBILD_PROVIDER_VERSION"])
            self.assertEqual(env["DECKBILD_METADATA_ONLY"],"1")
            (prefix.parent/"output-3.1.2.bin").write_bytes(b"identical")
            if dll.parent.name=="forwarded":
                (prefix.parent/(".deckbild-native-"+RUN+".jsonl")).write_bytes(line(row()))
            return 0
        report=trial(self.game,self.candidate,self.fixture,self.shader,self.hashes,"auto",runner)
        self.assertEqual(seen,["auto","3.1.2"])
        self.assertEqual(report["version"],"3.1.2")
        self.assertTrue(report["output_equal"])

    def test_diagnosis_is_allowlisted_and_never_uploads_raw_logs(self):
        from game_provider_trial import launch_diagnostic
        from fixed_provider_trial import result,canonical
        error=launch_diagnostic("direct",b"provider_stage=adapter\nprovider_stage=query\n/private/path secret",25,1)
        row=canonical(result("trial_failed",version="auto",diagnostic=error.diagnostic))
        self.assertEqual(row["diagnostic"],{"mode":"direct","stage":"query","outer_exit":25,"child_exit":1})
        self.assertNotIn("secret",json.dumps(row))
        with self.assertRaises(ValueError):
            canonical(dict(row,diagnostic=dict(row["diagnostic"],stage="/private/path")))

if __name__ == "__main__":
    unittest.main()
