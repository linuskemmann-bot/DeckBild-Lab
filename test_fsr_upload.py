import asyncio,base64,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from benchmark_upload import FSROutbox,TARGET_REPO
from fsr_report import identity,receipt,failure,canonical
from fsr_benchmark_child import classify
from hardware_benchmark import FSRBenchmark,HardwareBenchmark
from test_benchmark_upload import Fake
def passed():
    return receipt(dict(status='passed',physical_device_reported=True,frames=24,adapter=[4098,123,1],parity=[dict(frame=i,off_vs_bypass_max=0,same_vs_two_list_max=0,secret='discard') for i in range(6)],changed_pixels=[1]*6),identity())
class UploadTests(unittest.TestCase):
    def test_retry_and_privacy(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'queue';box=FSROutbox(root);p=passed();p['token']='private-token';p['log']='/home/deck/private'
            key=box.enqueue(p);failed=failure('proton_missing',identity());other=box.enqueue(failed)
            self.assertNotEqual(key,other)
            self.assertEqual(box.status(False)['upload_state'],'waiting_connection')
            sync=Fake();sync.repo='other/repo';self.assertFalse(box.send_one(sync));sync.repo=TARGET_REPO
            with self.assertRaises(TimeoutError):box.send_one(sync)
            box=FSROutbox(root);self.assertEqual(len(box.pending()),2)
            sync.fail=False
            self.assertTrue(box.send_one(sync));self.assertTrue(box.send_one(sync));self.assertFalse(box.send_one(sync))
            self.assertEqual(box.status(True)['uploaded'],2)
            self.assertEqual(box.enqueue(p),key);self.assertFalse(box.pending())
            for path,data in sync.files.items():
                self.assertTrue(path.startswith('/contents/deckbild-lab/fsr-hardware/'))
                raw=base64.b64decode(data);self.assertNotIn(b'private-token',raw);self.assertNotIn(b'/home/deck',raw);self.assertNotIn(b'secret',raw)
            self.assertEqual({json.loads(base64.b64decode(x))['status'] for x in sync.files.values()},{'passed','failed'})
    def test_reject_bad(self):
        p=passed();p['adapter']=[5140,123,1]
        with self.assertRaises(ValueError):canonical(p)
        p=passed();p['parity'][0]['same_vs_two_list_max']=float('nan')
        with self.assertRaises(ValueError):canonical(p)
        with self.assertRaises(ValueError):failure('raw private string',identity())
    def test_classify(self):
        self.assertEqual(classify({'error':'SDK hash mismatch: /private/path'}),'sdk_download_or_hash')
        self.assertEqual(classify({'error':'unknown /private/path'}),'unknown_backend')
class SupervisorTests(unittest.IsolatedAsyncioTestCase):
    async def test_report_and_supervisor_failure(self):
        reports=[]
        h=FSRBenchmark('/missing','deck',reports.append);h.ident=identity()
        async def failed(self):self.state='failed'
        with patch.object(HardwareBenchmark,'run',failed):await h.run()
        self.assertEqual(reports[0]['failure_code'],'supervisor_failed')
        self.assertEqual(h.report,reports[0])
    async def test_cancel_does_not_upload(self):
        reports=[];h=FSRBenchmark('/missing','deck',reports.append);h.ident=identity()
        async def cancelled(self):self.state='cancelled';raise asyncio.CancelledError
        with patch.object(HardwareBenchmark,'run',cancelled):
            with self.assertRaises(asyncio.CancelledError):await h.run()
        self.assertEqual(reports,[])
    async def test_child_result_enqueued(self):
        class Process:
            def __init__(self,r):
                self.stdout=asyncio.StreamReader()
                self.stdout.feed_data(('fsr_report_json='+json.dumps(r)+'\n').encode());self.stdout.feed_eof()
            async def wait(self):return 0
        for r in (passed(),dict(status='failed',failure_code='dispatch_failed',runtime_approved=False)):
            reports=[];h=FSRBenchmark('/missing','deck',reports.append);h.ident=identity();h.process=Process(r)
            await h.read_result()
            self.assertEqual(len(reports),1);self.assertEqual(reports[0]['status'],r['status'])
            self.assertEqual(reports[0]['test_id'],h.ident['test_id'])
