import copy,unittest
from runtime_identity_schema import canonical,qualified
RUN="a"*32
def receipt():
    return {"schema":"deckbild-module-identity-v1","run_id":RUN,
        "witness":{"schema":"deckbild-live-identity-v1","status":"matched_revision","revision":"b"*40,"matched":True,"witnesses":1,"malformed":0,"stale":0,"loaded_bytes_verified":False,"runtime_approved":False},
        "module":{"status":"matched_backing_file","file_digest_matched":True,"executable_mapping_matched":True,"loaded_bytes_verified":False},
        "corroborated":True,"loaded_bytes_verified":False,"runtime_approved":False}
class Identity(unittest.TestCase):
    def test_exact(self):self.assertTrue(qualified(receipt(),RUN))
    def test_other_run(self):self.assertFalse(qualified(receipt(),"c"*32))
    def test_missing(self):self.assertFalse(qualified(None,RUN))
    def test_wrong_revision(self):
        r=receipt();r["witness"].update(status="wrong_revision",matched=False);r["corroborated"]=False
        self.assertEqual(canonical(r,RUN),r);self.assertFalse(qualified(r,RUN))
    def test_unmapped(self):
        r=receipt();r["module"].update(status="mapping_unconfirmed",executable_mapping_matched=False);r["corroborated"]=False
        self.assertEqual(canonical(r,RUN),r);self.assertFalse(qualified(r,RUN))
    def test_forged_corroboration(self):
        r=receipt();r["witness"].update(status="missing",matched=False,revision=None,witnesses=0)
        self.assertFalse(qualified(r,RUN))
    def test_claims_rejected(self):
        for k in ("loaded_bytes_verified","runtime_approved"):
            r=receipt();r[k]=True
            self.assertFalse(qualified(r,RUN))
    def test_extra_fields(self):
        r=receipt();r["module"]["path"]="/private"
        self.assertFalse(qualified(r,RUN))
    def test_report_field(self):
        from test_live_readback import data, RUN as FIXTURE_RUN
        from live_readback_schema import empty
        from gameplay_acceptance import evaluate
        from fixed_report import gameplay,render_inputs
        self.assertEqual(FIXTURE_RUN,RUN)
        d=data();d.update(live_readback_status="empty",live_readback_evidence=empty(RUN))
        d["render_inputs"]=render_inputs(d);d["input_acceptance"]=evaluate(d,RUN)
        d["runtime_identity"]=receipt();gameplay(d)
        d["runtime_identity"]["corroborated"]=False
        with self.assertRaises(ValueError):gameplay(d)
if __name__=="__main__":unittest.main(verbosity=2)
