import json,tempfile,unittest
from pathlib import Path
from fsr_diagnostics import diagnose,canonical_diagnostic
from fsr_report import receipt,identity,failure
class Diagnostics(unittest.TestCase):
    def test_context_hresult(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/'same-off.log').write_text('adapter_vendor=4098 adapter_device=5173 physical_amd_requested=1\nversion_query_rc=0 count=2\ncreate_rc=5\nactual FSR context creation rejected\nD3D12 HRESULT 2289696773\n/home/deck/private-token\n')
            q=diagnose(p,{},1,'ge_10_32')
            self.assertEqual(q['stage'],'context');self.assertEqual(q['adapter'],[4098,5173,1])
            self.assertEqual(q['create_rc'],5);self.assertEqual(q['hresult'],2289696773)
            self.assertIn('sdk_context',q['signals'])
            r=receipt(dict(status='failed',failure_code='process_failed',diagnostic=dict(q,secret='/home/deck/token')),identity())
            self.assertNotIn('/home/deck',json.dumps(r));self.assertEqual(r['diagnostic'],q)
    def test_launch_failure(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);out=root/'result';out.mkdir()
            (root/'run.log').write_text('Proton: Error: No such file or directory: /home/deck/private\n')
            q=diagnose(out,{},1,'unknown')
            self.assertEqual(q['stage'],'launch');self.assertIn('missing_runtime',q['signals'])
            self.assertEqual(canonical_diagnostic(q),q)
    def test_partial_modes(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'same-off.log').write_text('sequence_contexts=1 completed_frames=6\n')
            (p/'same-on.log').write_text('adapter_vendor=4098 adapter_device=5173 physical_amd_requested=1\ndirect_fsr_dispatch_rc=0\nsame_list_fsr=1 frame=0 reset=1\nsequence_frame=0 reset=1\nUnhandled exception\n')
            q=diagnose(p,{'modes':{'same-off':{}}},1,'experimental')
            self.assertEqual(q['mode'],'same-on');self.assertEqual(q['completed_modes'],1);self.assertEqual(q['frames_seen'],1)
            self.assertEqual(q['stage'],'frame');self.assertIn('wine_exception',q['signals'])
    def test_reject_raw_fields_and_old_compatibility(self):
        self.assertEqual(canonical_diagnostic({'proton':'proton_10','raw':'private'}),{'proton':'proton_10'})
        for bad in ({'signals':['secret']},{'hresult':-1},{'adapter':[4098,0,1]},{'mode':'/private/path'},{'outer_exit':True}):
            with self.assertRaises(ValueError):canonical_diagnostic(bad)
        self.assertNotIn('diagnostic',failure('process_failed',identity()))
    def test_large_log_tail(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'same-off.log').write_bytes(b'x'*400000+b'\nD3D12 HRESULT 2147500037\n')
            q=diagnose(p,{},1,'ge_10_32')
            self.assertEqual(q['hresult'],2147500037)
