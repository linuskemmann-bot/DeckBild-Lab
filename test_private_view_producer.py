import os,unittest
from unittest.mock import patch
from private_view_producer import PrivateProducer
from native_session_host import MARKER,Conflict
from test_private_runtime_identity import PrivateIdentityTests
from test_native_dispatch_receipt import row,line,RUN

class PrivateProducerTests(unittest.TestCase):
    def setUp(self):
        self.fixture=PrivateIdentityTests()
        self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
        f=self.fixture;self.pid=123;self.consent=True
        self.host=PrivateProducer(f.view,f.visible,f.hashes,lambda:self.pid,lambda:self.consent,f.proc,"mnt:[100]")
        self.selection={"app_id":292030,"scale":"stock","fg":"unknown"}
        self.view=f.view
    def test_metadata_only_round_trip(self):
        lease=self.host.begin(RUN,self.selection);self.assertIsNotNone(lease)
        self.assertTrue((self.view/MARKER).exists())
        self.assertFalse((self.fixture.visible/MARKER).exists())
        (self.view/lease.filename).write_bytes(line(row()))
        out=self.host.freeze(lease)
        self.assertEqual(out["ffx"],[row()])
        self.assertFalse((self.view/MARKER).exists())
        self.assertTrue(self.host.close(lease))
        self.assertFalse(self.host.cleanup_pending())
    def test_revoked_authorization_and_wrong_pid(self):
        self.consent=False;self.assertIsNone(self.host.begin(RUN,self.selection))
        self.consent=True;self.pid=124;self.assertIsNone(self.host.begin(RUN,self.selection))
        self.assertFalse((self.view/MARKER).exists())
    def test_wrong_profile_and_second_session(self):
        self.assertIsNone(self.host.begin(RUN,dict(self.selection,scale="fsr3")))
        lease=self.host.begin(RUN,self.selection);self.assertIsNotNone(lease)
        self.assertIsNone(self.host.begin(RUN,self.selection))
        self.assertFalse(self.host.close(object()))
        self.assertTrue(self.host.close(lease))
    def test_pid_reuse_revokes_without_reporting(self):
        lease=self.host.begin(RUN,self.selection);self.assertIsNotNone(lease)
        self.fixture.start(43)
        with self.assertRaises(Conflict):self.host.freeze(lease)
        self.assertFalse((self.view/MARKER).exists())
        self.assertTrue(self.host.close(lease))
    def test_revoked_consent_can_still_clean_up(self):
        lease=self.host.begin(RUN,self.selection);self.assertIsNotNone(lease)
        self.consent=False
        self.assertTrue(self.host.close(lease))
        self.assertFalse((self.view/MARKER).exists())
    def test_cleanup_conflict_keeps_owned_session(self):
        lease=self.host.begin(RUN,self.selection);self.assertIsNotNone(lease)
        with patch.object(lease,"revoke",side_effect=Conflict("fixture")):
            self.assertFalse(self.host.close(lease))
            self.assertTrue(self.host.cleanup_pending())
        self.assertTrue(self.host.retry_cleanup())
        self.assertFalse(self.host.cleanup_pending())
