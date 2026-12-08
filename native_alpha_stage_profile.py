"""Independent, optional profile of the uninstrumented fusion reference.

Do not substitute instrumented timings for the uninstrumented comparison.
Existing AMD verification and all six exact reference frame hashes are mandatory.
"""
import json,shutil,stat,zipfile
from pathlib import Path
from native_alpha_probe_package import ARCHIVE_SHA,digest
from native_alpha_comparison import (OVERLAY_SHA as REFERENCE_SHA,MANIFEST as REFERENCE,
    require,verified_report,compare_reports,canonical as legacy_canonical,failure as legacy_failure)
from native_stage_timing_receipt import read_stage_timing,same_total
OVERLAY_SHA="e725fe668223b0bda7094380773ac4c463ef0533cfe25d15f5ed8cf417d74b04"
OVERLAY_SIZE=6875535
MANIFEST=dict(schema="native-alpha-stage-timing-overlay-v1",base_archive_sha256=ARCHIVE_SHA,
    reference_overlay_sha256=REFERENCE_SHA,reference_dll_sha256=REFERENCE["fused_dll_sha256"],
    original_caller_sha256=REFERENCE["caller_sha256"],timing_revision="95323e6ddef154137f2505f53842f60e13be2ffb",
    timing_dll_sha256="12dd5ab3235cae22b6038413bb7716e07d1a0ee5ceba3adfe504d57319bc630a",timing_dll_size=28999680,
    timing_caller_sha256="940615dcfeb6c336eddb52d57c11dd66ba8336d0ce0fddcfd72c5e8d04aff358",timing_caller_size=332288,
    qualified_software_run=48077841615,source_artifact=16175223188,comparison_artifact=16175771616,
    runtime_approved=False,physical_game_approved=False,physical_hardware_attested=False)
SCHEMA="lab-native-alpha-stage-profile-v1"
def stage_profile(overlay,base,reference,target):
    overlay,base,reference,target=map(Path,(overlay,base,reference,target))
    require(overlay.is_file() and not overlay.is_symlink() and overlay.stat().st_size==OVERLAY_SIZE and digest(overlay)==OVERLAY_SHA,"profile overlay pin")
    require(base.parent==reference.parent==target.parent and not target.exists() and not target.is_symlink(),"isolated target")
    require(not base.is_symlink() and not reference.is_symlink(),"isolated source")
    listed=json.loads((base/"package-manifest.json").read_bytes())["files"]
    require(listed["fixture/dxgi.dll"]==REFERENCE["base_dll_sha256"] and listed["fixture/alpha-native-owner.exe"]==MANIFEST["original_caller_sha256"],"base pins")
    source=reference/"fixture"
    require(source.is_dir() and not source.is_symlink(),"reference fixture")
    expected={n.removeprefix("fixture/"):h for n,h in listed.items() if n.startswith("fixture/")}
    expected["dxgi.dll"]=MANIFEST["reference_dll_sha256"]
    require({f.name for f in source.iterdir()}==set(expected),"reference entries")
    for f in source.iterdir():
        require(f.is_file() and not f.is_symlink() and digest(f)==expected[f.name],"reference fixture integrity")
    replacements={"dxgi.dll":("timing-dxgi.dll","timing_dll_sha256","timing_dll_size"),
                  "alpha-native-owner.exe":("timing-alpha-native-owner.exe","timing_caller_sha256","timing_caller_size")}
    with zipfile.ZipFile(overlay) as z:
        infos=z.infolist()
        require(len(infos)==3 and {i.filename for i in infos}=={"manifest.json",*(x[0] for x in replacements.values())},"profile paths")
        require(all(not i.is_dir() and not i.flag_bits&1 and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) for i in infos),"profile file type")
        require(z.getinfo("manifest.json").file_size<=8192 and all(z.getinfo(n).file_size==MANIFEST[size] for n,_,size in replacements.values()),"profile size")
        require(json.loads(z.read("manifest.json"))==MANIFEST,"profile provenance")
        require(shutil.disk_usage(target.parent).free>=768*1024*1024,"profile disk space")
        target.mkdir(mode=0o700)
        try:
            dest=target/"fixture";dest.mkdir(mode=0o700)
            for f in source.iterdir():
                if f.name not in replacements:shutil.copyfile(f,dest/f.name)
            for name,(entry,sha,size) in replacements.items():
                with z.open(entry) as inp,(dest/name).open("xb") as out:shutil.copyfileobj(inp,out,1024*1024)
                require(digest(dest/name)==MANIFEST[sha] and (dest/name).stat().st_size==MANIFEST[size],"profile binary hash")
            require(all(digest(dest/n)==expected[n] for n in expected if n not in replacements),"shared fixture changed")
            require(all(digest(source/n)==expected[n] for n in replacements),"reference binary changed")
        except Exception:
            shutil.rmtree(target);raise
    return dict(MANIFEST)
def from_legacy(r,detail=None):
    r=legacy_canonical(r)
    result={k:v for k,v in r.items() if k not in ("schema","overlay_sha256","baseline_model_ms","fused_model_ms","baseline_within_2ms","fused_within_2ms")}
    result.update(schema=SCHEMA,reference_overlay_sha256=REFERENCE_SHA,overlay_sha256=OVERLAY_SHA)
    if r["status"]!="failed":
        result.update(reference_model_ms=r["baseline_model_ms"],profile_model_ms=r["fused_model_ms"],
                      reference_within_2ms=r["baseline_within_2ms"],profile_within_2ms=r["fused_within_2ms"])
    if r["status"]=="passed":
        result["timing"]=same_total(detail,r["fused_model_ms"])
    else:require(detail is None,"timing on unqualified profile")
    return result
def canonical(r):
    require(type(r) is dict and r.get("schema")==SCHEMA and r.get("reference_overlay_sha256")==REFERENCE_SHA and r.get("overlay_sha256")==OVERLAY_SHA,"profile identity")
    old={k:v for k,v in r.items() if k not in ("schema","reference_overlay_sha256","overlay_sha256","reference_model_ms","profile_model_ms","reference_within_2ms","profile_within_2ms","timing")}
    old.update(schema="lab-native-alpha-comparison-v1",overlay_sha256=REFERENCE_SHA)
    if r.get("status")!="failed":
        old.update(baseline_model_ms=r["reference_model_ms"],fused_model_ms=r["profile_model_ms"],
                   baseline_within_2ms=r["reference_within_2ms"],fused_within_2ms=r["profile_within_2ms"])
    result=from_legacy(old,r.get("timing"))
    require(set(result)==set(r),"profile schema")
    return result
def failure(code):return from_legacy(legacy_failure(code))
def profile_after_reference(root,base,package,overlay,verify,reference,devices,idle,run_mode,steam,exe,strategy,env):
    root,base,package=map(Path,(root,base,package))
    phase="baseline_invalid"
    try:
        a=verified_report(reference)
        require(a["device"] in devices and verify.verify(root)==reference,"reference integrity")
        phase="not_idle";require(idle(),"not idle")
        phase="overlay_invalid";candidate=root/"profile-package"
        stage_profile(overlay,base,package,candidate)
        results=root/"profile-results";results.mkdir(mode=0o700)
        phase="not_idle";require(idle(),"not idle before control")
        phase="control_failed";require(run_mode(results,candidate,"bypass",steam,exe,strategy,env)==0,"profile control failed")
        phase="control_invalid";adapter,_=verify.receipts(results/"bypass/stdout.log","bypass")
        require(adapter==a,"profile adapter mismatch")
        for i in range(3):verify.read_frame(results/"bypass"/f"out-{i}.f32")
        phase="not_idle";require(idle(),"not idle before probe")
        phase="probe_failed";require(run_mode(results,candidate,"probe",steam,exe,strategy,env)==0,"profile probe failed")
        phase="not_idle";require(idle(),"not idle after probe")
        phase="probe_invalid";verified=verify.verify(results)
        comp=compare_reports(reference,verified,devices)
        if comp["status"]!="passed":return from_legacy(comp)
        return from_legacy(comp,read_stage_timing(results,verified,devices))
    except Exception:
        return failure(phase)
