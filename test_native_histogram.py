import unittest
from native_histogram import canonical,summarize,read_fixture_log
import json
def receipt(provider="3.1.6",source="native_dispatch"):
    c=[0]*35;c[0]=64;c[1]=60;c[2]=63;c[3+4]=60;c[19+2]=63
    return {"schema":"native-fsr-histogram-v1","source":source,"provider":provider,"depth_size":[96,64],"motion_size":[96,64],"grid":[8,8],"motion_scale":[1,1],"counters":c}
class HistogramTests(unittest.TestCase):
    def test_exact_counts(self):
        r=summarize([receipt(),receipt("2.3.4")])
        self.assertEqual(r["sample_count"],128);self.assertEqual(r["depth"]["invalid"],8);self.assertEqual(r["motion"]["invalid"],2)
        self.assertEqual(sum(r["motion"]["histogram"]),126)
        self.assertFalse(r["raw_buffer_uploaded"])
    def test_synthetic_never_game(self):
        p=receipt(source="synthetic_warp")
        with self.assertRaises(ValueError):canonical(p)
        with self.assertRaises(ValueError):summarize([p])
        self.assertEqual(summarize([p],"synthetic_warp")["source"],"synthetic_warp")
    def test_bad_counts_and_fields(self):
        for field,value in (("grid",[64,64]),("motion_scale",[0,1]),("depth_size",[True,2]),("provider","unknown"),("path","/private")):
            p=receipt();p[field]=value
            with self.assertRaises(ValueError):canonical(p)
        p=receipt();p["counters"][3]+=1
        with self.assertRaises(ValueError):canonical(p)
    def test_two_providers_required(self):
        lines=["NATIVE_HISTOGRAM "+json.dumps(receipt(v,"synthetic_warp")) for v in ("2.3.4","3.1.6")]
        self.assertEqual(len(read_fixture_log("\n".join(lines))),2)
        with self.assertRaises(ValueError):read_fixture_log("\n".join([lines[0]]*2))
if __name__=="__main__":unittest.main()
