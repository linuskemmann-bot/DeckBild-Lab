import tempfile,unittest,json,hashlib
from pathlib import Path
from unittest.mock import patch
from fsr_preflight import parse,canonical_preflight,stage_probe,run
from fsr_report import receipt,identity
class PreflightTests(unittest.TestCase):
    def test_hello(self):
        self.assertTrue(parse('hello',0,b'probe_entered=1\r\nprobe_hello=1\r\n')['passed'])
        self.assertFalse(parse('hello',0,b'')['passed'])
        self.assertFalse(parse('hello',1,b'probe_entered=1\nprobe_hello=1\n')['passed'])
    def test_gpu_and_loader(self):
        raw=b'probe_entered=1\nprobe_adapter_vendor=4098 probe_adapter_device=5173\nprobe_device_hr=0\nprobe_d3d12=1\n'
        self.assertTrue(parse('d3d12',0,raw)['passed'])
        self.assertFalse(parse('d3d12',0,raw.replace(b'4098',b'5140'))['passed'])
        q=parse('fsr',8,raw+b'probe_sdk_loaded=0\nprobe_loader_error=126\n')
        self.assertFalse(q['passed']);self.assertEqual(q['markers']['loader_error'],126)
        self.assertTrue(parse('fsr',0,raw+b'probe_fsr316=1\n')['passed'])
    def test_canonical_privacy(self):
        rows=[dict(stage='hello',passed=True,markers={'hello':1,'raw':'/home/deck/private'}),dict(stage='d3d12',passed=False,exit=6)]
        r=receipt(dict(status='failed',failure_code='preflight_failed',preflight=rows),identity())
        self.assertNotIn('/home/deck',json.dumps(r))
        self.assertEqual(len(r['preflight']),2)
        with self.assertRaises(ValueError):canonical_preflight(rows+[dict(stage='sdk_download',passed=True)])
    def test_hash_and_stop(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/'source.exe';src.write_bytes(b'probe')
            src.with_suffix('.sha256').write_text(hashlib.sha256(b'probe').hexdigest())
            stage_probe(src,root/'copy.exe');self.assertEqual((root/'copy.exe').read_bytes(),b'probe')
            with patch('fsr_preflight.subprocess.run',side_effect=OSError()),patch('fsr_preflight.fetch_sdk') as sdk:
                rows,_=run(root,src,root,root/'proton',{})
                self.assertEqual(rows,[dict(stage='hello',passed=False,signals=['spawn_error'])]);sdk.assert_not_called()
            src.write_bytes(b'bad')
            with self.assertRaises(ValueError):stage_probe(src,root/'bad.exe')
