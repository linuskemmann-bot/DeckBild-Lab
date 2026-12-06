"""Private download and supervisor regression tests, no network/device activity."""
import asyncio,hashlib,io,tempfile,threading,unittest,urllib.error
from pathlib import Path
from unittest.mock import patch,Mock
import native_alpha_private_fetch as f
import native_alpha_private_probe as p
from native_alpha_probe import NativeAlphaProbe
from native_alpha_outbox import NativeAlphaOutbox

class Response(io.BytesIO):
    status=200
    def __init__(self,data):
        super().__init__(data);self.headers={"Content-Length":str(len(data))}
class Fetch(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.data=b"synthetic test payload"
        self.cfg={"repo":f.REPO,"token":"test_token_not_real"}
        self.sync=Mock();self.sync.config.return_value=self.cfg
        self.sync.request.return_value={"id":f.RELEASE_ID,"tag_name":f.TAG,"draft":False,"prerelease":True,
           "assets":[{"id":f.ASSET_ID,"name":"hardware-review.zip","size":len(self.data),"digest":"sha256:"+hashlib.sha256(self.data).hexdigest(),"state":"uploaded"}]}
        self.stop=threading.Event()
        self.patches=[patch.object(f,"ARCHIVE_SIZE",len(self.data)),patch.object(f,"ARCHIVE_SHA",hashlib.sha256(self.data).hexdigest())]
        for x in self.patches:x.start();self.addCleanup(x.stop)
    def test_direct_response(self):
        op=Mock();op.open.return_value=Response(self.data)
        with patch.object(f,"opener",return_value=op):
            self.assertEqual(f.fetch(self.sync,self.root,self.stop).read_bytes(),self.data)
        self.sync.verify_private.assert_called_once_with(self.cfg)
        req=op.open.call_args.args[0]
        self.assertEqual(req.full_url,f.API+"/releases/assets/"+str(f.ASSET_ID))
        self.assertEqual(req.get_header("Authorization"),"Bearer "+self.cfg["token"])
    def test_redirect_without_token(self):
        url="https://release-assets.githubusercontent.com/file?signature=test"
        err=urllib.error.HTTPError(f.API,302,"redirect",{"Location":url},io.BytesIO(b""))
        op=Mock();op.open.side_effect=[err,Response(self.data)]
        with patch.object(f,"opener",return_value=op):
            self.assertEqual(f.fetch(self.sync,self.root,self.stop).read_bytes(),self.data)
        req=op.open.call_args_list[1].args[0]
        self.assertEqual(req.full_url,url);self.assertIsNone(req.get_header("Authorization"))
    def test_wrong_host(self):
        for url in ("http://release-assets.githubusercontent.com/a","https://evil.example/a","https://release-assets.githubusercontent.com.evil.example/a","https://user@release-assets.githubusercontent.com/a","https://release-assets.githubusercontent.com:443/a"):
            with self.subTest(url=url),self.assertRaises(ValueError):f.redirect_url(url)
    def test_private_guard(self):
        self.sync.verify_private.side_effect=ValueError("not private")
        with patch.object(f,"opener") as op:
            with self.assertRaises(ValueError):f.fetch(self.sync,self.root,self.stop)
            op.assert_not_called()
    def test_wrong_asset(self):
        self.sync.request.return_value["assets"][0]["id"]+=1
        with patch.object(f,"opener") as op:
            with self.assertRaises(ValueError):f.fetch(self.sync,self.root,self.stop)
            op.assert_not_called()
    def test_corrupt_content(self):
        op=Mock();op.open.return_value=Response(b"!"*len(self.data))
        with patch.object(f,"opener",return_value=op):
            with self.assertRaises(ValueError):f.fetch(self.sync,self.root,self.stop)
        self.assertFalse((self.root/"hardware-review.zip").exists())
        self.assertFalse((self.root/"download.part").exists())
    def test_cancelled(self):
        self.stop.set()
        with patch.object(f,"opener") as op:
            with self.assertRaises(ValueError):f.fetch(self.sync,self.root,self.stop)
            op.assert_not_called()

class Supervisor(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.box=NativeAlphaOutbox(self.root/"DeckBild Lab")
        self.probe=p.PrivateNativeAlphaProbe(self.root,"test",self.box)
        self.box.sync.config=lambda:{"repo":f.REPO,"token":"synthetic"}
    async def test_failure_retained(self):
        with patch.object(p,"fetch",side_effect=ValueError("private URL not reported")):
            self.assertEqual(self.probe.start(True,False),"started")
            await self.probe.task
        self.assertEqual(self.probe.report["failure_code"],"payload_download_failed")
        self.assertEqual(self.probe.delivery(),"pending");self.assertIsNone(self.box.active())
        self.assertEqual(self.probe.root,self.root)
    async def test_nonroot_path_lifecycle(self):
        seen=[]
        def fetch(sync,root,stop):
            self.assertFalse(stop.is_set())
            (root/"hardware-review.zip").write_bytes(b"synthetic")
        async def run(probe):
            seen.append(probe.root)
            self.assertTrue((probe.root/"hardware-review.zip").is_file())
            self.assertEqual(probe.root.stat().st_mode&0o777,0o755)
            probe.report=probe.failure("control_failed");probe.state="failed";probe.finish_receipt()
        with patch.object(p,"fetch",side_effect=fetch),patch.object(NativeAlphaProbe,"run",run):
            self.assertEqual(self.probe.start(True,False),"started");await self.probe.task
        self.assertEqual(len(seen),1);self.assertFalse(seen[0].exists())
        self.assertEqual(self.probe.delivery(),"pending");self.assertIsNone(self.box.active())
    async def test_no_private_connection(self):
        self.box.sync.config=lambda:None
        self.assertFalse(self.probe.ready())
        self.assertEqual(self.probe.start(True,False),"package_missing")
        self.assertIsNone(self.box.active())
if __name__=="__main__":unittest.main(verbosity=2)
