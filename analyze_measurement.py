"""Offline analysis of a canonical private fixed-measurement receipt.

Never upgrades a static asset, import, mapped module or feature advertisement to
runtime resource evidence. Input stays local. This is a research analysis tool,
not a new collection or installation entry point.
"""
import json,sys,math
from pathlib import Path
from collections import Counter
from fixed_report import encode

def analyze(report):
    encode(report) # existing strict envelope + privacy validation
    from provider_gate_analysis import assess
    provider=assess(report)
    stages=report["stages"]
    env=stages["environment"].get("data") or {}
    game=stages["gameplay"].get("data") or {}
    inv=env.get("interface_catalog") or {}
    mat=env.get("material_inventory") or {}
    vk=env.get("vulkan_capabilities") or {}
    runtime=env.get("render_inventory") or {}
    route=env.get("native_route") or {}
    abi=env.get("native_abi") or {}
    # Use only symbols imported by the game itself, not unrelated provider exports.
    imports={}
    for row in inv.get("entry_points",[]):
        if row["file"]!="witcher3.exe" or row["imports_status"]!="read":continue
        for mode in ("direct","delay"):
            for lib in row[mode]:
                imports.setdefault(lib["library"],set()).update(lib["symbols"])
    def has(lib,symbol):
        return symbol in imports.get(lib,())
    ffx=has("amd_fidelityfx_loader_dx12.dll","ffxDispatch") or (
        abi.get("loader_import")=="direct" and "ffxDispatch" in abi.get("imported_symbols",[]))
    tags=has("sl.interposer.dll","slSetTagForFrame")
    constants=has("sl.interposer.dll","slSetConstants")
    xess=has("libxess.dll","xessD3D12Execute")
    fg=has("libxess_fg.dll","xefgSwapChainD3D12TagFrameResource")
    entries=Counter();hints=Counter();complete=0;total=0
    for row in mat.get("archives",[]):
        entries.update(row["types"]);hints.update(row["hints"])
        complete+=row["status"]=="complete";total+=row["entries_read"]
    segments=game.get("segments",[])
    count=sum(s["sample_count"] for s in segments)
    valid=[s for s in segments if s["sample_count"] and s["mean_frametime_ms"] is not None and s["mean_frametime_ms"]>0]
    timing_count=sum(s["sample_count"] for s in valid)
    frame_ms=sum(s["sample_count"]*s["mean_frametime_ms"] for s in valid)/timing_count if timing_count else None
    hw={}
    for s in segments:
        for name,row in s.get("hardware",{}).items():
            if row["n"]:
                t=hw.setdefault(name,{"sum":0,"n":0,"max":row["max"]})
                t["sum"]+=row["mean"]*row["n"];t["n"]+=row["n"];t["max"]=max(t["max"],row["max"])
    averages={k:round(v["sum"]/v["n"],3) for k,v in hw.items()}
    def ratio(a,b):
        return round(100*averages[a]/averages[b],3) if a in averages and b in averages and averages[b]>0 else None
    # Evidence grades are independent, never an inferred automatic binding.
    routes={
      "ffx":{"direct_or_delayed_import":ffx,"exact_file_mapped":"ffx_loader_dx12" in route.get("modules",[]),
             "runtime_dispatch":abi.get("dispatch_verified") is True,"priority":"primary_stock" if ffx else "unknown"},
      "streamline":{"tag_import":tags,"constants_import":constants,
                   "runtime_tags_verified":False,"priority":"semantic_candidate" if tags else "unknown"},
      "xess":{"execute_import":xess,"frame_tag_import":fg,"runtime_verified":False},
    }
    from managed_alpha_analysis import assess_managed
    managed=assess_managed(game,env.get("requested_profile",{}),stages["gameplay"]["reason"])
    routes["managed_ffx"]={"metadata_reported":managed["status"]=="reported_metadata",
                           "runtime_approved":False,"native_frame_verified":False}
    inputs=game.get("render_inputs",{})
    areas={}
    for role in ("depth","motion"):
        row=inputs.get(role,{})
        areas[role]={"status":row.get("status","unavailable"),"candidate_route":"managed_ffx" if managed["status"]=="reported_metadata" and row.get("status")=="dispatch_metadata" else "ffx" if ffx else None,
                     "raw_buffer_captured":row.get("raw_buffer_captured",False)}
    for role in ("normals","roughness","albedo","specular_albedo","emissive","ao","shadows","reflection","transparency","hudless_color","exposure"):
        areas[role]={"status":"unavailable","candidate_route":"streamline" if tags else None,"raw_buffer_captured":False}
    # Metadata from the optional session-bound host is stronger than static
    # candidates. GPU statistics are reported, not independently attested.
    native=None
    if "native_render_evidence" in game:
        from native_render_evidence import summarize
        native=summarize(game["native_render_evidence"],report["run_id"])
        routes["ffx"]["runtime_dispatch_reported"]=bool(native["ffx"]["dispatch_samples"])
        routes["streamline"]["runtime_tags_reported"]=any(r["present_samples"] for r in native["semantic"]["roles"].values())
        role_map={"depth":("Depth","LinearDepth","HiResDepth"),"motion":("MotionVectors",),
                  "normals":("Normals","NormalRoughness"),"roughness":("Roughness","NormalRoughness"),
                  "albedo":("Albedo",),"specular_albedo":("SpecularAlbedo",),
                  "emissive":("Emissive",),"ao":("AmbientOcclusionNoisy","AmbientOcclusionDenoised"),
                  "shadows":("ShadowNoisy","ShadowDenoised","ShadowHint"),
                  "reflection":("ReflectionHint","ReflectionMotionVectors","ReflectedAlbedo"),
                  "transparency":("TransparencyHint","TransparencyLayer","TransparencyLayerOpacity"),
                  "hudless_color":("HUDLessColor",),"exposure":("Exposure",)}
        for area,keys in role_map.items():
            present=[native["semantic"]["roles"][k] for k in keys if k in native["semantic"]["roles"] and native["semantic"]["roles"][k]["present_samples"]]
            if present:
                areas[area]["status"]="tag_metadata"
                areas[area]["candidate_route"]="streamline"
                areas[area]["reported_histogram_samples"]=sum(r.get("reported_histogram_samples",0) for r in present)
            elif area in ("depth","motion") and native["ffx"]["dispatch_samples"] and areas[area]["status"]=="unavailable":
                areas[area]["status"]="dispatch_metadata"
    extensions=set(vk.get("extensions",[]))
    queue_count=sum(q["count"] for q in vk.get("queues",[]) if q["compute"] and q["timestamp_bits"]>0)
    drm=[x["drm"] for x in runtime.get("runtime_samples",[])]
    return {"schema":"deckbild-analysis-v1","lab_version":env.get("lab_version"),"routes":routes,
            "resources":{"archives":len(mat.get("archives",[])),"complete_archives":complete,"entries":total,
                         "types":dict(sorted(entries.items())),"naming_hints":dict(sorted(hints.items()))},
            "performance":{"duration_s":game.get("duration_s"),"frames":count,"timed_frames":timing_count,"mean_frame_ms":round(frame_ms,4) if frame_ms else None,
                           "fps":round(1000/frame_ms,3) if frame_ms else None,
                           "arithmetic_margin_45fps_ms":round(1000/45-frame_ms,4) if frame_ms else None,
                           "hardware_means":averages,"vram_occupancy_pct":ratio("vram_used_mib","vram_total_mib"),
                           "ram_occupancy_pct":ratio("ram_used_mib","ram_total_mib")},
            "capabilities":{"vulkan_version":vk.get("api_version"),"timestamp_compute_queues":queue_count,
                            "performance_query_advertised":"VK_KHR_performance_query" in extensions,
                            "float16_int8_advertised":"VK_KHR_shader_float16_int8" in extensions,
                            "integer_dot_product_advertised":"VK_KHR_shader_integer_dot_product" in extensions,
                            "memory_budget_advertised":"VK_EXT_memory_budget" in extensions,
                            "drm_samples":len(drm),"drm_intervals":sum(r["interval_ms"] is not None for r in drm)},
            "inputs":areas,"native_evidence_summary":native,"gpu_execution_verified":False,
            "isolated_provider":provider,"managed_alpha":managed,
            "next_gate":managed["next_gate"] if managed["selected"] else provider["next_gate"] if not native else "runtime_semantic_and_ffx_receipt"}
if __name__=="__main__":
    if len(sys.argv)!=2:raise SystemExit("usage: analyze_measurement.py report.json")
    path=Path(sys.argv[1])
    if path.stat().st_size>4*1024*1024:raise SystemExit("report exceeds analysis budget")
    print(json.dumps(analyze(json.loads(path.read_bytes())),indent=2,allow_nan=False))
