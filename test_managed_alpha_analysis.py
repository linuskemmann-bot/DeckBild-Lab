import copy,unittest
from game_observation import reduce
from test_fixed_measurement import A,B,L,S,D
from fixed_report import encode,render_inputs
from managed_alpha_analysis import assess_managed,logical_payload
from analyze_measurement import analyze

def receipt(lines=(A,B,L,S,D),transport=None,scale="fsr3"):
    obs=reduce(("\n".join(lines)+"\n").encode()) if lines else None
    d={"duration_s":120,"segments":[],"segments_total":0,"performance_status":"missing",
       "observation_status":"partial" if obs else "missing","observation":obs}
    if transport is not None:d["observation_transport"]=transport
    d["render_inputs"]=render_inputs(d)
    p={"app_id":292030,"api":"unknown","scale":scale,"fg":"off" if scale=="fsr3" else "unknown"}
    stages={"environment":{"status":"passed","reason":"ok","data":{"lab_version":"0.4.47","bridge_protocol":1,"requested_profile":p,"hardware":{}}},
            "hardware":{"status":"blocked","reason":"game_running","data":None},
            "fsr":{"status":"blocked","reason":"game_running","data":None},
            "gameplay":{"status":"partial","reason":"gameplay_incomplete" if obs else "bridge_failed","data":d}}
    return {"schema":"deckbild-fixed-measurement-v1","run_id":"a"*32,"started_unix":100,"finished_unix":220,
            "stages":stages,"runtime_approved":False,"execution":False,"summary":{k:v["status"] for k,v in stages.items()}}

class ManagedAlphaTests(unittest.TestCase):
    def test_exact_package_schema_and_missing_managed_route(self):
        r=receipt(())
        encode(r);a=analyze(r)
        self.assertEqual(a["next_gate"],"managed_observation_delivery")
        self.assertEqual(a["managed_alpha"]["reason"],"bridge_failed")
        self.assertEqual(a["managed_alpha"]["backend_candidates"],0)
        self.assertFalse(a["gpu_execution_verified"])
    def test_swapped_camera_half_color_and_motion_candidate_only(self):
        r=receipt(transport={"source":"retained_checkpoint","cache":"saved","attempts":2})
        encode(r);a=analyze(r);m=a["managed_alpha"]
        self.assertEqual(m["backend_candidates"],1)
        self.assertEqual(m["detail_candidates"],1)
        self.assertEqual(m["max_candidate_logical_bytes"],logical_payload(640,400))
        self.assertEqual(m["next_gate"],"managed_owner_semantics_and_lifetime")
        self.assertEqual(a["inputs"]["motion"]["candidate_route"],"managed_ffx")
        self.assertFalse(m["streams_joined"]);self.assertFalse(m["runtime_approved"])
        self.assertEqual(m["format_combinations"][0]["motion_dxgi"],34)
    def test_independent_streams_never_join(self):
        r=receipt((A,D.replace("feature_frame=12","feature_frame=20")))
        a=analyze(r)["managed_alpha"]
        self.assertEqual(a["backend_candidates"],1);self.assertEqual(a["detail_candidates"],1)
        self.assertFalse(a["streams_joined"])
        self.assertFalse(a["execution"])
        self.assertIn("sealed_binding_restore",a["required_owner_proof"])
    def test_conflicting_state_color_context_and_provider(self):
        r=receipt((A.replace("color_state=4","color_state=1"),D.replace("provider=3.1.6","provider=3.1.5").replace("context_flags=8","context_flags=264")))
        a=analyze(r)["managed_alpha"]
        self.assertEqual(a["backend_issues"],{"declared_states":1})
        self.assertEqual(a["detail_issues"],{"color_or_context_flags":1,"provider_version":1})
        self.assertEqual(a["next_gate"],"managed_descriptor_compatibility")
    def test_stock_route_does_not_inherit_managed_claim(self):
        a=analyze(receipt((),scale="stock"))
        self.assertEqual(a["managed_alpha"]["status"],"not_applicable")
        self.assertEqual(a["next_gate"],"isolated_exact_game_provider")
    def test_checkpoint_remains_partial(self):
        r=receipt(transport={"source":"retained_checkpoint","cache":"saved","attempts":1})
        r["stages"]["gameplay"]["data"]["observation_status"]="passed"
        with self.assertRaises(ValueError):encode(r)

    def test_typeless_depth_is_only_conditional_candidate(self):
        r=receipt((A.replace("depth_fmt=41","depth_fmt=39"),D))
        encode(r);a=analyze(r);m=a["managed_alpha"]
        self.assertEqual(m["backend_candidates"],0)
        self.assertEqual(m["conditional_depth_candidates"],1)
        self.assertEqual(m["backend_issues"],{})
        self.assertIn("verified_r32_float_depth_view",m["required_owner_proof"])
        self.assertEqual(m["next_gate"],"managed_depth_view_and_owner_proof")
        self.assertFalse(m["runtime_approved"]);self.assertFalse(m["execution"])
        self.assertFalse(m["streams_joined"])

    def test_packed_depth_stencil_remains_unsupported(self):
        m=analyze(receipt((A.replace("depth_fmt=41","depth_fmt=45"),D)))["managed_alpha"]
        self.assertEqual(m["backend_issues"],{"depth_format":1})
        self.assertEqual(m["conditional_depth_candidates"],0)
        self.assertEqual(m["next_gate"],"managed_descriptor_compatibility")
