import hashlib, os, tempfile, unittest
from pathlib import Path
from optiscaler_setup import _operate, NAME, RECEIPT

class OptiScalerSetupTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.fd=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY)
        self.binary=b'fixture instrumented OptiScaler'
        self.approved=hashlib.sha256(self.binary).hexdigest()
        self.bridge='/home/deck/runtime/render-bridge.json'
        (self.root/'dxgi.dll').write_bytes(self.binary)
    def tearDown(self):
        os.close(self.fd);self.temp.cleanup()
    def test_roundtrip(self):
        self.assertEqual(_operate(self.fd,'check',approved=self.approved),'ready')
        self.assertFalse((self.root/NAME).exists())
        self.assertEqual(_operate(self.fd,'connect',self.bridge,self.approved),'connected')
        self.assertEqual((self.root/NAME).read_text(),self.bridge)
        self.assertEqual(_operate(self.fd,'connect',self.bridge,self.approved),'already_configured')
        self.assertEqual(_operate(self.fd,'disconnect'),'disconnected')
        self.assertFalse((self.root/NAME).exists())
        self.assertFalse((self.root/RECEIPT).exists())
        self.assertEqual((self.root/'dxgi.dll').read_bytes(),self.binary)
    def test_unapproved_or_ambiguous(self):
        self.assertEqual(_operate(self.fd,'connect',self.bridge,None),'build_not_approved')
        self.assertEqual(_operate(self.fd,'connect',self.bridge,'0'*64),'compatible_build_missing')
        (self.root/'OptiScaler.dll').write_bytes(self.binary)
        self.assertEqual(_operate(self.fd,'connect',self.bridge,self.approved),'ambiguous_binary')
        self.assertFalse((self.root/NAME).exists())
    def test_binary_changed_after_setup(self):
        self.assertEqual(_operate(self.fd,'connect',self.bridge,self.approved),'connected')
        (self.root/'dxgi.dll').write_bytes(b'updated unrelated build')
        self.assertEqual(_operate(self.fd,'check',approved=self.approved),'inactive_connection')
        self.assertEqual(_operate(self.fd,'disconnect'),'disconnected')
        self.assertEqual((self.root/'dxgi.dll').read_bytes(),b'updated unrelated build')
    def test_stale_connection_missing_binary_and_sidecar(self):
        self.assertEqual(_operate(self.fd,'connect',self.bridge,self.approved),'connected')
        (self.root/'dxgi.dll').unlink()
        (self.root/NAME).unlink()
        self.assertEqual(_operate(self.fd,'check',approved=self.approved),'inactive_connection')
        self.assertEqual(_operate(self.fd,'disconnect'),'disconnected')
        self.assertFalse((self.root/RECEIPT).exists())
        self.assertEqual(_operate(self.fd,'check',approved=self.approved),'compatible_build_missing')
    def test_runtime_directory_changed(self):
        self.assertEqual(_operate(self.fd,'connect',self.bridge,self.approved),'connected')
        self.assertEqual(_operate(self.fd,'check','/home/deck/new/render-bridge.json',self.approved),'bridge_changed')
        self.assertEqual(_operate(self.fd,'disconnect'),'disconnected')
    def test_exact_deckbild_proxy_symlink(self):
        library=self.root/'deckbild'/'library'
        binary=library/'versions'/('telemetry-0.9.5-'+self.approved[:12])/'files'/'OptiScaler.dll'
        binary.parent.mkdir(parents=True)
        binary.write_bytes(self.binary)
        proxy=self.root/'dxgi.dll'
        proxy.unlink()
        proxy.symlink_to(binary)
        self.assertEqual(_operate(self.fd,'check',approved=self.approved,library_root=library),'ready')
        self.assertEqual(_operate(self.fd,'connect',self.bridge,self.approved,library),'connected')
        self.assertEqual(_operate(self.fd,'disconnect'),'disconnected')
        self.assertTrue(proxy.is_symlink())
        self.assertEqual(proxy.read_bytes(),self.binary)
        proxy.unlink()
        foreign=self.root/'unrelated.dll'
        foreign.write_bytes(self.binary)
        proxy.symlink_to(foreign)
        self.assertEqual(_operate(self.fd,'check',approved=self.approved,library_root=library),'compatible_build_missing')
    def test_foreign_sidecar(self):
        (self.root/NAME).write_text('foreign')
        self.assertEqual(_operate(self.fd,'connect',self.bridge,self.approved),'existing_file')
        self.assertEqual(_operate(self.fd,'disconnect'),'not_managed')
        self.assertEqual((self.root/NAME).read_text(),'foreign')
    def test_modified_sidecar(self):
        _operate(self.fd,'connect',self.bridge,self.approved)
        (self.root/NAME).write_text('changed')
        self.assertEqual(_operate(self.fd,'disconnect'),'changed_file')
        self.assertEqual((self.root/NAME).read_text(),'changed')
    def test_invalid_path(self):
        with self.assertRaises(ValueError):
            _operate(self.fd,'connect','/tmp/../render-bridge.json',self.approved)
        self.assertFalse((self.root/RECEIPT).exists())
