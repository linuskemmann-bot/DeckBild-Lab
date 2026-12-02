import tempfile,unittest,os
from pathlib import Path
from native_session_host import HostSession,Conflict,MARKER
from test_native_dispatch_receipt import row,line,RUN
class SessionHostTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);self.verified=True
    def host(self):
        return HostSession(self.root,RUN,os.geteuid(),lambda:self.verified)
    def test_roundtrip_freezes_complete_prefix(self):
        with self.host() as s:
            s.begin(True)
            p=self.root/s.filename;p.write_bytes(line(row())+b'{"torn":')
            self.assertEqual(s.snapshot()["ffx"],[row()])
            final=s.stop()
            self.assertFalse((self.root/MARKER).exists())
            p.write_bytes(line(row())+line(row(2)))
            self.assertEqual(s.stop(),final)
            self.assertEqual(final["ffx"],[row()])
    def test_explicit_authorization_and_verified_host(self):
        with self.host() as s:
            with self.assertRaises(Conflict):s.begin()
            self.verified=False
            with self.assertRaises(Conflict):s.begin(True)
            self.assertFalse((self.root/MARKER).exists())
    def test_existing_marker_never_overwritten(self):
        marker=self.root/MARKER;marker.write_bytes(b"foreign")
        with self.host() as s:
            with self.assertRaises(FileExistsError):s.begin(True)
        self.assertEqual(marker.read_bytes(),b"foreign")
    def test_recover_exact_identity_and_run(self):
        with self.host() as s:identity=s.begin(True)
        with self.host() as s:
            with self.assertRaises(Conflict):s.recover((0,0),True)
            s.recover(identity,True)
            self.assertEqual(s.stop()["ffx"],[])
    def test_invalid_receipt_does_not_leave_marker(self):
        with self.host() as s:
            s.begin(True);(self.root/s.filename).write_bytes(b"invalid\n")
            result=s.stop()
            self.assertEqual(result["stream_status"]["ffx"],"invalid")
            self.assertEqual(result["ffx"],[])
        self.assertFalse((self.root/MARKER).exists())
    def test_replaced_marker_protected(self):
        with self.host() as s:
            s.begin(True);p=self.root/MARKER;p.write_bytes(b"c"*32+b"\n")
            with self.assertRaises(Conflict):s.stop()
            self.assertEqual(p.read_bytes(),b"c"*32+b"\n")
    def test_stale_or_symlink_receipt_rejected(self):
        with self.host() as s:
            p=self.root/s.filename;p.write_bytes(line(row()))
            with self.assertRaises(Conflict):s.begin(True)
            p.unlink();s.begin(True);p.symlink_to(self.root/MARKER)
            self.assertEqual(s.snapshot()["stream_status"]["ffx"],"invalid")
    def test_bad_semantic_stream_preserves_ffx(self):
        with self.host() as s:
            s.begin(True)
            (self.root/s.filename).write_bytes(line(row()))
            (self.root/s.semantic_filename).write_bytes(b"broken\n")
            data=s.stop()
            self.assertEqual(data["ffx"],[row()])
            self.assertEqual(data["stream_status"],{"ffx":"reported","semantic":"invalid"})
if __name__=="__main__":unittest.main()
