import struct,tempfile,unittest
from pathlib import Path
from adapter_package import package_status

class AdapterPackageTests(unittest.TestCase):
    def test_missing_and_invalid(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);d=root/'adapter';d.mkdir()
            self.assertEqual(package_status(root),'missing')
            (d/'DeckBildLabMetadata.addon64').write_bytes(b'not a DLL')
            self.assertEqual(package_status(root),'invalid')
    def test_x64_dll_and_license(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);d=root/'adapter';d.mkdir()
            b=bytearray(256);b[:2]=b'MZ';struct.pack_into('<I',b,60,128)
            b[128:132]=b'PE\x00\x00'
            struct.pack_into('<H',b,132,0x8664)
            struct.pack_into('<H',b,150,0x2000)
            struct.pack_into('<H',b,152,0x20b)
            p=d/'DeckBildLabMetadata.addon64';p.write_bytes(b)
            self.assertEqual(package_status(root),'missing_license')
            (d/'ReShade-LICENSE.md').write_text('test fixture')
            self.assertEqual(package_status(root),'bundled')
            struct.pack_into('<H',b,132,0x14c);p.write_bytes(b)
            self.assertEqual(package_status(root),'invalid')
