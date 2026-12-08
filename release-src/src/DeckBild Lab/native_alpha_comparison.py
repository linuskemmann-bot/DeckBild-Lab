"""Pinned review-only comparison overlay and isolated execution.

Not invoked by the released LAB. No network, upload or game writes.
The caller must supply a completed, validated reference measurement.
"""
import json,math,re,shutil,stat,zipfile
from pathlib import Path
from native_alpha_probe_package import ARCHIVE_SHA,digest
OVERLAY_SHA="8bc45e9e949ebf6218daa244689383e25191a3a5c25df1004dfd46cde3db163b"
OVERLAY_SIZE=6699126
MANIFEST=dict(schema="native-alpha-fused-overlay-v1",base_archive_sha256=ARCHIVE_SHA,
    base_dll_sha256="024e721bb06f2db5c9d08a7008bf3496ed6df5f70179ce13b941d34aa372d8bc",
    caller_sha256="da35d91f376b75b824b23f5c72cd09f5c7dec8d5f7b38a2dff224929aba1b943",
    caller_revision="45e74daae5b7a180d4e37f103e6a0e511e7b2c24",
    fused_dll_revision="1ae00d8fd521d40f6bdb127eb2f70918fbfda997",
    fused_dll_sha256="9937602fdd78877d4e571685e20c5a4c7f40aaa22760c8d5319518fb6ebe034c",
    fused_dll_size=28999680,qualified_software_run=48020179474,source_artifact=16149503699,
    comparison_artifact=16150285700,runtime_approved=False,physical_game_approved=False)
def require(ok,why):
    if not ok:raise ValueError(why)
def stage_fused(overlay,package,target):
    overlay,package,target=map(Path,(overlay,package,target))
    require(overlay.is_file() and not overlay.is_symlink() and overlay.stat().st_size==OVERLAY_SIZE and digest(overlay)==OVERLAY_SHA,"overlay pin")
    require(target.parent==package.parent and not target.exists() and not target.is_symlink(),"isolated target")
    require(not package.is_symlink(),"base package")
    base=json.loads((package/"package-manifest.json").read_bytes())
    listed=base["files"]
    require(listed["fixture/dxgi.dll"]==MANIFEST["base_dll_sha256"] and listed["fixture/alpha-native-owner.exe"]==MANIFEST["caller_sha256"],"base pins")
    source=package/"fixture"
    require(source.is_dir() and not source.is_symlink(),"fixture")
    names={f.name for f in source.iterdir()}
    require(names=={n.removeprefix("fixture/") for n in listed if n.startswith("fixture/")},"fixture entries")
    for f in source.iterdir():
        require(f.is_file() and not f.is_symlink() and digest(f)==listed["fixture/"+f.name],"base fixture integrity")
    with zipfile.ZipFile(overlay) as z:
        infos=z.infolist()
        require(len(infos)==2 and {i.filename for i in infos}=={"manifest.json","fused-dxgi.dll"},"overlay paths")
        require(all(not i.is_dir() and not i.flag_bits&1 and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) for i in infos),"overlay file type")
        require(z.getinfo("manifest.json").file_size<=8192 and z.getinfo("fused-dxgi.dll").file_size==MANIFEST["fused_dll_size"],"overlay size")
        m=json.loads(z.read("manifest.json"));require(m==MANIFEST,"overlay provenance")
        require(shutil.disk_usage(target.parent).free>=768*1024*1024,"comparison disk space")
        target.mkdir(mode=0o700)
        try:
            dest=target/"fixture";dest.mkdir(mode=0o700)
            for f in source.iterdir():
                if f.name!="dxgi.dll":shutil.copyfile(f,dest/f.name)
            with z.open("fused-dxgi.dll") as inp,(dest/"dxgi.dll").open("xb") as out:
                shutil.copyfileobj(inp,out,1024*1024)
            require(digest(dest/"dxgi.dll")==m["fused_dll_sha256"],"fused DLL hash")
            require(all(digest(dest/n)==listed["fixture/"+n] for n in names-{"dxgi.dll"}),"shared fixture changed")
            require(digest(source/"dxgi.dll")==m["base_dll_sha256"],"base DLL changed")
        except Exception:
            shutil.rmtree(target);raise
    return m
def verified_report(r):
    require(r["status"]=="passed" and r["fixture_only"] is True and r["runtime_approved"] is False and r["physical_game_approved"] is False and r["physical_hardware_attested"] is False,"unqualified report")
    a=r["adapters"]
    require(a["bypass"]==a["probe"] and a["probe"]["vendor"]==4098 and a["probe"]["software_flag"]==0 and 0<a["probe"]["device"]<=65535,"AMD receipt")
    require(r["last_reset_bit_exact"] is True and type(r["model_ms"]) in (int,float) and math.isfinite(r["model_ms"]) and r["model_ms"]>0,"model timing")
    require(r["within_2ms"] is (r["model_ms"]<=2),"timing threshold")
    return a["probe"]
def compare_reports(reference,optimized,devices):
    a=verified_report(reference);b=verified_report(optimized)
    require(a==b and a["device"] in devices,"PCI identity mismatch")
    for r in (reference,optimized):
        require(set(r["frame_sha256"])=={"0","1","2"},"frame sequence")
        for f in r["frame_sha256"].values():
            require(set(f)=={"bypass","probe"} and all(type(h) is str and re.fullmatch(r"[a-f0-9]{64}",h) for h in f.values()),"frame hash")
    # Compare complete three-frame output sequences in both modes, not
    # only the changed-pixel count or reset frame.
    matches=sum(reference["frame_sha256"][str(i)][mode]==optimized["frame_sha256"][str(i)][mode] for i in range(3) for mode in ("bypass","probe"))
    return dict(schema="lab-native-alpha-comparison-v1",status="passed" if matches==6 else "output_mismatch",
                baseline_model_ms=reference["model_ms"],fused_model_ms=optimized["model_ms"],
                baseline_within_2ms=reference["within_2ms"],fused_within_2ms=optimized["within_2ms"],
                exact_frames=matches,compared_frames=6,adapter=a,fixture_only=True,runtime_approved=False,
                physical_game_approved=False,physical_hardware_attested=False,overlay_sha256=OVERLAY_SHA)
FAILURES={"comparison_interrupted","baseline_invalid","not_idle","overlay_download_failed","overlay_invalid","control_failed","control_invalid","probe_failed","probe_invalid"}
COMMON={"schema","status","fixture_only","runtime_approved","physical_game_approved","physical_hardware_attested","overlay_sha256"}
def failure(code):
    return canonical(dict(schema="lab-native-alpha-comparison-v1",status="failed",failure_code=code,fixture_only=True,runtime_approved=False,physical_game_approved=False,physical_hardware_attested=False,overlay_sha256=OVERLAY_SHA))
def canonical(r):
    require(type(r) is dict and r.get("schema")=="lab-native-alpha-comparison-v1" and r.get("overlay_sha256")==OVERLAY_SHA,"comparison identity")
    require(r.get("fixture_only") is True and all(r.get(k) is False for k in ("runtime_approved","physical_game_approved","physical_hardware_attested")),"comparison approval")
    if r.get("status")=="failed":
        extra={"failure_code"}|({"download_diagnostic"} if "download_diagnostic" in r else set())
        require(set(r)==COMMON|extra and r["failure_code"] in FAILURES,"comparison failure")
        if "download_diagnostic" in r:
            require(r["failure_code"]=="overlay_download_failed","download diagnostic phase")
            from native_alpha_contents_fetch import canonical_download
            return dict(r,download_diagnostic=canonical_download(r["download_diagnostic"]))
        return dict(r)
    extra={"baseline_model_ms","fused_model_ms","baseline_within_2ms","fused_within_2ms","exact_frames","compared_frames","adapter"}
    require(set(r)==COMMON|extra and r.get("status") in ("passed","output_mismatch"),"comparison schema")
    require(type(r["exact_frames"]) is int and 0<=r["exact_frames"]<=6 and type(r["compared_frames"]) is int and r["compared_frames"]==6,"comparison frames")
    require((r["exact_frames"]==6)==(r["status"]=="passed"),"comparison parity")
    for variant in ("baseline","fused"):
        cost=r[variant+"_model_ms"];require(type(cost) in (float,int) and math.isfinite(cost) and cost>0,"comparison timing")
        require(r[variant+"_within_2ms"] is (cost<=2),"comparison threshold")
    a=r["adapter"]
    require(type(a) is dict and set(a)=={"vendor","device","software_flag"} and all(type(v) is int for v in a.values()) and a["vendor"]==4098 and 0<a["device"]<=65535 and a["software_flag"]==0,"comparison adapter")
    return dict(r)
def compare_after_baseline(root,package,overlay,verify,reference,devices,idle,run_mode,steam,exe,strategy,env):
    root,package=Path(root),Path(package)
    phase="baseline_invalid"
    try:
        a=verified_report(reference)
        require(a["device"] in devices,"baseline PCI identity")
        # Revalidate retained output files; don't trust a naked receipt.
        require(verify.verify(root)==reference,"baseline files changed")
        phase="not_idle";require(idle(),"not idle")
        phase="overlay_invalid";candidate=root/"fused-package"
        stage_fused(overlay,package,candidate)
        results=root/"fused-results";results.mkdir(mode=0o700)
        phase="not_idle";require(idle(),"not idle before control")
        phase="control_failed";require(run_mode(results,candidate,"bypass",steam,exe,strategy,env)==0,"fused control failed")
        phase="control_invalid";adapter,_=verify.receipts(results/"bypass/stdout.log","bypass")
        require(adapter==a,"fused control adapter mismatch")
        for i in range(3):verify.read_frame(results/"bypass"/f"out-{i}.f32")
        phase="not_idle";require(idle(),"not idle before fused probe")
        phase="probe_failed";require(run_mode(results,candidate,"probe",steam,exe,strategy,env)==0,"fused probe failed")
        phase="not_idle";require(idle(),"not idle after probe")
        phase="probe_invalid";return canonical(compare_reports(reference,verify.verify(results),devices))
    except Exception:
        return failure(phase)
