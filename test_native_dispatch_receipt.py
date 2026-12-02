import json,os,tempfile,unittest
from pathlib import Path
from native_dispatch_receipt import parse,read_receipt,SCHEMA
RUN="b"*32
def row(i=1):
    return {"schema":SCHEMA,"run_id":RUN,"sequence":i,"depth_size":[960,600],"motion_size":[960,600],"depth_format":41,"motion_format":34,"depth_state":2,"motion_state":2,"motion_scale":[1,-1],"provider_rc":0}
def line(x):return json.dumps(x).encode()+b"\n"
class ReceiptTests(unittest.TestCase):
    def test_valid_and_torn_tail(self):
        self.assertEqual(parse(line(row())+line(row(2))+b'{"interrupted":',RUN),[row(),row(2)])
    def test_foreign_run_and_duplicates_rejected(self):
        for raw in (line({**row(),"run_id":"c"*32}),line(row())+line(row()),line(row(2))):
            with self.assertRaises(ValueError):parse(raw,RUN)
    def test_unknown_and_nan_rejected(self):
        for change in ({"pointer":1},{"motion_scale":[float("nan"),1]},{"depth_size":[0,1]},{"provider_rc":1}):
            with self.assertRaises(ValueError):parse(line({**row(),**change}),RUN)
    def test_no_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);target=folder/"other";target.write_bytes(line(row()))
            path=folder/(".deckbild-native-"+RUN+".jsonl");path.symlink_to(target)
            with self.assertRaises(OSError):read_receipt(folder,RUN,os.geteuid())
            path.unlink();path.write_bytes(line(row()))
            self.assertEqual(read_receipt(folder,RUN,os.geteuid()),[row()])
    def test_bounded_record_count(self):
        with self.assertRaises(ValueError):parse(b"".join(line(row(i)) for i in range(1,66)),RUN)
if __name__=="__main__":unittest.main()
