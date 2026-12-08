"""Next comparison: strict scalar receipts bound to current specialization.

Use independent qualified controls and exact full-frame hashes for every
variant; never treat profiling or a faster single frame as game approval.
"""
from pathlib import Path
from native_alpha_comparison import require,verified_report,compare_reports,canonical as legacy_canonical,failure as legacy_failure
from native_alpha_next_review import CURRENT_SHA,PACK_STEM_SHA,TILE_SHA,PROFILE_SHA,stage_current_pack_stem,stage_current_tile,stage_current_profile
from native_stage_timing_receipt import read_stage_timing,same_total
PINS={"pack_stem":PACK_STEM_SHA,"tile":TILE_SHA,"profile":PROFILE_SHA}
ORDER=("pack_stem","tile","profile")
SCHEMA="lab-native-alpha-next-variant-v1"
def from_legacy(variant,r,detail=None):
    r=legacy_canonical(r)
    result={k:v for k,v in r.items() if k not in ("schema","overlay_sha256","baseline_model_ms","fused_model_ms","baseline_within_2ms","fused_within_2ms")}
    result.update(schema=SCHEMA,variant=variant,reference_overlay_sha256=CURRENT_SHA,overlay_sha256=PINS[variant])
    if r["status"]!="failed":
        result.update(reference_model_ms=r["baseline_model_ms"],candidate_model_ms=r["fused_model_ms"],
                      reference_within_2ms=r["baseline_within_2ms"],candidate_within_2ms=r["fused_within_2ms"])
    if variant=="profile" and r["status"]=="passed":result["timing"]=same_total(detail,r["fused_model_ms"])
    else:require(detail is None,"timing on unqualified profile")
    return result
def canonical(variant,r):
    require(type(r) is dict and r.get("schema")==SCHEMA and r.get("variant")==variant and r.get("reference_overlay_sha256")==CURRENT_SHA and r.get("overlay_sha256")==PINS[variant],"variant identity")
    from native_alpha_comparison import OVERLAY_SHA
    old={k:v for k,v in r.items() if k not in ("schema","variant","reference_overlay_sha256","overlay_sha256","reference_model_ms","candidate_model_ms","reference_within_2ms","candidate_within_2ms","timing")}
    old.update(schema="lab-native-alpha-comparison-v1",overlay_sha256=OVERLAY_SHA)
    if r.get("status")!="failed":
        old.update(baseline_model_ms=r["reference_model_ms"],fused_model_ms=r["candidate_model_ms"],
                   baseline_within_2ms=r["reference_within_2ms"],fused_within_2ms=r["candidate_within_2ms"])
    result=from_legacy(variant,old,r.get("timing"))
    require(set(result)==set(r),"variant schema")
    return result
def failure(variant,code):return from_legacy(variant,legacy_failure(code))
def run_variant(variant,root,base,package,overlay,verify,reference,devices,idle,run_mode,steam,exe,strategy,env):
    root,base,package=map(Path,(root,base,package))
    phase="baseline_invalid"
    try:
        a=verified_report(reference)
        require(a["device"] in devices and verify.verify(root)==reference,"reference integrity")
        phase="not_idle";require(idle(),"not idle")
        phase="overlay_invalid";candidate=root/(variant+"-package")
        stage={"pack_stem":stage_current_pack_stem,"tile":stage_current_tile,"profile":stage_current_profile}[variant]
        stage(overlay,base,package,candidate)
        results=root/(variant+"-results");results.mkdir(mode=0o700)
        phase="not_idle";require(idle(),"not idle before control")
        phase="control_failed";require(run_mode(results,candidate,"bypass",steam,exe,strategy,env)==0,"candidate control failed")
        phase="control_invalid";adapter,_=verify.receipts(results/"bypass/stdout.log","bypass")
        require(adapter==a,"candidate adapter mismatch")
        for i in range(3):verify.read_frame(results/"bypass"/f"out-{i}.f32")
        phase="not_idle";require(idle(),"not idle before probe")
        phase="probe_failed";require(run_mode(results,candidate,"probe",steam,exe,strategy,env)==0,"candidate probe failed")
        phase="not_idle";require(idle(),"not idle after probe")
        phase="probe_invalid";verified=verify.verify(results)
        comp=compare_reports(reference,verified,devices)
        detail=read_stage_timing(results,verified,devices) if variant=="profile" and comp["status"]=="passed" else None
        return from_legacy(variant,comp,detail)
    except Exception:
        return failure(variant,phase)
