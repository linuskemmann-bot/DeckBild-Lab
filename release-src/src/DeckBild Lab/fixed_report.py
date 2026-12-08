"""Versioned fixed measurement envelope; explicit stage slots, strict allowlists.
Never permits model execution. No raw image, log, path, launch string, or credential.
"""
import json,math,re,time
from pathlib import Path
from hardware import RANGES,safe_metrics
from benchmark_upload import canonical as canonical_hardware
from fsr_report import canonical as canonical_fsr
from observation_sync import ObservationOutbox,encode as encode_observation,LIMIT
from render_bridge import NUMBERS,ENUMS,BUFFERS
SCHEMA="deckbild-fixed-measurement-v1"
STAGES=("environment","hardware","fsr","gameplay")
TERMINAL={"passed","partial","failed","blocked","cancelled"}
REASONS={"ok","missing_sensors","missing_stage","not_started","interrupted","cancelled","game_running","idle_unknown","package_missing","benchmark_failed","incomplete_timing","provider_trial_incomplete","namespace_trial_incomplete","observation_invalid_receipt","bridge_failed","session_missing","invalid_phase","response_limit","observation_collect_failed","bridge_probe_failed","observer_profile_check_failed","observer_pin_unavailable","observer_profile_read_failed","observer_profile_record_invalid","observer_game_lookup_failed","observer_patch_check_failed","observation_module_unavailable","observation_journal_failed","bridge_unavailable","profile_prepare_failed","launch_not_confirmed","game_timeout","short_session","performance_missing","observation_missing","gameplay_incomplete","save_failed","observation_log_missing","observation_log_unsafe","observation_log_stale","observation_log_changed","observation_backend_missing","observation_log_incomplete","observation_log_invalid","observer_not_loaded","observer_profile_changed","game_not_observed"}
def require(ok):
    if not ok:raise ValueError("invalid fixed report")
def num(x,lo,hi,nullable=False):
    if x is None and nullable:return None
    require(type(x) in (float,int) and math.isfinite(x) and lo<=x<=hi);return x
def integer(x,lo,hi):
    require(type(x) is int and lo<=x<=hi);return x
def keys(d,k):
    require(type(d) is dict and set(d)==set(k));return d
def scalar_metrics(data):
    require(type(data) is dict and safe_metrics(data)==data)
    return data
def stats(data):
    require(type(data) is dict and set(data)<=RANGES.keys())
    for k,row in data.items():
        keys(row,("n","min","mean","max"));lo,hi=RANGES[k]
        integer(row["n"],1,10**7)
        for t in ("min","mean","max"):num(row[t],lo,hi)
        require(row["min"]<=row["mean"]<=row["max"])
    return data
def adapter(p):
    require(type(p) is dict)
    out={}
    for k,(lo,hi) in NUMBERS.items():
        if k in p:out[k]=num(p[k],lo,hi)
    for k,options in ENUMS.items():
        if k in p:require(p[k] in options);out[k]=p[k]
    for k in ("hdr_active","pre_ui","depth_candidate_bound","output_hdr_encoding"):
        if k in p:require(type(p[k]) is bool);out[k]=p[k]
    if "buffers" in p:
        b=p["buffers"];require(type(b) is dict and set(b)<=set(BUFFERS) and all(type(v) is bool for v in b.values()));out["buffers"]=b
    return out
def performance_windows(rows):
    # Existing 30-second local windows, bounded and stripped of all identifiers.
    require(type(rows) is list and len(rows)<=31)
    out=[];previous=-1
    for row in rows:
        extra=("p95_ms_upper_bin","over33") if "p95_ms_upper_bin" in row or "over33" in row else ()
        keys(row,("offset_s","n","mean_ms","over50","hardware",*extra))
        offset=integer(row["offset_s"],0,3600)
        require(offset%30==0 and offset>previous);previous=offset
        count=integer(row["n"],0,10**9)
        over=integer(row["over50"],0,count)
        mean=num(row["mean_ms"],0,10000,True)
        require((count==0)==(mean is None))
        if extra:
            over33=integer(row["over33"],0,count)
            require(over<=over33)
            p95=num(row["p95_ms_upper_bin"],0,1000,True)
            require((count==0) or p95 is not None or mean is not None)
        hardware=row["hardware"]
        require(type(hardware) is dict and set(hardware)<=RANGES.keys())
        for k,v in hardware.items():num(v,*RANGES[k])
        out.append({"offset_s":offset,"n":count,"mean_ms":mean,"over50":over,"hardware":hardware,
                    **({"p95_ms_upper_bin":p95,"over33":over33} if extra else {})})
    return out
def performance(raw):
    """Sanitize locally collected segment. Revalidate exact canonical form on upload."""
    metrics=("sample_count","duration_s","mean_frametime_ms","fps_from_mean","max_ms","over_33ms","over_50ms","p95_ms_upper_bin","p99_ms_upper_bin")
    out={}
    for k in metrics:
        v=raw.get(k)
        if k in ("sample_count","duration_s","over_33ms","over_50ms"):out[k]=integer(v,0,10**9)
        else:out[k]=num(v,0,10**9,True)
    require(out["over_50ms"]<=out["over_33ms"]<=out["sample_count"])
    out["hardware"]=stats(raw.get("hardware",{}))
    graphics=raw.get("graphics",{})
    display=graphics.get("display",{})
    d={}
    for k in ("internal_display","hdr_supported","vrr_supported"):
        if type(display.get(k)) is bool:d[k]=display[k]
    if "supported_refresh_hz" in display:
        values=display["supported_refresh_hz"];require(type(values) is list and len(values)<=64)
        d["supported_refresh_hz"]=[integer(x,10,360) for x in values]
    out["display"]=d
    packets=graphics.get("adapter_samples",[])
    require(type(packets) is list and len(packets)<=20)
    out["adapter_samples"]=[adapter(p["data"]) for p in packets]
    if "windows" in raw:
        out["windows"]=performance_windows(raw["windows"])
        require(sum(w["n"] for w in out["windows"])<=out["sample_count"])
    return out
def check_performance(p):
    fields=("sample_count","duration_s","mean_frametime_ms","fps_from_mean","max_ms","over_33ms","over_50ms","p95_ms_upper_bin","p99_ms_upper_bin","hardware","display","adapter_samples")
    keys(p,(*fields,"windows") if "windows" in p else fields)
    require(performance({**p,"graphics":{"display":p["display"],"adapter_samples":[{"data":v} for v in p["adapter_samples"]]}})==p)
    return p
def environment(data):
    fields=("lab_version","bridge_protocol","requested_profile","hardware")
    keys(data,(*fields,*(k for k in ("native_route","native_abi","render_inventory","interface_catalog","vulkan_capabilities","material_inventory","observer_preflight") if k in data)))
    if "native_route" in data:
        from native_route import MODULES
        route=keys(data["native_route"],("state","api","modules"))
        require(route["state"] in ("mapped_game","unavailable","not_observed","ambiguous") and route["api"] in ("dx11","dx12","unknown"))
        m=route["modules"]
        require(type(m) is list and all(type(v) is str and v in MODULES.values() for v in m) and m==sorted(set(m)))
        require((route["state"]=="mapped_game" and route["api"] in ("dx11","dx12")) or (route["state"]!="mapped_game" and route["api"]=="unknown" and not m))
    if "native_abi" in data:
        from native_abi import EXPORTS
        abi=keys(data["native_abi"],("loader_import","loader_exports","dispatch_verified","imported_symbols","exported_symbols"))
        require(abi["loader_import"] in ("unknown","direct","delay","not_in_import_table") and abi["loader_exports"] in ("unknown","missing","incomplete","complete") and abi["dispatch_verified"] is False)
        for k in ("imported_symbols","exported_symbols"):
            v=abi[k];require(type(v) is list and all(type(x) is str and x in EXPORTS for x in v) and v==sorted(set(v)))
        require((abi["loader_exports"]=="complete")== (set(abi["exported_symbols"])==EXPORTS))
        if abi["loader_exports"] in ("unknown","missing"):require(not abi["exported_symbols"])
        if abi["loader_import"] in ("unknown","not_in_import_table"):require(not abi["imported_symbols"])
    if "render_inventory" in data:
        from render_inventory import canonical as canonical_inventory
        canonical_inventory(data["render_inventory"])
    if "interface_catalog" in data:
        from interface_catalog import canonical as canonical_catalog
        canonical_catalog(data["interface_catalog"])
    if "vulkan_capabilities" in data:
        from vulkan_capabilities import canonical as canonical_vulkan
        canonical_vulkan(data["vulkan_capabilities"])
    if "material_inventory" in data:
        from material_inventory import canonical as canonical_material
        canonical_material(data["material_inventory"])
    if "observer_preflight" in data:
        from observer_preflight import canonical as canonical_preflight
        canonical_preflight(data["observer_preflight"])
    require(data["lab_version"] in ("0.4.30","0.4.31","0.4.32","0.4.33","0.4.34","0.4.35","0.4.36","0.4.37","0.4.38","0.4.39","0.4.40","0.4.41","0.4.42","0.4.43","0.4.44","0.4.45","0.4.46","0.4.47","0.4.48","0.4.49","0.4.50","0.4.51","0.4.52","0.4.53","0.4.54","0.4.55","0.4.56","0.4.57","0.4.58","0.4.59","0.4.60","0.4.61","0.4.62","0.4.63") and type(data["bridge_protocol"]) is int and data["bridge_protocol"]==1)
    p=keys(data["requested_profile"],("app_id","api","scale","fg"))
    require(type(p["app_id"]) is int and p["app_id"]==292030 and p["api"] in ("dx12","unknown")
            and p["scale"] in ("stock","auto","fsr2","fsr3","fsr4","xess","dlss","nis","native","unknown")
            and p["fg"] in ("off","xe","fsr","auto","dlss","on","fsr3","fsr4","unknown"))
    scalar_metrics(data["hardware"]);return data
def render_inputs(data):
    """Derived from validated adapter packets and actual observed FSR dispatches.
    A texture descriptor is not a GPU readback, and motion scale is not a vector.
    """
    from game_observation import BACKEND
    result={}
    rows=(data.get("observation") or {}).get("samples",{}).get(BACKEND,[])
    for role,metric in (("depth","depth_valid_fraction"),("motion","motion_mean_px")):
        values=[];candidates=0;descriptors=[]
        for seg in data["segments"]:
            for packet in seg["adapter_samples"]:
                producer=packet.get("producer")
                if role=="depth" and packet.get("depth_candidate_bound") is True:candidates+=1
                if packet.get("buffers",{}).get(role) is True and producer in ("fsr_dispatch","game_adapter"):
                    if metric in packet:values.append(packet[metric])
        for row in rows:
            size=row[role+"_size"];fmt=row[role+"_fmt"]
            if all(size) and fmt:
                item={"width":size[0],"height":size[1],"format_id":fmt}
                if role=="motion":item["motion_scale"]=row["motion_scale"]
                if item not in descriptors and len(descriptors)<16:descriptors.append(item)
        for row in (data.get("native_render_evidence") or {}).get("ffx",[]):
            size=row[role+"_size"];fmt=row[role+"_format"]
            if all(size) and fmt:
                item={"width":size[0],"height":size[1],"format_id":fmt}
                if role=="motion":item["motion_scale"]=row["motion_scale"]
                if item not in descriptors and len(descriptors)<16:descriptors.append(item)
        # Historical reports retain their original canonical derivation. New
        # protocol receipts distinguish metadata from actual GPU statistics.
        if "live_readback_status" in data:
            from live_readback_schema import canonical as canonical_live,summarize
            direct=data.get("direct_input_evidence") or {}
            for row in direct.get("rows",[]):
                size=row[role+"_size"];fmt=row[role+"_fmt"]
                if all(size) and fmt:
                    item={"width":size[0],"height":size[1],"format_id":fmt}
                    if role=="motion":item["motion_scale"]=row["motion_scale"]
                    if item not in descriptors and len(descriptors)<16:descriptors.append(item)
            receipt=data.get("live_readback_evidence")
            if receipt is not None:
                for row in canonical_live(receipt,receipt["run_id"])["rows"]:
                    stat=summarize(row["counters"])[metric]
                    if stat is not None:values.append(stat)
        result[role]={"status":"producer_reported_statistics" if values else "dispatch_metadata" if descriptors else "candidate_only" if candidates else "unavailable",
                      "dispatch_descriptors":descriptors,"candidate_samples":candidates,
                      "statistic":metric,"statistic_samples":len(values),
                      "minimum":min(values) if values else None,"maximum":max(values) if values else None,
                      "mean":round(sum(values)/len(values),5) if values else None,
                      "raw_buffer_captured":False}
    return result
def gameplay(data):
    fields=("duration_s","segments","segments_total","performance_status","observation_status","observation")
    keys(data,(*fields,*(k for k in ("render_inputs","native_render_evidence","native_evidence_status","observation_transport","observer_route_evidence","observer_route_status","direct_input_evidence","direct_input_status","live_readback_evidence","live_readback_status","input_acceptance","runtime_identity") if k in data)))
    integer(data["duration_s"],0,3600);integer(data["segments_total"],0,100)
    require(type(data["segments"]) is list and len(data["segments"])<=20 and len(data["segments"])<=data["segments_total"])
    for p in data["segments"]:check_performance(p)
    require(data["performance_status"] in ("passed","missing","partial") and data["observation_status"] in ("passed","missing","partial"))
    if data["observation"] is not None:encode_observation(data["observation"])
    else:require(data["observation_status"]=="missing")
    require((data["performance_status"]!="missing")==bool(any(p["sample_count"] for p in data["segments"])))
    from live_readback_client import validate_fields as validate_live
    validate_live(data)
    if "runtime_identity" in data:
        from runtime_identity_schema import canonical
        require(type(data["runtime_identity"]) is dict)
        canonical(data["runtime_identity"],data["runtime_identity"].get("run_id"))
    if "input_acceptance" in data:
        from gameplay_acceptance import evaluate
        a=data["input_acceptance"];require(type(a) is dict and type(a.get("run_id")) is str and a==evaluate(data,a["run_id"]))
    from direct_input_client import validate_fields as validate_direct
    validate_direct(data)
    from observer_route_client import validate_fields
    validate_fields(data)
    if "observation_transport" in data:
        from observation_transport import canonical
        t=canonical(data["observation_transport"]);require(data["observation"] is not None)
        if t["source"]=="retained_checkpoint":require(data["observation_status"]=="partial")
    if "render_inputs" in data:require(data["render_inputs"]==render_inputs(data))
    if "native_render_evidence" in data:
        from native_render_evidence import canonical as canonical_native
        evidence=data["native_render_evidence"];require(type(evidence) is dict)
        canonical_native(evidence,evidence.get("run_id"))
    if "native_evidence_status" in data:
        status=data["native_evidence_status"]
        require(status in ("reported","empty","not_advertised","host_unavailable","timeout","invalid_receipt","not_finalized"))
        require((status in ("reported","empty"))==("native_render_evidence" in data))
        if status in ("reported","empty"):
            require((status=="reported")==any(bool(data["native_render_evidence"].get(k)) for k in ("ffx","semantic","constants","histograms","intervals")))
    return data
def canonical(report):
    keys(report,("schema","run_id","started_unix","finished_unix","stages","runtime_approved","execution","summary"))
    require(report["schema"]==SCHEMA and type(report["run_id"]) is str and re.fullmatch(r"[a-f0-9]{32}",report["run_id"]))
    integer(report["started_unix"],1,2**40);integer(report["finished_unix"],report["started_unix"],2**40)
    require(report["runtime_approved"] is False and report["execution"] is False)
    stages=keys(report["stages"],STAGES)
    clean={}
    validators={"environment":environment,"hardware":canonical_hardware,"fsr":canonical_fsr,"gameplay":gameplay}
    for name in STAGES:
        row=keys(stages[name],("status","reason","data"))
        require(row["status"] in TERMINAL and row["reason"] in REASONS)
        require((row["status"]=="passed")== (row["reason"]=="ok"))
        data=row["data"]
        if data is not None:data=validators[name](data)
        if name=="gameplay" and data is not None and "native_render_evidence" in data:
            from native_render_evidence import canonical as canonical_native
            canonical_native(data["native_render_evidence"],report["run_id"])
        if name=="gameplay" and data is not None:
            from observer_route_client import validate_fields
            validate_fields(data,report["run_id"])
            from direct_input_client import validate_fields as validate_direct
            validate_direct(data,report["run_id"])
            from live_readback_client import validate_fields as validate_live
            validate_live(data,report["run_id"])
            if "runtime_identity" in data:
                from runtime_identity_schema import canonical
                canonical(data["runtime_identity"],report["run_id"])
            if name=="gameplay" and (report["stages"]["environment"].get("data") or {}).get("lab_version") in ("0.4.55","0.4.56","0.4.57","0.4.58","0.4.59","0.4.60","0.4.61","0.4.62","0.4.63") and report["stages"]["gameplay"]["status"]=="passed" and "input_acceptance" in data:
                from runtime_identity_schema import qualified
                require(qualified(data.get("runtime_identity"),report["run_id"]))
            if "input_acceptance" in data:
                require(data["input_acceptance"]["run_id"]==report["run_id"])
        if row["status"]=="passed":
            require(data is not None)
            if name=="fsr":require(data["status"]=="passed" and data.get("timing",{}).get("status")=="passed")
            if name=="gameplay":
                if "input_acceptance" in data:require(data["input_acceptance"]["complete"] is True)
                else:require(data["duration_s"]>=120 and data["performance_status"]==data["observation_status"]=="passed")
        clean[name]={"status":row["status"],"reason":row["reason"],"data":data}
    summary={name:clean[name]["status"] for name in STAGES}
    require(report["summary"]==summary)
    return {**report,"stages":clean}
def encode(report):
    raw=json.dumps(canonical(report),sort_keys=True,allow_nan=False,separators=(",",":")).encode()
    require(len(raw)<=LIMIT);return raw
class FixedOutbox(ObservationOutbox):
    encode=staticmethod(encode)
    folder="/contents/deckbild-lab/fixed-measurement/"
    message="DeckBild Lab fixed measurement v1 receipt"
    def __init__(self,settings):
        super().__init__(settings);self.path=Path(settings)/"fixed-measurement-outbox"
