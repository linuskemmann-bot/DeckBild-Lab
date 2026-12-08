"""Optional transport and interrupted comparison checkpoint tests."""
import asyncio,hashlib,io,json,tempfile,threading,unittest,urllib.error
from pathlib import Path
from unittest.mock import patch,Mock,AsyncMock
import native_alpha_overlay_fetch as f
import native_alpha_private_probe as p
from native_alpha_contents_fetch import DownloadFailure
from native_alpha_comparison import failure,canonical as comparison_canonical
from native_alpha_probe import NativeAlphaProbe,canonical
from test_native_alpha_comparison import lab_result

class Transport(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.sync=Mock();self.sync.config.return_value={"repo":"test","token":"fake"}
        self.stop=threading.Event();self.data=b"synthetic"
        for k,v in (("OVERLAY_SIZE",len(self.data)),("OVERLAY_SHA",hashlib.sha256(self.data).hexdigest()),("BLOB",hashlib.sha1(b"blob "+str(len(self.data)).encode()+b"\0"+self.data).hexdigest())):
            t=patch.object(f,k,v);t.start();self.addCleanup(t.stop)
    def test_exact(self):
        class R(io.BytesIO):status=200
        op=Mock();op.open.return_value=R(self.data)
        with patch.object(f,"opener",return_value=op):self.assertEqual(f.fetch_overlay(self.sync,self.root,self.stop).read_bytes(),self.data)
        self.sync.verify_private.assert_called_once()
        self.assertEqual(op.open.call_args.args[0].full_url,f.API+f.PATH+"?ref="+f.REF)
        self.assertEqual(op.open.call_args.args[0].get_header("Authorization"),"Bearer fake")
    def test_hash_rejected(self):
        class R(io.BytesIO):status=200
        op=Mock();op.open.return_value=R(b"x"*len(self.data))
        with patch.object(f,"opener",return_value=op),self.assertRaises(DownloadFailure) as c:f.fetch_overlay(self.sync,self.root,self.stop)
        self.assertEqual(c.exception.diagnostic["stage"],"final");self.assertFalse((self.root/"fused-overlay.part").exists())
    def test_repository_guard(self):
        self.sync.verify_private.side_effect=ValueError("not private")
        with patch.object(f,"opener") as op,self.assertRaises(DownloadFailure):f.fetch_overlay(self.sync,self.root,self.stop)
        op.assert_not_called()
    def test_http_code(self):
        op=Mock();op.open.side_effect=urllib.error.HTTPError(f.API,403,"forbidden",{},None)
        with patch.object(f,"opener",return_value=op),self.assertRaises(DownloadFailure) as c:f.fetch_overlay(self.sync,self.root,self.stop)
        self.assertEqual(c.exception.diagnostic["http_status"],403)
    def test_cancel(self):
        self.stop.set()
        with patch.object(f,"opener") as op,self.assertRaises(DownloadFailure) as c:f.fetch_overlay(self.sync,self.root,self.stop)
        self.assertEqual(c.exception.diagnostic["reason"],"cancelled");op.assert_not_called()

def base():
    r=lab_result(failure("control_failed"));del r["comparison"];return canonical(r)
def stream(*lines,exit=0):
    proc=Mock();proc.stdout.readline=AsyncMock(side_effect=[x.encode()+b"\n" for x in lines]+[b""]);proc.wait=AsyncMock(return_value=exit);return proc
def line(label,r):return label+"="+json.dumps(r)

class Supervisor(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.probe=p.ComparisonPrivateNativeAlphaProbe(self.root,"test",Mock())
    async def test_optional_failure_keeps_base(self):
        d=dict(stage="chunk",reason="http",http_status=403,chunk=0,release_reason="not_attempted",release_http_status=0)
        with patch("native_alpha_overlay_fetch.fetch_overlay",side_effect=DownloadFailure(d)):
            await self.probe.fetch_optional()
        self.probe.process=stream(line("alpha_probe_json",base()))
        await self.probe.read_result()
        self.assertEqual(self.probe.report["status"],"passed");self.assertEqual(self.probe.report["comparison"]["download_diagnostic"],d)
    async def test_checkpoint_retained_on_interrupt(self):
        self.probe.process=stream(line("alpha_probe_checkpoint_json",base()),exit=1)
        with self.assertRaises(ValueError):await self.probe.read_result()
        r=self.probe.interrupted_report("supervisor_failed")
        self.assertEqual(r["comparison"]["failure_code"],"comparison_interrupted")
        self.assertEqual({k:v for k,v in r.items() if k!="comparison"},base())
    async def test_checkpoint_final_match(self):
        self.probe.process=stream(line("alpha_probe_checkpoint_json",base()),line("alpha_probe_json",dict(base(),comparison=failure("control_failed"))))
        await self.probe.read_result();self.assertEqual(self.probe.report["comparison"]["failure_code"],"control_failed")
    async def test_changed_checkpoint_rejected(self):
        bad=dict(base(),model_ms=4.,comparison=failure("control_failed"))
        self.probe.process=stream(line("alpha_probe_checkpoint_json",base()),line("alpha_probe_json",bad))
        with self.assertRaises(ValueError):await self.probe.read_result()
        self.assertEqual(self.probe.interrupted_report("supervisor_failed")["model_ms"],3.)
    async def test_duplicate_checkpoint_rejected(self):
        self.probe.process=stream(line("alpha_probe_checkpoint_json",base()),line("alpha_probe_checkpoint_json",base()))
        with self.assertRaises(ValueError):await self.probe.read_result()
if __name__=="__main__":unittest.main(verbosity=2)
