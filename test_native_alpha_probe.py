"""Review-only package and scalar receipt denial tests."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import native_alpha_probe_package as pkg
from native_alpha_probe import canonical

class Receipt(unittest.TestCase):
    def setUp(self):
        self.r={"schema":"lab-native-alpha-probe-v1","status":"passed","runtime_approved":False,"physical_game_approved":False,
            "physical_hardware_attested":False,"archive_sha256":pkg.ARCHIVE_SHA,"adapter":{"vendor":4098,"device":1234,"software_flag":0},
            "pci_id_corroborated":True,"proton":"experimental","strategy":"runtime","model_ms":1.5,"within_2ms":True,
            "changed_pixels":100,"mean_rgb_delta":.001,"max_rgb_delta":.01,"last_reset_bit_exact":True}
    def test_pass(self):self.assertEqual(canonical(self.r),self.r)
    def test_overbudget(self):
        self.r.update(model_ms=8,within_2ms=False);self.assertEqual(canonical(self.r),self.r)
    def test_denials(self):
        for k,v in (("runtime_approved",True),("physical_game_approved",True),("physical_hardware_attested",True),("within_2ms",False),
                    ("model_ms",float("nan")),("pci_id_corroborated",False),("changed_pixels",0),("last_reset_bit_exact",False),
                    ("proton","custom"),("archive_sha256","other"),("raw_log","forbidden")):
            with self.subTest(k=k),self.assertRaises(ValueError):canonical(dict(self.r,**{k:v}))
    def test_failure(self):
        r={k:self.r[k] for k in ("schema","status","runtime_approved","physical_game_approved","physical_hardware_attested","archive_sha256")}
        r.update(status="failed",failure_code="control_failed");self.assertEqual(canonical(r),r)
        with self.assertRaises(ValueError):canonical(dict(r,failure_code="/home/user/private"))
class Package(unittest.TestCase):
    def test_paths(self):
        for n in ("../escape.dll","fixture/../escape.dll","/fixture/a.dll","fixture\\a.dll","fixture/./a.dll","fixture/a.exe","fixture//a.dll"):
            self.assertFalse(pkg.valid_name(n),n)
    def test_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);z=root/"review.zip"
            import hashlib
            files={n:hashlib.sha256(b"test").hexdigest() for n in pkg.REQUIRED}
            m=dict(schema="native-alpha-hardware-review-package-v1",runtime_approved=False,physical_game_approved=False,
                   qualified_software_run=pkg.RUN,source_artifact=pkg.SOURCE,caller_revision=pkg.CALLER,dll_revision=pkg.DLL,files=files)
            def make(extra=None):
                with zipfile.ZipFile(z,"w") as a:
                    a.writestr("package-manifest.json",json.dumps(m))
                    for n in files:a.writestr(n,b"test")
                    if extra:a.writestr(extra,b"malicious")
            def attempt(out):
                with patch.object(pkg,"ARCHIVE_SHA",pkg.digest(z)),patch.object(pkg,"ARCHIVE_SIZE",z.stat().st_size):
                    return pkg.stage(z,root/out)
            make();self.assertEqual(attempt("valid"),m)
            make("../evil")
            with self.assertRaises(ValueError):attempt("invalid")
            self.assertFalse((root/"evil").exists())
            make()
            with self.assertRaises(ValueError):pkg.stage(z,root/"untrusted")
if __name__=="__main__":unittest.main(verbosity=2)
