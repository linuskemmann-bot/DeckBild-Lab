"""Read-only assessment of the managed OptiScaler metadata streams.

DXGI IDs, not FFX surface-format enums. Independently sampled streams are
never joined (not even by matching feature_frame). No positive owner proof,
native identity, resource contents, queue state or execution can result.
"""
from collections import Counter
import math
from game_observation import BACKEND,DETAILS,STAGES
from observation_sync import encode

# Pinned FFX SDK create-context bits allowed by runway-ffx-input.h.
ALLOWED_CONTEXT=1|4|8|16|32|64|128
REQUIRED=("actual_scene_encoding","pre_ui_boundary","native_frame_identity",
          "actual_resource_states","serialized_owner","sealed_binding_restore",
          "matched_queue_submission","fence_and_reset_retirement")

def logical_payload(w,h):
    # Same conservative logical byte budget as the C++ render plan:
    # full FP32 correction + scratch and two private FP32 history snapshots.
    p=w*h;low=(w//2)*(h//2)
    return (low*11+p*4)*4+low*16*2*4+p*3*4+p*16+p*20*2

def backend_issues(row):
    issues=[]
    w,h=row["render"];tw,th=row["target"];p=w*h;low=(w//2)*(h//2)
    if not (4<=w<=1600 and 4<=h<=1080 and p<=1280*800 and low>0 and
            (low*16+127)//128<=65535 and (p*3+127)//128<=65535 and
            w<=tw<=1600 and h<=th<=1080):issues.append("render_plan")
    if row["color_size"]!=row["render"] or row["depth_size"]!=row["render"] or row["motion_size"]!=row["render"] or row["output_size"]!=row["target"]:
        issues.append("texture_geometry")
    if row["color_fmt"] not in (2,10):issues.append("color_format")
    # R32_TYPELESS is a conditional candidate only; the log cannot prove the
    # actual DSV flags, plane count or the owner-authorized R32_FLOAT SRV.
    if row["depth_fmt"] not in (39,41):issues.append("depth_format")
    if row["motion_fmt"] not in (16,34):issues.append("motion_format")
    if row["output_fmt"] not in (2,10):issues.append("output_format")
    if not row["declared_read"] or [row["color_state"],row["depth_state"],row["motion_state"],row["output_state"]]!=[4,4,4,2]:
        issues.append("declared_states")
    if not row["direct_list"] or not row["device_ok"]:issues.append("command_list_or_device")
    if not row["fg_config_off"]:issues.append("frame_generation")
    if row["extension_chain"]:issues.append("extension_chain")
    if not 1/1024<=row["pre_exposure"]<=1024:issues.append("pre_exposure")
    if any(v==0 for v in row["motion_scale"]):issues.append("motion_scale")
    return issues

def detail_issues(row):
    issues=[]
    if row["provider"]!=[3,1,6]:issues.append("provider_version")
    flags=row["context_flags"]
    if flags&~ALLOWED_CONTEXT or row["dispatch_flags"]!=0:issues.append("color_or_context_flags")
    first,second,fov,scale=row["camera"]
    if not row["camera_finite"] or not all(math.isfinite(x) for x in (first,second,fov,scale)) or not(0<first and 0<second and first!=second and 0<fov<=math.pi and scale>=0):
        issues.append("camera_values")
    else:
        n=min(first,second)*(scale or 1)
        f=max(first,second)*(scale or 1)
        if not (0<n<=3.402823466e38) or not flags&16 and not(n<f<=3.402823466e38):issues.append("camera_values")
    # Texture shape tuple: mips, array size, samples, dimension.
    if any(row[k]!=[1,1,1,3] for k in ("color_shape","depth_shape","motion_shape","output_shape")):issues.append("texture_shape")
    if row["output_scaling"]:issues.append("additional_output_scaling")
    if row["custom_exposure"]:issues.append("custom_exposure")
    if row["sharpening"]:issues.append("additional_sharpening")
    if row["overlay_possible"]:issues.append("overlay_possible")
    return issues

def assess_managed(game,profile,reason=None):
    selected=profile.get("scale") in ("fsr3","fsr4") and profile.get("fg")=="off"
    out={"selected":selected,"status":"not_applicable" if not selected else "not_reported",
         "reason":reason if selected else None,"transport":game.get("observation_transport"),
         "samples":{},"backend_candidates":0,"conditional_depth_candidates":0,"detail_candidates":0,
         "backend_issues":{},"detail_issues":{},"format_combinations":[],
         "max_candidate_logical_bytes":None,"required_owner_proof":list(REQUIRED),
         "streams_joined":False,"runtime_approved":False,"execution":False,
         "next_gate":"managed_observation_delivery" if selected else None}
    obs=game.get("observation")
    if not selected or obs is None:return out
    encode(obs)
    out.update(status="reported_metadata",samples={s:{"seen":obs["sample_counts"][s],"retained":len(obs["samples"][s])} for s in sorted(STAGES)},
               missing_stages=obs["missing_stages"],truncated=obs["truncated"],malformed=obs["malformed"])
    bc=Counter();dc=Counter();formats=Counter();budget=[]
    for row in obs["samples"][BACKEND]:
        issues=backend_issues(row);bc.update(issues)
        formats[(row["color_fmt"],row["depth_fmt"],row["motion_fmt"],row["output_fmt"])]+=1
        if not issues:
            if row["depth_fmt"]==39:
                out["conditional_depth_candidates"]+=1
                if "verified_r32_float_depth_view" not in out["required_owner_proof"]:
                    out["required_owner_proof"].append("verified_r32_float_depth_view")
            else:
                out["backend_candidates"]+=1
            budget.append(logical_payload(*row["render"]))
    for row in obs["samples"][DETAILS]:
        issues=detail_issues(row);dc.update(issues)
        if not issues:out["detail_candidates"]+=1
    out.update(backend_issues=dict(sorted(bc.items())),detail_issues=dict(sorted(dc.items())),
        format_combinations=[{"color_dxgi":k[0],"depth_dxgi":k[1],"motion_dxgi":k[2],"output_dxgi":k[3],"retained_samples":n} for k,n in sorted(formats.items())],
        max_candidate_logical_bytes=max(budget) if budget else None)
    if bc or dc:out["next_gate"]="managed_descriptor_compatibility"
    elif not out["detail_candidates"]:out["next_gate"]="managed_context_metadata"
    elif out["conditional_depth_candidates"]:out["next_gate"]="managed_depth_view_and_owner_proof"
    else:out["next_gate"]="managed_owner_semantics_and_lifetime"
    return out
