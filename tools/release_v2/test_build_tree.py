import tempfile,unittest,json,zipfile
from pathlib import Path
from build_lab import digest,file_sha,compare
from snapshot_release import snapshot
from build_tree import build
class Tree(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup)
        self.root=Path(self.t.name);self.base=self.root/"base.zip";self.tree=self.root/"tree";self.plan=self.root/"plan.json";self.out=self.root/"out.zip"
        with zipfile.ZipFile(self.base,"w",zipfile.ZIP_DEFLATED) as z:
            for n,b in (("plugin.json",'{"version":"0.4.63"}'),("package.json",'{"version":"0.4.63"}'),("main.py","x=1\n"),("bin/fixture.exe",b"old executable")):
                i=zipfile.ZipInfo("DeckBild Lab/"+n);i.external_attr=0o100755<<16 if n.endswith(".exe") else 0o100644<<16
                z.writestr(i,b)
        snapshot(self.base,self.tree,file_sha(self.base),"0.4.63")
        self.m=dict(schema="deckbild-lab-tree-plan-v2",version="0.4.63",foundation_sha256=file_sha(self.base),changes={},additions={})
    def build(self):
        self.plan.write_text(json.dumps(self.m));return build(self.base,self.tree,self.plan,self.out)
    def change(self,n,b):
        path="DeckBild Lab/"+n;(self.tree/"src"/path).write_bytes(b);self.m["changes"][path]=digest(b)
    def upgrade(self):
        self.m["version"]="0.4.64"
        for n in ("plugin.json","package.json"):self.change(n,b'{"version":"0.4.64"}')
    def test_exact(self):self.build();self.assertTrue(compare(self.base,self.out)["archive_bytes_equal"])
    def test_new_source_version(self):
        self.upgrade();self.change("main.py",b"x=2\n");p="DeckBild Lab/new.py";b=b"y=3\n";(self.tree/"src"/p).write_bytes(b);self.m["additions"][p]=digest(b)
        r=self.build();self.assertEqual(r["version"],"0.4.64")
        with zipfile.ZipFile(self.out) as z:self.assertEqual(z.read(p),b);self.assertEqual(z.read("DeckBild Lab/bin/fixture.exe"),b"old executable")
    def test_undeclared_change(self):
        (self.tree/"src/DeckBild Lab/main.py").write_text("x=2\n")
        with self.assertRaises(ValueError):self.build()
    def test_same_version_edit(self):
        self.change("main.py",b"x=2\n")
        with self.assertRaises(ValueError):self.build()
    def test_new_binary_denied(self):
        self.upgrade();self.m["additions"]["DeckBild Lab/new.exe"]=digest(b"x")
        with self.assertRaises(ValueError):self.build()
    def test_deleted_source_denied(self):
        (self.tree/"src/DeckBild Lab/main.py").unlink()
        with self.assertRaises(ValueError):self.build()
    def test_bad_foundation(self):
        self.m["foundation_sha256"]="0"*64
        with self.assertRaises(ValueError):self.build()
    def test_version_mismatch(self):
        self.m["version"]="0.4.64"
        with self.assertRaises(ValueError):self.build()
if __name__=="__main__":unittest.main(verbosity=2)
