"""Explicit shadow-only native candidate contract.

Not registered in the production variant order. No fetch, launch, updater,
credentials or privilege change. The caller must supply a previously verified
reference from stage_current and the exact local, pinned review DLL.
"""
import re,shutil,stat
from pathlib import Path
from native_alpha_probe_package import digest
from native_alpha_next_review import current_hashes,verify_fixture,CURRENT
from native_alpha_comparison import require
ID="pack_stem_tile"
DLL_SHA="dd41e84837bb79bd691181ab495c2d8328b1a50891cc8b11c8d1643b5f608b8a"
DLL_SIZE=27934720
HOST_REVISION="649a41014225f3e67031e6f429482ab5bad19131"
MATRIX_RUN=48151504121
def contract():
    return dict(schema="deckbild-lab-shadow-candidate-v1",id=ID,
        host_revision=HOST_REVISION,matrix_run=MATRIX_RUN,
        dll_sha256=DLL_SHA,dll_bytes=DLL_SIZE,
        reference_dll_sha256=CURRENT["candidate_dll_sha256"],caller_sha256=CURRENT["caller_sha256"],
        review_only=True,device_handoff_verified=False,runtime_approved=False,
        physical_game_approved=False,publication_authorized=False)
def _stage_raw(reference,target,candidate,expected,pin,size):
    # All public-call pins are constants from the reviewed source contract.
    # This helper is not a network trust boundary or an execution API.
    reference,target,candidate=map(Path,(reference,target,candidate))
    require(reference.parent==target.parent and reference!=target and not target.exists() and not target.is_symlink(),"isolated target")
    require(type(expected) is dict and "dxgi.dll" in expected and "alpha-native-owner.exe" in expected and 2<=len(expected)<=80,"fixture inventory")
    require(all(re.fullmatch(r"[A-Za-z0-9_.-]{1,120}",n) and n not in (".","..") and re.fullmatch(r"[a-f0-9]{64}",h) for n,h in expected.items()) and len({n.casefold() for n in expected})==len(expected),"fixture names/hashes")
    require(re.fullmatch(r"[a-f0-9]{64}",pin) and pin!=expected["dxgi.dll"] and type(size) is int and 0<size<=64*1024*1024,"candidate pin")
    require(candidate.is_file() and not candidate.is_symlink() and candidate.stat().st_size==size and digest(candidate)==pin and not candidate.resolve().is_relative_to(reference.resolve()),"candidate identity")
    source=verify_fixture(reference,expected)
    require(sum((source/n).stat().st_size for n in expected if n!="dxgi.dll")+size<=512*1024*1024,"fixture extent")
    require(shutil.disk_usage(target.parent).free>=768*1024*1024,"review disk space")
    target.mkdir(mode=0o700)
    try:
        dest=target/"fixture";dest.mkdir(mode=0o700)
        for n in sorted(expected):
            inp=candidate if n=="dxgi.dll" else source/n
            with inp.open("rb") as a,(dest/n).open("xb") as b:shutil.copyfileobj(a,b,1024*1024)
        verify_fixture(target,dict(expected,**{"dxgi.dll":pin}))
        verify_fixture(reference,expected)
        require(candidate.stat().st_size==size and digest(candidate)==pin,"source changed")
    except Exception:
        shutil.rmtree(target);raise
def stage_bound_candidate(candidate_id,dll,base,current,target):
    require(candidate_id==ID,"candidate not reviewed")
    base,current,target=map(Path,(base,current,target))
    require(base.parent==current.parent==target.parent,"isolated reference")
    pins=current_hashes(base)
    require(pins["dxgi.dll"]==CURRENT["candidate_dll_sha256"] and pins["alpha-native-owner.exe"]==CURRENT["caller_sha256"],"reference/caller identity")
    _stage_raw(current,target,dll,pins,DLL_SHA,DLL_SIZE)
    return contract()
