import os,tempfile,unittest
from pathlib import Path
from adapter_install import _operate, NAME, RECEIPT, BRIDGE

class AdapterInstallTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.dfd=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY)
        (self.root/'ReShade.ini').write_text('[ADDON]\nAddonPath=.\n')
        (self.root/'dxgi.dll').write_bytes(b'existing graphics proxy')
    def tearDown(self):
        os.close(self.dfd);self.temp.cleanup()
    def test_roundtrip(self):
        self.assertEqual(_operate(self.dfd,'install',b'our add-on'),'installed')
        self.assertEqual((self.root/NAME).read_bytes(),b'our add-on')
        self.assertEqual(_operate(self.dfd,'install',b'new'),'existing_file')
        self.assertEqual(_operate(self.dfd,'remove',None),'removed')
        self.assertFalse((self.root/NAME).exists())
        self.assertFalse((self.root/RECEIPT).exists())
        self.assertEqual((self.root/'dxgi.dll').read_bytes(),b'existing graphics proxy')
        self.assertEqual((self.root/'ReShade.ini').read_text(),'[ADDON]\nAddonPath=.\n')
    def test_automatic_bridge_roundtrip(self):
        bridge='/home/deck/DeckBild Lab/render-bridge.json'
        self.assertEqual(_operate(self.dfd,'install',b'ours',bridge),'installed_auto')
        self.assertEqual((self.root/BRIDGE).read_text(),bridge)
        self.assertEqual(_operate(self.dfd,'remove',None),'removed_auto')
        self.assertFalse((self.root/BRIDGE).exists())
        self.assertFalse((self.root/NAME).exists())
        self.assertFalse((self.root/RECEIPT).exists())
    def test_modified_sidecar_protects_both_files(self):
        _operate(self.dfd,'install',b'ours','/tmp/render-bridge.json')
        (self.root/BRIDGE).write_text('foreign')
        self.assertEqual(_operate(self.dfd,'remove',None),'changed_file')
        self.assertTrue((self.root/NAME).exists())
        self.assertEqual((self.root/BRIDGE).read_text(),'foreign')
    def test_existing_sidecar_not_overwritten(self):
        (self.root/BRIDGE).write_text('foreign')
        self.assertEqual(_operate(self.dfd,'install',b'ours','/tmp/render-bridge.json'),'existing_file')
        self.assertEqual((self.root/BRIDGE).read_text(),'foreign')
    def test_bad_bridge_rejected_before_writes(self):
        with self.assertRaises(ValueError):
            _operate(self.dfd,'install',b'ours','/tmp/../render-bridge.json')
        self.assertFalse((self.root/RECEIPT).exists())
    def test_foreign_file_not_removed(self):
        (self.root/NAME).write_bytes(b'foreign')
        self.assertEqual(_operate(self.dfd,'install',b'ours'),'existing_file')
        self.assertEqual(_operate(self.dfd,'remove',None),'not_managed')
        self.assertEqual((self.root/NAME).read_bytes(),b'foreign')
    def test_modified_file_not_removed(self):
        _operate(self.dfd,'install',b'ours')
        (self.root/NAME).write_bytes(b'changed')
        self.assertEqual(_operate(self.dfd,'remove',None),'changed_file')
        self.assertEqual((self.root/NAME).read_bytes(),b'changed')
    def test_custom_path_blocked(self):
        (self.root/'ReShade.ini').write_text('[ADDON]\nAddonPath=other\n')
        self.assertEqual(_operate(self.dfd,'install',b'ours'),'custom_path')
        self.assertFalse((self.root/NAME).exists())
    def test_symlink_not_overwritten(self):
        p=self.root/'other';p.write_bytes(b'foreign')
        (self.root/NAME).symlink_to(p)
        self.assertEqual(_operate(self.dfd,'install',b'ours'),'existing_file')
        self.assertEqual(p.read_bytes(),b'foreign')
    def test_interrupted_receipt_recovery(self):
        _operate(self.dfd,'install',b'ours')
        (self.root/NAME).unlink()
        self.assertEqual(_operate(self.dfd,'remove',None),'removed')
        self.assertFalse((self.root/RECEIPT).exists())
