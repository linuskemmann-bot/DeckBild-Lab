import tempfile,unittest
from pathlib import Path
from fsr_gpu_timing import rows,inputs,TARGETS,SIZES,load
class TimingTests(unittest.TestCase):
    def raw(self,mode="same-on"):
        return b"".join(f"gpu_timing_frame={i} frequency=1000000 model_ticks={12 if mode=='same-on' else 0} fsr_ticks=30 readback_ticks=5 total_ticks={47 if mode=='same-on' else 35}\n".encode() for i in range(6))+f"gpu_timing_cache_entries={4 if mode=='same-on' else 1}\n".encode()
    def test_exact_ticks(self):
        for m in ("same-on","bypass"):self.assertEqual(len(rows(self.raw(m),m)),6)
    def test_reject_bad_evidence(self):
        a=self.raw()
        for bad in (a.replace(b"frequency=1000000",b"frequency=0"),a.replace(b"total_ticks=47",b"total_ticks=46"),a.replace(b"frame=5",b"frame=4"),a.replace(b"cache_entries=4",b"cache_entries=5"),a.replace(b"model_ticks=12",b"model_ticks=0")):
            with self.assertRaises(ValueError):rows(bad,"same-on")
    def test_deterministic_inputs(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);inputs(p/"a",96,64);inputs(p/"b",96,64)
            self.assertEqual(len(list((p/"a").iterdir())),20)
            for x in (p/"a").iterdir():
                self.assertEqual(x.read_bytes(),(p/"b"/x.name).read_bytes())
            self.assertEqual((p/"a/frame-0-color.f32").stat().st_size,96*64*16)
            with self.assertRaises(ValueError):inputs(p/"bad",1280,800)
    def test_target_extents(self):
        self.assertEqual({(w*2,h*2) for w,h in TARGETS},{(1280,800),(1120,1080),(1600,900)})
        self.assertTrue(all(w%2==h%2==0 and (w,h) in SIZES for w,h in TARGETS))
        self.assertNotIn((1120,1080),SIZES)
    def test_exact_output_extent(self):
        # Sparse file, no need to allocate GPU or generate large fixture in unit test.
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"output.f32"
            with p.open("wb") as f:f.truncate(1120*1080*16-4)
            with self.assertRaises(ValueError):load(p,560,540)
            with p.open("wb") as f:f.truncate(1600*900*16-4)
            with self.assertRaises(ValueError):load(p,800,450)
