import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from observer_recovery import inspect,restore_verified
from native_loader_transaction import Transaction,Conflict,ORIGINAL,BACKUP,TEMP,JOURNAL,LOCK,digest_bytes
from native_session_host import MARKER
O=b"original test loader";P=b"candidate test loader";OH=digest_bytes(O);PH=digest_bytes(P)
class RecoveryTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);(self.root/ORIGINAL).write_bytes(O)
        self.exclusive=True
    def scan(self):return inspect(self.root,OH,PH)
    def install(self):
        with Transaction(self.root,lambda:self.exclusive) as t:t.install(P,OH,PH,True)
    def restore(self):return restore_verified(self.root,OH,PH,lambda:self.exclusive)
    def test_clean_scan_does_not_create_lock_or_change_files(self):
        self.assertEqual(self.scan()["status"],"clean")
        self.assertEqual(set(p.name for p in self.root.iterdir()),{ORIGINAL})
        self.assertFalse(self.scan()["mutation_allowed"])
    def test_each_install_crash_boundary_recovers(self):
        for stop,reason in ((BACKUP,"journal_only"),(TEMP,"backup_ready"),("replace","staged")):
            with self.subTest(stop=stop):
                with Transaction(self.root,lambda:True) as t:
                    create=t.create
                    def crash(name,data,mode):
                        if name==stop:raise OSError("crash")
                        create(name,data,mode)
                    with patch.object(t,"create",side_effect=crash):
                        with patch("native_loader_transaction.os.replace",side_effect=OSError("crash")):
                            with self.assertRaises(OSError):t.install(P,OH,PH,True)
                self.assertEqual(self.scan()["reason"],reason)
                self.assertEqual(self.restore(),"restored")
                self.assertEqual((self.root/ORIGINAL).read_bytes(),O)
                self.assertEqual(self.scan()["status"],"clean")
    def test_installed_requires_lease_and_recovers_exact_bytes(self):
        self.install();self.assertEqual(self.scan()["reason"],"observer_installed")
        self.exclusive=False
        with self.assertRaises(Conflict):self.restore()
        self.assertEqual((self.root/ORIGINAL).read_bytes(),P)
        self.exclusive=True;self.assertEqual(self.restore(),"restored")
        self.assertEqual((self.root/ORIGINAL).read_bytes(),O)
    def test_foreign_update_and_missing_backup_are_preserved(self):
        self.install();(self.root/ORIGINAL).write_bytes(b"steam update")
        self.assertEqual(self.scan()["status"],"conflict")
        with self.assertRaises(Conflict):self.restore()
        self.assertEqual((self.root/ORIGINAL).read_bytes(),b"steam update")
        (self.root/ORIGINAL).write_bytes(P);(self.root/BACKUP).unlink()
        self.assertEqual(self.scan()["reason"],"backup_missing_or_changed")
    def test_marker_blocks_restore_even_with_lease(self):
        self.install();(self.root/MARKER).write_text("active")
        self.assertEqual(self.scan()["reason"],"session_marker_present")
        with self.assertRaises(Conflict):self.restore()
        self.assertEqual((self.root/ORIGINAL).read_bytes(),P)
    def test_symlink_hardlink_and_foreign_journal_block(self):
        external=self.root/"foreign";external.write_bytes(O)
        (self.root/ORIGINAL).unlink();os.link(external,self.root/ORIGINAL)
        self.assertEqual(self.scan()["reason"],"unreadable_or_unstable")
        (self.root/ORIGINAL).unlink();(self.root/ORIGINAL).symlink_to(external)
        self.assertEqual(self.scan()["reason"],"unreadable_or_unstable")
        (self.root/ORIGINAL).unlink();(self.root/ORIGINAL).write_bytes(O)
        (self.root/JOURNAL).write_text("{}")
        self.assertEqual(self.scan()["status"],"conflict")
