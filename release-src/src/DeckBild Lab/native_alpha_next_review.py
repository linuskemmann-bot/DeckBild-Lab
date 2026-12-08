"""Review-only next-generation fixture staging.

The currently measured specialization can be materialized directly from the
original verified base archive plus its pinned overlay. The preceding fusion
is not needed: only dxgi.dll changed in either overlay. All shared files are
checked against the original base manifest. No user-provided executable paths,
no game writes, no dynamic manifest trust and no production approval.
"""
import json,shutil,stat,zipfile
from pathlib import Path
from native_alpha_probe_package import ARCHIVE_SHA,digest
from native_alpha_comparison import MANIFEST as FUSION,require
from native_alpha_specialization import (MANIFEST as CURRENT,OVERLAY_SHA as CURRENT_SHA,OVERLAY_SIZE as CURRENT_SIZE)

PROFILE_SHA="f1d304c43d3a00b4640e0c92d424059a66723317376799342599125852344183"
PROFILE_SIZE=6756527
PROFILE=dict(schema="native-alpha-specialized-profile-overlay-v1",base_archive_sha256=ARCHIVE_SHA,
    reference_overlay_sha256=CURRENT_SHA,reference_dll_sha256=CURRENT["candidate_dll_sha256"],
    original_caller_sha256=CURRENT["caller_sha256"],timing_revision="93e882b3bd4c1319138b33d43f90ccee21312ebd",
    timing_dll_sha256="00a2da74d5a398446f4c478999ba7e025cec890ad495ffee744f962a5a48011f",timing_dll_size=27643904,
    timing_caller_sha256="2092aaf92382a2cc3ea95d3801ed572d8212988172d29b831285d9b7163bcb47",timing_caller_size=332288,
    qualified_software_run=48086014970,source_artifact=16180315779,comparison_artifact=16179122329,
    runtime_approved=False,physical_game_approved=False,physical_hardware_attested=False)

def base_hashes(base):
    """The base must have been produced by the existing archive stage()."""
    base=Path(base)
    require(base.is_dir() and not base.is_symlink(),"base directory")
    manifest=base/"package-manifest.json"
    require(manifest.is_file() and not manifest.is_symlink() and manifest.stat().st_size<=32768,"base manifest")
    m=json.loads(manifest.read_bytes())
    require(m["schema"]=="native-alpha-hardware-review-package-v1" and m["runtime_approved"] is False and m["physical_game_approved"] is False,"base identity")
    listed=m["files"]
    require(listed["fixture/dxgi.dll"]==FUSION["base_dll_sha256"] and listed["fixture/alpha-native-owner.exe"]==CURRENT["caller_sha256"],"base binary pins")
    names={n.removeprefix("fixture/"):h for n,h in listed.items() if n.startswith("fixture/")}
    require(all(Path(n).name==n and n not in ("",".","..") for n in names),"base fixture names")
    return names

def verify_fixture(package,expected):
    require(package.is_dir() and not package.is_symlink(),"fixture package")
    source=package/"fixture"
    require(source.is_dir() and not source.is_symlink(),"fixture directory")
    require({p.name for p in source.iterdir()}==set(expected),"fixture entries")
    for n,h in expected.items():
        p=source/n
        require(p.is_file() and not p.is_symlink() and digest(p)==h,"fixture integrity")
    return source

def _stage(overlay,source_package,target,expected,sha,size,manifest,replacements):
    # All arguments other than local paths are constants owned by the module.
    overlay,source_package,target=map(Path,(overlay,source_package,target))
    require(source_package.parent==target.parent and not target.exists() and not target.is_symlink(),"isolated target")
    require(overlay.is_file() and not overlay.is_symlink() and overlay.stat().st_size==size and digest(overlay)==sha,"overlay pin")
    source=verify_fixture(source_package,expected)
    require(set(replacements)<=set(expected),"replacement names")
    with zipfile.ZipFile(overlay) as z:
        infos=z.infolist()
        entries={"manifest.json",*(entry for entry,_,_ in replacements.values())}
        require(len(infos)==len(entries) and {i.filename for i in infos}==entries,"overlay paths")
        require(all(not i.is_dir() and not i.flag_bits&1 and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) for i in infos),"overlay file type")
        require(z.getinfo("manifest.json").file_size<=8192 and json.loads(z.read("manifest.json"))==manifest,"overlay provenance")
        require(all(z.getinfo(entry).file_size==length for entry,_,length in replacements.values()),"overlay size")
        require(shutil.disk_usage(target.parent).free>=768*1024*1024,"comparison disk space")
        target.mkdir(mode=0o700)
        try:
            dest=target/"fixture";dest.mkdir(mode=0o700)
            for name in expected:
                if name not in replacements:shutil.copyfile(source/name,dest/name)
            for name,(entry,h,length) in replacements.items():
                with z.open(entry) as inp,(dest/name).open("xb") as out:shutil.copyfileobj(inp,out,1024*1024)
                require((dest/name).stat().st_size==length and digest(dest/name)==h,"replacement integrity")
            final=dict(expected,**{name:spec[1] for name,spec in replacements.items()})
            verify_fixture(target,final)
            verify_fixture(source_package,expected)
        except Exception:
            shutil.rmtree(target);raise
    return dict(manifest)

def stage_current(overlay,base,target):
    # The current overlay's exact provenance includes the previous fusion hash
    # and DLL identity; it is unnecessary to execute or materialize that DLL.
    require(CURRENT["reference_dll_sha256"]==FUSION["fused_dll_sha256"],"reference chain")
    return _stage(overlay,base,target,base_hashes(base),CURRENT_SHA,CURRENT_SIZE,CURRENT,
        {"dxgi.dll":("specialized-dxgi.dll",CURRENT["candidate_dll_sha256"],CURRENT["candidate_dll_size"])})

def current_hashes(base):
    return dict(base_hashes(base),**{"dxgi.dll":CURRENT["candidate_dll_sha256"]})

def stage_current_profile(overlay,base,current,target):
    base,current,target=map(Path,(base,current,target))
    require(base.parent==current.parent==target.parent,"isolated reference")
    return _stage(overlay,current,target,current_hashes(base),PROFILE_SHA,PROFILE_SIZE,PROFILE,
        {"dxgi.dll":("timing-dxgi.dll",PROFILE["timing_dll_sha256"],PROFILE["timing_dll_size"]),
         "alpha-native-owner.exe":("timing-alpha-native-owner.exe",PROFILE["timing_caller_sha256"],PROFILE["timing_caller_size"])})

TILE_SHA="4066fe22843d4f7b1439b9353870e084beacf7d3687c85126c2ff33f6a08cffa"
TILE_SIZE=6593085
TILE=dict(schema="native-alpha-residual-tile-overlay-v1",base_archive_sha256=ARCHIVE_SHA,
    reference_overlay_sha256=CURRENT_SHA,reference_dll_sha256=CURRENT["candidate_dll_sha256"],
    caller_sha256=CURRENT["caller_sha256"],caller_revision=CURRENT["caller_revision"],
    candidate_dll_revision="fa45d09601864566c34121f463a309f0f8e046fa",
    candidate_dll_sha256="5afb574b4004c797e6656d619708cca5c5fab3a5161939c504f11f56b5344bc0",candidate_dll_size=27705344,
    qualified_software_run=48086418971,source_artifact=16180620924,comparison_artifact=16180173091,
    runtime_approved=False,physical_game_approved=False,physical_hardware_attested=False)
def stage_current_tile(overlay,base,current,target):
    base,current,target=map(Path,(base,current,target))
    require(base.parent==current.parent==target.parent,"isolated reference")
    return _stage(overlay,current,target,current_hashes(base),TILE_SHA,TILE_SIZE,TILE,
        {"dxgi.dll":("tiled-dxgi.dll",TILE["candidate_dll_sha256"],TILE["candidate_dll_size"])})

PACK_STEM_SHA="f8288b5bffdfaf80c16f28c953f6d67a0ffb77d61bd27347216cde9bc62911b0"
PACK_STEM_SIZE=6613238
PACK_STEM=dict(schema="native-alpha-pack-stem-overlay-v1",base_archive_sha256=ARCHIVE_SHA,
    reference_overlay_sha256=CURRENT_SHA,reference_dll_sha256=CURRENT["candidate_dll_sha256"],
    caller_sha256=CURRENT["caller_sha256"],caller_revision=CURRENT["caller_revision"],
    candidate_dll_revision="e340e021e7b1cfbd2f8eeeda688e3164fede4ab0",
    candidate_dll_sha256="2e5879b6e2eb6c4b9c92a497ed480da0ca56c2629453e7680677c518e92c7ab4",candidate_dll_size=27873280,
    qualified_software_run=48087507401,source_artifact=16178664447,comparison_artifact=16180627489,
    runtime_approved=False,physical_game_approved=False,physical_hardware_attested=False)
def stage_current_pack_stem(overlay,base,current,target):
    base,current,target=map(Path,(base,current,target))
    require(base.parent==current.parent==target.parent,"isolated reference")
    return _stage(overlay,current,target,current_hashes(base),PACK_STEM_SHA,PACK_STEM_SIZE,PACK_STEM,
        {"dxgi.dll":("pack-stem-dxgi.dll",PACK_STEM["candidate_dll_sha256"],PACK_STEM["candidate_dll_size"])})


# The legacy device-eligible variants retain precisely their existing
# immutable identities. One table is consumed by fetch, staging and receipt
# routing; no network response can add a new variant or alter its pins.
VARIANTS={
    "pack_stem":dict(fetch_key="pack-stem",file="pack-stem-overlay.zip",
        sha256=PACK_STEM_SHA,size=PACK_STEM_SIZE,stage=stage_current_pack_stem,
        download_label="Pack-Stem-Paket wird geprüft",progress_label="V11 Pack-Stem Vergleich"),
    "tile":dict(fetch_key="tile",file="residual-tile-overlay.zip",
        sha256=TILE_SHA,size=TILE_SIZE,stage=stage_current_tile,
        download_label="Residual-Tile-Paket wird geprüft",progress_label="V11 Residual-Tile Vergleich"),
    "profile":dict(fetch_key="profile",file="specialized-profile-overlay.zip",
        sha256=PROFILE_SHA,size=PROFILE_SIZE,stage=stage_current_profile,
        download_label="GPU-Profilingpaket wird geprüft",progress_label="GPU-Detailmessung der Spezialisierung"),
}
ORDER=tuple(VARIANTS)
def stage_variant(variant,overlay,base,current,target):
    return VARIANTS[variant]["stage"](overlay,base,current,target)
