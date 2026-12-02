import unittest,copy
from semantic_evidence import tags,hist,summarize_tags,ROLES,constants
def batch():
    return {"schema":"semantic-tag-batch-v1","source":"native_streamline","command_buffer_present":True,"rejected":0,"rows":[{"role":i,"lifecycle":1,"size":[960,600],"format":10,"state":64,"extent":[0,0,0,0],"present":True,"removed":False} for i in range(73)]}
def histogram():
    c=[0]*69;c[0]=64;c[1]=64;c[5+4]=64
    return {"schema":"semantic-channel-histogram-v1","source":"native_gpu","role":6,"channels":1,"encoding":0,"size":[1280,800],"grid":[8,8],"counters":c}
class Test(unittest.TestCase):
    def test_all_roles(self):
        r=summarize_tags([batch()])
        self.assertEqual(len(r["roles"]),73);self.assertEqual(r["roles"]["Normals"]["present_samples"],1)
        self.assertFalse(r["gpu_contents_verified"])
    def test_fixture_not_game(self):
        b=batch();b["source"]="synthetic_sdk_fixture"
        with self.assertRaises(ValueError):tags(b)
        self.assertEqual(tags(b,"synthetic_sdk_fixture"),b)
        h=histogram();h["source"]="synthetic_warp"
        with self.assertRaises(ValueError):hist(h)
        self.assertEqual(hist(h,"synthetic_warp"),h)
    def test_missing_size_not_fabricated(self):
        b=batch();b["rows"][5]["size"]=[0,0]
        self.assertEqual(summarize_tags([b])["roles"]["Normals"]["dimensions"],[])
    def test_removed_not_present(self):
        b=batch();b["rows"][7].update(size=[0,0],format=0,state=0,present=False,removed=True)
        s=summarize_tags([b])["roles"]["Albedo"]
        self.assertEqual((s["present_samples"],s["removed_samples"]),(0,1))
    def test_invalid_bounds_and_privacy(self):
        for change in ({"role":73},{"size":[0,1]},{"extent":[0,900,100,100]},{"present":False},{"pointer":1}):
            b=batch();b["rows"][0].update(change)
            with self.assertRaises(ValueError):tags(b)
        for change in ({"channels":0},{"role":73},{"grid":[64,65]},{"format":"raw"},{"encoding":3}):
            h=histogram();h.update(change)
            with self.assertRaises(ValueError):hist(h)
    def test_histogram_conservation(self):
        h=histogram();self.assertEqual(hist(h),h)
        h["counters"][9]-=1
        with self.assertRaises(ValueError):hist(h)
    def test_constants_abi_and_nullable_fields(self):
        p={"schema":"semantic-constants-v1","source":"native_streamline","version":2,
           "near":.125,"far":1000,"fov":1,"aspect":1.6,"invalid_motion":None,"depth_separation":40,
           "jitter":[.25,-.5],"motion_scale":[1/960,1/600],"pinhole":[None,None],
           "matrices":[[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1],None,None,None,None],
           "flags":[1,1,2,0,0,0,0]}
        self.assertEqual(constants(p),p)
        for changes in ({"version":1},{"matrices":[[1],None,None,None,None]},{"jitter":[float("inf"),0]},{"flags":[3]*7},{"source":"synthetic_sdk_fixture"}):
            with self.assertRaises(ValueError):constants({**p,**changes})
        self.assertEqual(constants({**p,"version":1,"depth_separation":None})["version"],1)
if __name__=="__main__":unittest.main()
