import unittest
from paired_gpu_summary import summarize
class Test(unittest.TestCase):
    def test_exact(self):
        c=[0]*45;c[:4]=[256]*4;c[4]=256*16384;c[5]=256*160
        c[6]=16384;c[7]=65535-16384;c[8]=160;c[13]=256;c[27]=256
        c[41]=256*96;c[44]=256*128
        r=summarize(c,[16,16])
        self.assertAlmostEqual(r["depth_mean"],.25,places=4)
        self.assertEqual(r["motion_mean_px"],5)
        self.assertEqual(r["motion_mean_xy_px"],[3,-4])
        self.assertFalse(r["raw_buffer_captured"])
        for i in (0,3,13,27,6,8):
            bad=c.copy();bad[i]=2**32-1
            with self.assertRaises(ValueError):summarize(bad,[16,16])
    def test_invalid_is_not_zero(self):
        c=[0]*45;c[0]=256
        r=summarize(c,[16,16])
        self.assertIsNone(r["depth_mean"]);self.assertIsNone(r["motion_mean_px"])
if __name__=="__main__":unittest.main()
