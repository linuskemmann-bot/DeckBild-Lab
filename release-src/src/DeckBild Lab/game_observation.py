"""Reduce ONE explicitly supplied OptiScaler session log to observed-only facts.

No path discovery, no upload, no activation, no inference of owner/native IDs.
The caller is responsible for a fresh single-session log. Independent sampling
clocks are intentionally not joined into a positive admission receipt.
"""
import json
import math
import re
import sys
from pathlib import Path

MAX_BYTES=16*1024*1024
MAX_SAMPLES=128
BACKEND="actual_fsr_before_dispatch"
BINDINGS="fsr_host_bindings"
SUBMISSION="actual_fsr_submission"
LIFECYCLE="fsr_list_lifecycle"
DETAILS="fsr_context_details"
STAGES={BACKEND,BINDINGS,SUBMISSION,LIFECYCLE,DETAILS}
SIZES=("render","target","color_size","depth_size","motion_size","output_size")
FORMATS=("color_fmt","depth_fmt","motion_fmt","output_fmt")
STATES=("color_state","depth_state","motion_state","output_state")
BACKEND_BOOL=("declared_read","direct_list","device_ok","fg_config_off",
              "exposure_present","reactive_present","composition_present","reset","extension_chain")
ZERO={
    BACKEND:("native_id_verified","actual_states_verified","queue_verified","pre_ui_verified","execution"),
    BINDINGS:("owner_verified","lifetime_verified","restore_verified","execution"),
    SUBMISSION:("future_queue_verified","generation_verified","fence_verified","native_id_verified","execution"),
    LIFECYCLE:("future_queue_verified","fence_verified","native_id_verified","execution"),
    DETAILS:("execution",),
}
BOOL={
    BACKEND:BACKEND_BOOL,
    BINDINGS:("reset_observed","bindings_known"),
    SUBMISSION:("list_matched","direct_queue","same_device","close_observed"),
    LIFECYCLE:("observed_only",),
    DETAILS:("camera_finite","output_scaling","custom_exposure","sharpening","overlay_possible"),
}
INT={
    BACKEND:FORMATS+STATES,
    BINDINGS:("binding_generation",),
    SUBMISSION:("batch_lists",),
    LIFECYCLE:("generation","submissions"),
    DETAILS:("context_flags","dispatch_flags"),
}

def uint(x,limit):
    if not re.fullmatch(r"[0-9]{1,20}",x):raise ValueError("integer")
    n=int(x)
    if n>limit:raise ValueError("range")
    return n

def number(x,limit=1e8):
    if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?",x):
        raise ValueError("number")
    n=float(x)
    if not math.isfinite(n) or abs(n)>limit:raise ValueError("number range")
    return n

def parse(line):
    if "DeckBild Realism " not in line:return None
    match=re.search(r"\bstage=([a-z_]+) ",line)
    if not match or match[1] not in STAGES:return None
    stage=match[1]
    payload=line[match.start():].strip()
    if len(payload)>1800:raise ValueError("oversized")
    fields={}
    for token in payload.split():
        key,sep,value=token.partition("=")
        if not sep or key in fields:raise ValueError("field")
        fields[key]=value
    keys={"stage","feature_frame",*ZERO[stage],*BOOL[stage],*INT[stage]}
    if stage==BACKEND:keys.update((*SIZES,"pre_exposure","motion_scale","jitter"))
    if stage==LIFECYCLE:keys.add("event")
    if stage==DETAILS:keys.update(("provider","camera","color_shape","depth_shape","motion_shape","output_shape"))
    if set(fields)!=keys:raise ValueError("fields")
    if any(fields[k]!="0" for k in ZERO[stage]):raise ValueError("unexpected execution claim")
    out={"stage":stage,"feature_frame":uint(fields["feature_frame"],2**64-1)}
    for k in BOOL[stage]:out[k]=bool(uint(fields[k],1))
    for k in INT[stage]:
        out[k]=uint(fields[k],2**64-1 if k.endswith("generation") else 2**32-1)
    if stage==BACKEND:
        for k in SIZES:
            p=fields[k].split("x")
            if len(p)!=2:raise ValueError("size")
            out[k]=[uint(x,16384) for x in p]
        out["pre_exposure"]=number(fields["pre_exposure"])
        for k in ("motion_scale","jitter"):
            p=fields[k].split(",")
            if len(p)!=2:raise ValueError("pair")
            out[k]=[number(x) for x in p]
    elif stage==DETAILS:
        version=fields["provider"].split(".")
        if len(version)!=3:raise ValueError("provider")
        out["provider"]=[uint(x,65535) for x in version]
        camera=fields["camera"].split(",")
        if len(camera)!=4:raise ValueError("camera")
        out["camera"]=[number(x,3.5e38) for x in camera]
        for k in ("color_shape","depth_shape","motion_shape","output_shape"):
            values=fields[k].split(",")
            if len(values)!=4:raise ValueError("shape")
            out[k]=[uint(x,65535 if i!=3 else 3) for i,x in enumerate(values)]
    elif stage==LIFECYCLE:
        event=fields["event"]
        if event not in {"first_submit","repeat_submit","reset_after_submit","rejected"} or not out["observed_only"]:raise ValueError("event")
        out["event"]=event
    return out

def reduce(raw):
    if len(raw)>MAX_BYTES:raise ValueError("log exceeds bounded input")
    rows={s:[] for s in sorted(STAGES)}
    malformed=0;truncated=False
    counts={s:0 for s in rows}
    for line in raw.decode("utf-8",errors="replace").splitlines():
        try:r=parse(line)
        except (ValueError,OverflowError):
            malformed+=1;continue
        if r is None:continue
        stage=r["stage"];counts[stage]+=1
        dest=rows[stage]
        if len(dest)>=MAX_SAMPLES:
            truncated=True
            # Keep first half plus most recent half, even in long sessions.
            del dest[MAX_SAMPLES//2]
        dest.append(r)
    return dict(schema="deckbild-game-observation-v2",observed_only=True,
                runtime_approved=False,actual_game_route=False,execution=False,
                malformed=malformed,truncated=truncated,sample_counts=counts,
                missing_stages=[s for s,n in counts.items() if not n],
                full_sample_coverage=not malformed and not truncated and all(counts.values()),samples=rows)

if __name__=="__main__":
    if len(sys.argv)!=2:raise SystemExit("usage: game_observation.py SINGLE_SESSION_LOG")
    with Path(sys.argv[1]).open("rb") as f:raw=f.read(MAX_BYTES+1)
    print(json.dumps(reduce(raw),allow_nan=False,separators=(",",":")))
