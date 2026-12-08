import tempfile,unittest,json,hashlib
from pathlib import Path
from unittest.mock import patch
import fetch_foundation as f
class Tests(unittest.TestCase):
    def setUp(self):
        self.raw=b"fixture package"
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup)
        self.out=Path(self.t.name)/"foundation"/"archive.zip"
        self.p=patch.multiple(f,BYTES=len(self.raw),SHA=hashlib.sha256(self.raw).hexdigest())
        self.p.start();self.addCleanup(self.p.stop)
        self.release={"id":f.RELEASE,"tag_name":f.TAG,"draft":False,"prerelease":False,
            "assets":[{"id":f.ASSET,"name":f.NAME,"size":f.BYTES,"digest":"sha256:"+f.SHA}]}
        self.calls=[]
    def api(self,path,binary=False):
        self.calls.append((path,binary))
        return self.raw if binary else json.dumps(self.release).encode()
    def test_exact(self):
        f.fetch(self.out,self.api);self.assertEqual(self.out.read_bytes(),self.raw)
        self.assertEqual(self.calls,[("releases/tags/"+f.TAG,False),("releases/assets/"+str(f.ASSET),True)])
    def deny(self):
        with self.assertRaises(ValueError):f.fetch(self.out,self.api)
        self.assertFalse(self.out.exists())
    def test_draft(self):
        self.release["draft"]=True;self.deny()
    def test_asset_id(self):
        self.release["assets"][0]["id"]+=1;self.deny()
    def test_duplicate(self):
        self.release["assets"]*=2;self.deny()
    def test_changed_bytes(self):
        self.raw=b"other package!!";self.deny()
    def test_overwrite(self):
        self.out.parent.mkdir();self.out.write_bytes(b"old")
        with self.assertRaises(ValueError):f.fetch(self.out,self.api)
        self.assertEqual(self.out.read_bytes(),b"old")
if __name__=="__main__":unittest.main()
