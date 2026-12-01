import base64,json,tempfile,unittest,urllib.error
from pathlib import Path
from benchmark_upload import BenchmarkOutbox,canonical,MODES,STAGES,EXPECTED_COMMIT,TARGET_REPO
def fixture():
    runs=[]
    for f in (4,2):
        for m in MODES:
            for i in range(2):
                v={"full":[1280,800],"low":[1280//f,800//f],"device_type":1,"warmup":5,"samples":30}
                for s in STAGES:v[s]={"min_ms":.1,"median_ms":.2,"p95_ms":.3,"max_ms":.4}
                runs.append({"factor":f,"mode":m,"device":"4098:123:456:789","metrics":v,"private_path":"/home/deck"})
    return {"schema":1,"commit":EXPECTED_COMMIT,"started_utc":"2026-12-01T18:00:00+00:00","kernel":"6.12.0-valve","software_test":False,"complete":True,"runs":runs,"skipped":{},"token":"must-not-upload"}
class Fake:
    def __init__(self):self.repo=TARGET_REPO;self.files={};self.fail=True
    def config(self):return {"repo":self.repo}
    def verify_private(self,cfg):return "main"
    def request(self,cfg,method,suffix,data=None):
        path=suffix.split("?")[0]
        if method=="GET":
            if path not in self.files:raise urllib.error.HTTPError("https://api.github.com",404,"missing",{},None)
            return {"type":"file","content":self.files[path]}
        if self.fail:raise TimeoutError()
        self.files[path]=data["content"];return {"content":{"path":path.removeprefix("/contents/")}}
class TestUpload(unittest.TestCase):
    def test_persistent_retry(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"out";a=BenchmarkOutbox(p);report=fixture();key=a.enqueue(report)
            s=Fake();s.repo="other/repo";self.assertFalse(a.send_one(s));s.repo=TARGET_REPO
            with self.assertRaises(TimeoutError):a.send_one(s)
            b=BenchmarkOutbox(p);self.assertEqual(len(b.pending()),1);s.fail=False
            self.assertTrue(b.send_one(s));self.assertFalse(b.send_one(s))
            raw=base64.b64decode(next(iter(s.files.values())));self.assertNotIn(b"must-not-upload",raw);self.assertNotIn(b"/home/deck",raw)
            self.assertEqual(len(json.loads(raw)["runs"]),20)
            self.assertEqual(b.enqueue(report),key);self.assertFalse(b.pending());self.assertEqual(b.status(True)["upload_state"],"uploaded")
    def test_reject_software_or_partial(self):
        r=fixture();r["software_test"]=True
        with self.assertRaises(ValueError):canonical(r)
        r=fixture();r["runs"].pop()
        with self.assertRaises(ValueError):canonical(r)
