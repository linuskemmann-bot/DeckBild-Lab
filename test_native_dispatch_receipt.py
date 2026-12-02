import json,os,tempfile,unittest
from pathlib import Path
from native_dispatch_receipt import parse,read_receipt,SCHEMA,SCHEMA_V2,summarize
RUN="b"*32
def row(i=1):
    return {"schema":SCHEMA,"run_id":RUN,"sequence":i,"depth_size":[960,600],"motion_size":[960,600],"depth_format":41,"motion_format":34,"depth_state":2,"motion_state":2,"motion_scale":[1,-1],"provider_rc":0}
def temporal_row(i=1):
    return {**row(i),"schema":SCHEMA_V2,"temporal":{"render_size":[960,600],"upscale_size":[1280,800],"color_format":5,"output_format":5,"dispatch_flags":0,"optional_buffers_mask":3,"jitter":[.25,-.25],"engine_frame_ms":20,"pre_exposure":1,"camera_near":.1,"camera_far":None,"vertical_fov_rad":1,"viewspace_to_meters":1,"sharpness":.5,"history_reset":False,"sharpening_enabled":True}}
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
    def test_temporal_and_old_schema_compatible(self):
        self.assertEqual(parse(line(row())+line(temporal_row(2)),RUN),[row(),temporal_row(2)])
    def test_temporal_bounds_and_unknown_fields(self):
        for change in ({"jitter":[float("inf"),0]},{"optional_buffers_mask":8},{"upscale_size":[0,1]},{"history_reset":1},{"raw_color":"pixels"},{"vertical_fov_rad":4}):
            p=temporal_row();p["temporal"].update(change)
            with self.assertRaises(ValueError):parse(line(p),RUN)
    def test_unspecified_output_and_missing_optional(self):
        p=temporal_row();p["temporal"].update(upscale_size=[0,0],pre_exposure=None,camera_far=None)
        self.assertEqual(parse(line(p),RUN),[p])
    def test_summary_does_not_infer_unsampled_resets_or_buffers(self):
        a,b=temporal_row(1),temporal_row(2)
        b["temporal"].update(history_reset=True,optional_buffers_mask=4,jitter=[None,0],engine_frame_ms=22)
        result=summarize([a,b],RUN)
        self.assertEqual(result["dispatch_samples"],2)
        self.assertEqual(result["history_reset_samples"],1)
        self.assertEqual(result["optional_buffer_samples"],{"exposure":1,"reactive":1,"transparency":1})
        self.assertEqual(result["scalars"]["engine_frame_ms"],{"n":2,"min":20,"max":22,"mean":21})
        self.assertEqual(result["scalars"]["camera_far"]["n"],0)
        self.assertEqual(result["jitter_x"]["n"],1)
        self.assertFalse(result["gpu_contents_verified"])
    def test_bounded_record_count(self):
        with self.assertRaises(ValueError):parse(b"".join(line(row(i)) for i in range(1,66)),RUN)
if __name__=="__main__":unittest.main()
