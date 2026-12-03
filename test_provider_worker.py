import json,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from provider_trial_runner import execute,decode
from provider_trial_receipt import result,canonical

class WorkerTests(unittest.TestCase):
    def test_isolated_worker_rejects_bad_input_without_raw_trace(self):
        import provider_trial_worker
        p=subprocess.run([sys.executable,"-I","-u",provider_trial_worker.__file__],
                         input=b"not json /private/path",stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=10)
        self.assertNotEqual(p.returncode,0)
        self.assertEqual(p.stdout,b"provider_worker_stage=worker_input\n")
        self.assertEqual(p.stderr,b"")
        self.assertEqual(decode(p.stdout,p.returncode)["diagnostic"]["stage"],"worker_input")
    def test_success_and_failure_protocol(self):
        value=result("ok",2,"3.1.2")
        data=b"provider_worker_stage=worker_cleanup\nprovider_worker_result="+json.dumps(value).encode()+b"\n"
        self.assertEqual(decode(data,0),canonical(value))
        self.assertEqual(decode(data,1)["diagnostic"]["stage"],"worker_cleanup")
        self.assertEqual(decode(b"provider_worker_stage=worker_import\n",1)["diagnostic"]["stage"],"worker_import")
    def test_no_paths_or_arbitrary_stages(self):
        for raw in (b"provider_worker_stage=/private/path\n", b"a"*16385,b"provider_worker_stage=worker_cleanup\nprovider_worker_result={}\n"):
            r=decode(raw,0)
            self.assertEqual(r["diagnostic"]["stage"],"worker_protocol")
            self.assertNotIn("/private/path",json.dumps(r))
    def test_receipt_schema_independent_of_graphics_imports(self):
        import provider_trial_receipt
        p=subprocess.run([sys.executable,"-I","-c","import sys;sys.path.insert(0,sys.argv[1]);from provider_trial_receipt import result,canonical; assert canonical(result('ok',1))['status']=='passed'; assert 'fixed_provider_trial' not in sys.modules and 'game_provider_trial' not in sys.modules",str(Path(provider_trial_receipt.__file__).parent)],timeout=10)
        self.assertEqual(p.returncode,0)
    def test_worker_timeout_keeps_parent_alive(self):
        route=(Path("/tmp"),Path("/tmp"),Path("/tmp/proton"),"direct",Path("/tmp/probe"),{})
        with patch("provider_trial_runner.subprocess.run",side_effect=subprocess.TimeoutExpired("private",680)):
            r=execute(Path("/tmp/bundle"),Path("/tmp"),route,lambda:True)
        self.assertEqual(r["diagnostic"]["stage"],"worker_timeout")
