import json,unittest,tempfile,os
from pathlib import Path
from semantic_evidence import interval
from semantic_session_receipt import parse
from native_session_host import HostSession
from native_render_evidence import summarize
from test_semantic_evidence import batch
from test_native_dispatch_receipt import row,line,RUN
def sample():
    return {"schema":"semantic-tag-interval-v1","source":"native_streamline","successful_calls":74,"rejected_tags":0,"contention_drops":None,"camera_samples":0,"camera":None,"roles":[{"role":r["role"],"present_tags":1,"removed_tags":int(r["role"]==7),"last":r} for r in batch()["rows"]]}
def record(i=1,t=5000):
    return {"schema":"native-semantic-session-v1","run_id":RUN,"sequence":i,"offset_ms":t,"sample":sample()}
class Intervals(unittest.TestCase):
    def test_all_roles_and_torn_tail(self):
        r=record();self.assertEqual(parse(line(r)+b'{"torn":',RUN),[{"offset_ms":5000,"sample":sample()}])
        self.assertEqual(len(interval(sample())["roles"]),73)
    def test_reject_future_schema_foreign_session_duplicates(self):
        for changes in ({"run_id":"c"*32},{"sequence":2},{"offset_ms":-1}):
            with self.assertRaises(ValueError):parse(line({**record(),**changes}),RUN)
        with self.assertRaises(ValueError):parse(line(record())+line(record(2)),RUN)
        with self.assertRaises(ValueError):parse(line(record()).replace(b'"sequence": 1',b'"sequence": 1, "sequence": 1'),RUN)
    def test_reject_wrong_role_and_coverage(self):
        for change in ({"contention_drops":0},{"successful_calls":0},{"camera_samples":1},{"source":"synthetic_sdk_fixture"}):
            with self.assertRaises(ValueError):interval({**sample(),**change})
        s=sample();s["roles"][0]["last"]["role"]=1
        with self.assertRaises(ValueError):interval(s)
    def test_host_merges_both_streams_and_freezes(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with HostSession(root,RUN,os.geteuid(),lambda:True) as s:
                s.begin(True)
                (root/s.filename).write_bytes(line(row()))
                (root/s.semantic_filename).write_bytes(line(record()))
                report=s.stop()
                v=summarize(report,RUN)
                self.assertEqual(v["ffx"]["dispatch_samples"],1)
                self.assertEqual(len(v["semantic"]["roles"]),73)
                self.assertEqual(v["semantic"]["roles"]["Albedo"]["removed_samples"],1)
                self.assertEqual(v["semantic"]["intervals"],1)
                self.assertFalse(v["independent_gpu_execution_verified"])
if __name__=="__main__":unittest.main()
