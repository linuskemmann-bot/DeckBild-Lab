import hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from fsr_launch_matrix import matrix,stage_run,canonical_matrix,full_launch
from fsr_full_test import verify_mode
from fsr_report import receipt,identity
class MatrixTests(unittest.TestCase):
    def test_file_only_and_console_not_authoritative(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);(base/'proton-log').mkdir()
            def console(cmd,cwd,env,log,timeout):
                log.write_bytes(b'probe_entered=1\nprobe_hello=1\n');return 0
            with patch('fsr_launch_matrix.launch',side_effect=console):
                row=stage_run(base,base,base/'proton','direct',base/'probe.exe',{},'hello')
                self.assertFalse(row['passed']);self.assertFalse(row['receipt'])
            def file(cmd,cwd,env,log,timeout):
                (base/'hello.receipt').write_bytes(b'probe_entered=1\nprobe_hello=1\n');return 0
            with patch('fsr_launch_matrix.launch',side_effect=file):
                row=stage_run(base,base,base/'proton','direct',base/'probe.exe',{},'hello')
                self.assertTrue(row['passed']);self.assertTrue(row['receipt'])
            q=canonical_matrix([dict(proton='ge_10_32',strategy='direct',init_exit=0,stages=[row])])
            self.assertTrue(q[0]['stages'][0]['receipt'])
            row['receipt']=False
            with self.assertRaises(ValueError):canonical_matrix([dict(proton='ge_10_32',strategy='direct',init_exit=0,stages=[row])])
    def test_automatic_alternatives_and_private_report(self):
        with tempfile.TemporaryDirectory() as d:
            home=Path(d);root=home/'root';root.mkdir();src=home/'probe.exe';src.write_bytes(b'probe')
            src.with_suffix('.sha256').write_text(hashlib.sha256(b'probe').hexdigest())
            def stages(base,steam,exe,strategy,probe,e,mode,sdk):
                if strategy=='direct':return dict(stage=mode,passed=False,exit=0,markers={},receipt=False,signals=['no_marker'])
                markers=dict(entered=1,**({'hello':1} if mode=='hello' else dict(adapter_vendor=4098,adapter_device=5173,**({'d3d12':1} if mode=='d3d12' else {'fsr316':1}))))
                return dict(stage=mode,passed=True,exit=0,markers=markers,receipt=True)
            with patch('fsr_launch_matrix.candidates',return_value=[('ge_10_32',home,src)]),patch('fsr_launch_matrix.command',return_value=['p','runinprefix']),patch('fsr_launch_matrix.launch',return_value=0),patch('fsr_launch_matrix.stage_run',side_effect=stages),patch('fsr_launch_matrix.fetch_sdk',side_effect=lambda p:p.mkdir()),patch('fsr_preflight.DLLS',{}):
                rows,route,_=matrix(root,src,home,{},lambda:True)
            self.assertEqual(len(rows),2);self.assertEqual(route[3],'runtime')
            self.assertEqual(len(rows[-1]['stages']),4)
            r=receipt(dict(status='failed',failure_code='process_failed',launch_matrix=rows),identity())
            self.assertEqual(r['launch_matrix'],canonical_matrix(rows))
    def test_actual_child_exit(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);log=p/'mode.log'
            def launch(cmd,cwd,env,log,timeout):
                log.with_suffix('.receipt').write_bytes(b'probe_child_exit=0\n');return 0
            with patch('fsr_launch_matrix.launch',side_effect=launch):
                rc,raw,actual=full_launch(p,p,p/'proton','direct',p/'probe.exe',{},['target'],log)
                self.assertEqual((rc,actual),(0,0))
            with self.assertRaises(ValueError):verify_mode('same-off',raw)
    def test_complete_mode_validation(self):
        raw=b'adapter_vendor=4098 adapter_device=5173 physical_amd_requested=1\navailable_provider=3.1.6 id=17700776140660019206\nsequence_contexts=1 completed_frames=6\n'
        for i in range(6):
            raw+=f'same_list_fsr=1 frame={i} reset={int(i in (0,3))} on=0 fence={i+1} submissions=1 intermediate_cpu_wait=0\nhost_slot_frame={i} exact_owner_receipt=1 retired=1\n'.encode()
        self.assertEqual(verify_mode('same-off',raw),[4098,5173,1])
        with self.assertRaises(ValueError):verify_mode('same-on',raw)
