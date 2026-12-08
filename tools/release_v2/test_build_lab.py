import tempfile,unittest,zipfile,json,stat
from pathlib import Path
from build_lab import build,compare,file_sha,entries,load_manifest
class Build(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup)
        self.root=Path(self.t.name);self.base=self.root/"base.zip";self.out=self.root/"out.zip";self.manifest=self.root/"manifest.json"
        with zipfile.ZipFile(self.base,"w") as z:
            for n,b in (("plugin.json",'{"version":"0.4.62"}'),("package.json",'{"version":"0.4.62"}'),("main.py","x=1\n"),("bin/fixture.exe",b"old executable")):
                i=zipfile.ZipInfo("DeckBild Lab/"+n);i.external_attr=0o100755<<16 if n.endswith(".exe") else 0o100644<<16
                z.writestr(i,b)
        (self.root/"next.py").write_text("x=2\n")
        self.m=dict(schema="deckbild-lab-build-v2",base_version="0.4.62",version="0.4.63",base_sha256=file_sha(self.base),operations=[dict(kind="replace",target="main.py",source="next.py")])
    def run_build(self):
        self.manifest.write_text(json.dumps(self.m));return build(self.base,self.root,self.manifest,self.out)
    def test_exact(self):
        r=self.run_build();self.assertFalse(r["published"])
        with zipfile.ZipFile(self.base) as a,zipfile.ZipFile(self.out) as b:
            self.assertEqual(a.read("DeckBild Lab/bin/fixture.exe"),b.read("DeckBild Lab/bin/fixture.exe"))
            self.assertEqual(a.getinfo("DeckBild Lab/bin/fixture.exe").external_attr,b.getinfo("DeckBild Lab/bin/fixture.exe").external_attr)
            self.assertEqual(b.read("DeckBild Lab/main.py"),b"x=2\n")
        self.assertTrue(compare(self.out,self.out)["archive_bytes_equal"])
    def test_wrong_hash(self):
        self.m["base_sha256"]="0"*64
        with self.assertRaises(ValueError):self.run_build()
    def test_binary_replacement_rejected(self):
        self.m["operations"][0]["target"]="bin/fixture.exe"
        with self.assertRaises(ValueError):self.run_build()
    def test_traversal(self):
        self.m["operations"][0]["source"]="../next.py"
        with self.assertRaises(ValueError):self.run_build()
    def test_symlink(self):
        (self.root/"link.py").symlink_to(self.root/"next.py")
        self.m["operations"][0]["source"]="link.py"
        with self.assertRaises(ValueError):self.run_build()
    def test_invalid_anchor(self):
        self.m["operations"]=[dict(kind="text",target="main.py",old="absent",new="x=2")]
        with self.assertRaises(ValueError):self.run_build()
    def test_no_overwrite(self):
        self.run_build()
        with self.assertRaises(ValueError):self.run_build()
    def test_no_version_downgrade(self):
        self.m["version"]="0.4.61"
        with self.assertRaises(ValueError):self.run_build()
    def test_add_existing(self):
        self.m["operations"][0]["kind"]="add"
        with self.assertRaises(ValueError):self.run_build()
    def test_duplicate_json(self):
        self.manifest.write_text('{"schema":"a","schema":"b"}')
        with self.assertRaises(ValueError):load_manifest(self.manifest)
    def test_invalid_source_syntax(self):
        (self.root/"next.py").write_text("def ()")
        with self.assertRaises(SyntaxError):self.run_build()
        self.assertFalse(self.out.exists())
if __name__=="__main__":unittest.main(verbosity=2)
