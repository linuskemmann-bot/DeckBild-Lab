"""Pinned specialization overlay, compared against the device-qualified fusion.

Never run a candidate unless the reference was verified on the same adapter.
No live game path, new approval, raw exports or additional original probe.
"""
import json,shutil,stat,zipfile
from pathlib import Path
from native_alpha_probe_package import ARCHIVE_SHA,digest
from native_alpha_comparison import (OVERLAY_SHA as REFERENCE_SHA,MANIFEST as REFERENCE,
    require,verified_report,compare_reports,canonical as legacy_canonical,failure as legacy_failure)
OVERLAY_SHA="dec470de62fae3f4c46f3ac90ee4b81651815fe88183ac0b65f355c8dd3a248c"
OVERLAY_SIZE=6588486
MANIFEST=dict(schema="native-alpha-specialization-overlay-v1",base_archive_sha256=ARCHIVE_SHA,
    reference_overlay_sha256=REFERENCE_SHA,reference_dll_sha256=REFERENCE["fused_dll_sha256"],
    caller_sha256=REFERENCE["caller_sha256"],caller_revision=REFERENCE["caller_revision"],
    candidate_dll_revision="24c2e15b70f8c3202f4f8461e5f52cd9a32e483d",
    candidate_dll_sha256="97b61f28b58f5c3b7d2c86393c60c722cf2495c61900ec383d1066f427a74f94",
    candidate_dll_size=27643904,qualified_software_run=48076347497,source_artifact=16174293077,
    comparison_artifact=16174824538,runtime_approved=False,physical_game_approved=False,physical_hardware_attested=False)
SCHEMA="lab-native-alpha-specialization-v1"
def stage_specialized(overlay,base,reference,target):
    overlay,base,reference,target=map(Path,(overlay,base,reference,target))
    require(overlay.is_file() and not overlay.is_symlink() and overlay.stat().st_size==OVERLAY_SIZE and digest(overlay)==OVERLAY_SHA,"candidate overlay pin")
    require(base.parent==reference.parent==target.parent and not target.exists() and not target.is_symlink(),"isolated target")
    require(not base.is_symlink() and not reference.is_symlink(),"isolated source")
    listed=json.loads((base/"package-manifest.json").read_bytes())["files"]
    require(listed["fixture/dxgi.dll"]==REFERENCE["base_dll_sha256"] and listed["fixture/alpha-native-owner.exe"]==MANIFEST["caller_sha256"],"base pins")
    source=reference/"fixture"
    require(source.is_dir() and not source.is_symlink(),"reference fixture")
    expected={n.removeprefix("fixture/"):h for n,h in listed.items() if n.startswith("fixture/")}
    expected["dxgi.dll"]=MANIFEST["reference_dll_sha256"]
    require({f.name for f in source.iterdir()}==set(expected),"reference entries")
    for f in source.iterdir():
        require(f.is_file() and not f.is_symlink() and digest(f)==expected[f.name],"reference fixture integrity")
    with zipfile.ZipFile(overlay) as z:
        infos=z.infolist()
        require(len(infos)==2 and {i.filename for i in infos}=={"manifest.json","specialized-dxgi.dll"},"candidate paths")
        require(all(not i.is_dir() and not i.flag_bits&1 and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) for i in infos),"candidate file type")
        require(z.getinfo("manifest.json").file_size<=8192 and z.getinfo("specialized-dxgi.dll").file_size==MANIFEST["candidate_dll_size"],"candidate size")
        require(json.loads(z.read("manifest.json"))==MANIFEST,"candidate provenance")
        require(shutil.disk_usage(target.parent).free>=768*1024*1024,"comparison disk space")
        target.mkdir(mode=0o700)
        try:
            dest=target/"fixture";dest.mkdir(mode=0o700)
            for f in source.iterdir():
                if f.name!="dxgi.dll":shutil.copyfile(f,dest/f.name)
            with z.open("specialized-dxgi.dll") as inp,(dest/"dxgi.dll").open("xb") as out:
                shutil.copyfileobj(inp,out,1024*1024)
            require(digest(dest/"dxgi.dll")==MANIFEST["candidate_dll_sha256"],"candidate DLL hash")
            require(all(digest(dest/n)==expected[n] for n in expected if n!="dxgi.dll"),"shared fixture changed")
            require(digest(source/"dxgi.dll")==MANIFEST["reference_dll_sha256"],"reference DLL changed")
        except Exception:
            shutil.rmtree(target);raise
    return dict(MANIFEST)
# Reuse existing strict scalar parity and failure contract, but label the
# reference/candidate explicitly so old original-vs-fused receipts never mix.
def from_legacy(r):
    r=legacy_canonical(r)
    result={k:v for k,v in r.items() if k not in ("schema","overlay_sha256","baseline_model_ms","fused_model_ms","baseline_within_2ms","fused_within_2ms")}
    result.update(schema=SCHEMA,reference_overlay_sha256=REFERENCE_SHA,overlay_sha256=OVERLAY_SHA)
    if r["status"]!="failed":
        result.update(reference_model_ms=r["baseline_model_ms"],specialized_model_ms=r["fused_model_ms"],
                      reference_within_2ms=r["baseline_within_2ms"],specialized_within_2ms=r["fused_within_2ms"])
    return result
def canonical(r):
    require(type(r) is dict and r.get("schema")==SCHEMA and r.get("reference_overlay_sha256")==REFERENCE_SHA and r.get("overlay_sha256")==OVERLAY_SHA,"specialization identity")
    old={k:v for k,v in r.items() if k not in ("schema","reference_overlay_sha256","overlay_sha256","reference_model_ms","specialized_model_ms","reference_within_2ms","specialized_within_2ms")}
    old.update(schema="lab-native-alpha-comparison-v1",overlay_sha256=REFERENCE_SHA)
    if r.get("status")!="failed":
        old.update(baseline_model_ms=r["reference_model_ms"],fused_model_ms=r["specialized_model_ms"],
                   baseline_within_2ms=r["reference_within_2ms"],fused_within_2ms=r["specialized_within_2ms"])
    result=from_legacy(old)
    require(set(result)==set(r),"specialization schema")
    return result
def failure(code):return from_legacy(legacy_failure(code))
def compare_after_reference(root,base,package,overlay,verify,reference,devices,idle,run_mode,steam,exe,strategy,env):
    root,base,package=map(Path,(root,base,package))
    phase="baseline_invalid"
    try:
        a=verified_report(reference)
        require(a["device"] in devices and verify.verify(root)==reference,"reference integrity")
        phase="not_idle";require(idle(),"not idle")
        phase="overlay_invalid";candidate=root/"specialized-package"
        stage_specialized(overlay,base,package,candidate)
        results=root/"specialized-results";results.mkdir(mode=0o700)
        phase="not_idle";require(idle(),"not idle before control")
        phase="control_failed";require(run_mode(results,candidate,"bypass",steam,exe,strategy,env)==0,"candidate control failed")
        phase="control_invalid";adapter,_=verify.receipts(results/"bypass/stdout.log","bypass")
        require(adapter==a,"candidate adapter mismatch")
        for i in range(3):verify.read_frame(results/"bypass"/f"out-{i}.f32")
        phase="not_idle";require(idle(),"not idle before probe")
        phase="probe_failed";require(run_mode(results,candidate,"probe",steam,exe,strategy,env)==0,"candidate probe failed")
        phase="not_idle";require(idle(),"not idle after probe")
        phase="probe_invalid";return from_legacy(compare_reports(reference,verify.verify(results),devices))
    except Exception:
        return failure(phase)
