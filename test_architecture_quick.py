import hashlib,json,os,tempfile,unittest
from pathlib import Path
from hardware_benchmark_child import ARCH_MODELS,ARCH_ORDER,ARCH_FILES,ARCH_COMMIT,ARCH_STAGES,ARCH_HASHES,stage_architecture,canonical_architecture
from unittest.mock import patch
from benchmark_upload import canonical,encode
from hardware_benchmark import HardwareBenchmark

def fixture():
    rows=[]
    for n in ARCH_ORDER:
        w,d,f,p=ARCH_MODELS[n]
        v={"width":w,"depth":d,"factor":f,"parameters":p,"full":[1280,800],"vendor_id":4098,"device_id":5173,"device_type":1,"hardware_mode":True,"enabled":True,"samples":20,"owned_buffer_image_allocation_bytes":12000000}
        for s in ARCH_STAGES:v[s]={"median_ms":.2,"p95_ms":.4}
        rows.append({"model":n,"model_sha256":ARCH_HASHES[n],"metrics":v,"private_path":"/home/deck"})
    return {"schema":2,"commit":ARCH_COMMIT,"started_utc":"2026-12-02T09:00:00+00:00","kernel":"7.2.7-valve","software_test":False,"complete":True,"runs":rows,"token":"not-uploaded"}

class TestQuick(unittest.TestCase):
    def test_canonical(self):
        r=fixture();v=canonical(r);self.assertEqual(len(v["runs"]),8);self.assertTrue(v["standalone_only"]);self.assertEqual(len(v["summary"]),4);self.assertEqual(encode(r),encode(v));self.assertNotIn(b"not-uploaded",encode(r));self.assertNotIn(b"/home/deck",encode(r))
    def test_bad_device(self):
        r=fixture();r["runs"][0]["metrics"]["vendor_id"]=65541
        with self.assertRaises(ValueError):canonical(r)
    def test_bad_repeat(self):
        r=fixture();r["runs"].pop()
        with self.assertRaises(ValueError):canonical(r)
    def test_bad_model_hash(self):
        r=fixture();r["runs"][-1]["model_sha256"]="0"*64
        with self.assertRaises(ValueError):canonical(r)
    def test_wrong_grid(self):
        r=fixture();r["runs"][2]["metrics"]["factor"]=4
        with self.assertRaises(ValueError):canonical(r)
    def test_invalid_timing(self):
        r=fixture();r["runs"][0]["metrics"]["total"]["p95_ms"]=float("nan")
        with self.assertRaises(ValueError):canonical(r)
    def test_bad_commit(self):
        r=fixture();r["commit"]="wrong"
        with self.assertRaises(ValueError):canonical(r)
    def test_stage(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/"src";src.mkdir();rows=[]
            for n in sorted(ARCH_FILES):
                if n=="COMMIT.txt":data=(ARCH_COMMIT+"\n").encode()
                elif n.endswith(".f32"):data=bytes(ARCH_MODELS[n[:-4]][3]*4)
                elif n.endswith(".json"):
                    w,d,f,p=ARCH_MODELS[n[:-5]];data=json.dumps({"width":w,"depth":d,"factor":f,"parameters":p,"runtime_approved":False,"sha256":hashlib.sha256(bytes(p*4)).hexdigest()}).encode()
                else:data=n.encode()
                (src/n).write_bytes(data);rows.append(hashlib.sha256(data).hexdigest()+"  "+n)
            (src/"SHA256SUMS").write_text("\n".join(rows)+"\n")
            self.assertTrue(HardwareBenchmark(src,"deck").ready())
            # Test fixture contains zero weights, not the frozen production hashes.
            # Unpatched verification must reject the otherwise internally valid fixture.
            with self.assertRaises(ValueError):stage_architecture(src,root/"unapproved")
            fake={n:hashlib.sha256(bytes(v[3]*4)).hexdigest() for n,v in ARCH_MODELS.items()}
            with patch.dict(ARCH_HASHES,fake,clear=True):
                stage_architecture(src,root/"out");self.assertEqual((root/"out"/"factorial-bench").stat().st_mode&0o777,0o700)
                (src/"w32_f2.f32").write_bytes(b"bad")
                with self.assertRaises(ValueError):stage_architecture(src,root/"bad")
