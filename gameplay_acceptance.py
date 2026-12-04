"""Strict report evaluation of the new direct FFX + actual GPU readback path.
A complete result is a measurement receipt, never permission to execute a model.
Historical legacy reports retain their original semantics.
"""
import math
from direct_input_schema import canonical as direct
from live_readback_schema import canonical as live,summarize
def finite(x):return type(x) in (int,float) and math.isfinite(x)
def temporal(d):
    return (all(finite(x) for x in d["jitter"]+d["motion_scale"])
        and all(finite(d[k]) and d[k]>0 for k in ("pre_exposure","camera_near","camera_far","vertical_fov"))
        and d["camera_far"]>d["camera_near"])
def matches(r,d):
    return (d["route"]==3 and d["depth_fmt"]==28 and d["motion_fmt"]==18
        and d["depth_state"]==d["motion_state"]==4 and not d["reset"]
        and r["render"]==d["render"] and r["depth"]==d["depth_size"] and r["motion"]==d["motion_size"]
        and all(math.isclose(x,y,rel_tol=1e-6,abs_tol=1e-6) for x,y in zip(r["scale"],d["motion_scale"])))
def evaluate(data,run):
    checks={k:False for k in ("direct_resources","temporal_parameters","completed_readbacks","resource_agreement","valid_pairs","depth_variation","motion","performance")}
    ds=[];rs=[];stats=[]
    try:
        if data.get("direct_input_status")=="reported":
            d=direct(data["direct_input_evidence"],run)
            if d["malformed"]==0:ds=d["rows"]
        if data.get("live_readback_status")=="reported":
            l=live(data["live_readback_evidence"],run)
            if l["malformed"]==0:rs=l["rows"]
        checks["direct_resources"]={1,3}<={d["route"] for d in ds}
        checks["temporal_parameters"]=all(any(d["route"]==route and temporal(d) for d in ds) for route in (1,3))
        checks["completed_readbacks"]=len(rs)>=3
        checks["resource_agreement"]=bool(rs) and all(any(matches(r,d) for d in ds) for r in rs)
        stats=[summarize(r["counters"]) for r in rs]
        checks["valid_pairs"]=sum(s["paired_valid_fraction"]>0 for s in stats)>=3
        checks["depth_variation"]=any(s["depth_min"] is not None and s["depth_max"]>s["depth_min"] for s in stats)
        checks["motion"]=any(s["motion_max_px"] is not None and s["motion_max_px"]>0 for s in stats)
        checks["performance"]=(data["duration_s"]>=120 and data["performance_status"]=="passed"
            and any(s["sample_count"]>0 and finite(s["fps_from_mean"]) and s["fps_from_mean"]>0
                and finite(s["mean_frametime_ms"]) and s["mean_frametime_ms"]>0
                and s["hardware"]["gpu_busy_pct"]["n"]>0 and finite(s["hardware"]["gpu_busy_pct"]["mean"])
                and finite(s["hardware"]["vram_total_mib"]["mean"]) and s["hardware"]["vram_total_mib"]["mean"]>0
                and finite(s["hardware"]["gtt_used_mib"]["mean"]) for s in data["segments"]))
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OverflowError):
        pass
    # Source summaries have distinct units; validity fraction is not depth.
    depths=[s for s in stats if s["depth_mean"] is not None]
    motions=[s for s in stats if s["motion_mean_px"] is not None]
    n=sum(r["counters"][0] for r in rs)
    z=sum(r["counters"][1] for r in rs);m=sum(r["counters"][2] for r in rs)
    return {"schema":"deckbild-lab-input-acceptance-v1","run_id":run,
        "complete":all(checks.values()),"checks":checks,"readbacks":len(rs),"sample_count":n,
        "paired_valid_fraction":sum(r["counters"][3] for r in rs)/n if n else None,
        "depth":{"unit":"normalized_device_depth","minimum":min((s["depth_min"] for s in depths),default=None),
                 "maximum":max((s["depth_max"] for s in depths),default=None),
                 "mean":sum(r["counters"][4] for r in rs)/(65535*z) if z else None},
        "motion":{"unit":"scaled_pixels","mean_magnitude":sum(r["counters"][5] for r in rs)/(32*m) if m else None,
                  "maximum_magnitude":max((s["motion_max_px"] for s in motions),default=None),
                  "mean_xy":[sum(r["counters"][41]-r["counters"][42] for r in rs)/(32*m),
                             sum(r["counters"][43]-r["counters"][44] for r in rs)/(32*m)] if m else None},
        "raw_buffer_exported":False,"runtime_approved":False}
