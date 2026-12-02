import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from native_loader_transaction import Transaction,Conflict,ORIGINAL,BACKUP,TEMP,JOURNAL,digest_bytes
O=b"original test loader";P=b"forwarding test loader"
OH=digest_bytes(O);PH=digest_bytes(P)
class LoaderTransaction(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name);(self.root/ORIGINAL).write_bytes(O)
        self.closed=True
    def transaction(self):return Transaction(self.root,lambda:self.closed)
    def install(self):
        with self.transaction() as t:return t.install(P,OH,PH,True)
    def restore(self):
        with self.transaction() as t:return t.restore()
    def test_roundtrip_exact_bytes(self):
        self.assertEqual(self.install(),"installed")
        self.assertEqual((self.root/ORIGINAL).read_bytes(),P)
        self.assertEqual((self.root/BACKUP).read_bytes(),O)
        self.assertEqual(self.restore(),"restored")
        self.assertEqual((self.root/ORIGINAL).read_bytes(),O)
        self.assertEqual(self.restore(),"absent")
    def test_requires_consent_and_idle(self):
        with self.transaction() as t:
            with self.assertRaises(Conflict):t.install(P,OH,PH)
        self.closed=False
        with self.assertRaises(Conflict):self.install()
        self.assertEqual((self.root/ORIGINAL).read_bytes(),O)
    def test_interruption_after_journal(self):
        with self.transaction() as t:
            real=t.create
            def stop(name,data,mode):
                if name==BACKUP:raise OSError("interrupted")
                real(name,data,mode)
            with patch.object(t,"create",side_effect=stop):
                with self.assertRaises(OSError):t.install(P,OH,PH,True)
        self.assertEqual(self.restore(),"restored")
        self.assertEqual((self.root/ORIGINAL).read_bytes(),O)
    def test_interruption_after_backup(self):
        with self.transaction() as t:
            real=t.create
            def stop(name,data,mode):
                if name==TEMP:raise OSError("interrupted")
                real(name,data,mode)
            with patch.object(t,"create",side_effect=stop):
                with self.assertRaises(OSError):t.install(P,OH,PH,True)
        self.assertEqual(self.restore(),"restored")
        self.assertEqual((self.root/ORIGINAL).read_bytes(),O)
    def test_interruption_before_atomic_replace(self):
        with self.transaction() as t:
            with patch("native_loader_transaction.os.replace",side_effect=OSError("interrupted")):
                with self.assertRaises(OSError):t.install(P,OH,PH,True)
        self.assertEqual(self.restore(),"restored")
        self.assertFalse((self.root/TEMP).exists())
        self.assertEqual((self.root/ORIGINAL).read_bytes(),O)
    def test_game_update_is_not_overwritten(self):
        self.install();(self.root/ORIGINAL).write_bytes(b"new game update")
        with self.assertRaises(Conflict):self.restore()
        self.assertEqual((self.root/ORIGINAL).read_bytes(),b"new game update")
        self.assertEqual((self.root/BACKUP).read_bytes(),O)
        self.assertTrue((self.root/JOURNAL).exists())
    def test_foreign_backup_and_wrong_hash_are_rejected(self):
        (self.root/BACKUP).write_bytes(b"foreign")
        with self.assertRaises(Conflict):self.install()
        self.assertEqual((self.root/BACKUP).read_bytes(),b"foreign")
        (self.root/BACKUP).unlink()
        with self.transaction() as t:
            with self.assertRaises(Conflict):t.install(P,PH,OH,True)
        self.assertFalse((self.root/JOURNAL).exists())
    def test_no_symlink_traversal(self):
        (self.root/ORIGINAL).unlink()
        external=self.root/"foreign";external.write_bytes(O)
        (self.root/ORIGINAL).symlink_to(external)
        with self.assertRaises(OSError):self.install()
        self.assertEqual(external.read_bytes(),O)
    def test_lock_blocks_other_transactions(self):
        with self.transaction():
            with self.assertRaises(BlockingIOError):
                with self.transaction():pass
if __name__=="__main__":unittest.main()
