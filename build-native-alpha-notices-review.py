"""Add third-party notices and exact public-source provenance to diagnostic review.
No license grant for project-owned additions. No binary or code changes.
"""
import copy,hashlib,importlib.util,json,sys,zipfile
from pathlib import Path
spec=importlib.util.spec_from_file_location("builder",Path(__file__).with_name("build-native-alpha-lab-review.py"))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
PREFIX=m.PREFIX
BASE_SHA="79e07a8698dd2328dadbe650271375a80087ea6be8404b6a6b05a55ffe01f6b3"
NAMES=("OptiScaler-GPL-3.0.txt","AMD-FidelityFX-license.md","DXVK-LICENSE.txt","VKD3D-LGPL-2.1.txt","VKD3D-COPYING.txt")
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def build(base,evidence,out):
    assert digest(base)==BASE_SHA
    proof=json.loads((evidence/"updater-preflight.json").read_text())
    assert proof["status"]=="passed" and proof["package_sha256"]==BASE_SHA and proof["published"] is False
    root=PREFIX+"native-alpha-probe/third-party/"
    additions={root+n:(evidence/"licenses"/n).read_bytes() for n in NAMES}
    for v in additions.values():assert 0<len(v)<2*1024*1024
    source=evidence/"source"
    assert (source/"upstream.patch").is_file() and (source/"deckbild-qualified-weights.h").is_file()
    provenance={"schema":"native-alpha-source-provenance-v1","candidate_sha256_before_notices":BASE_SHA,
        "native_review_dll_build":"85a1c4caccbbbcdba2f6d7ab346f24ffbdeaa743","caller_build":"45e74daae5b7a180d4e37f103e6a0e511e7b2c24",
        "upstream_optiscaler":"90d9568d576d93ebb2d6c1c207596d21e9900651",
        "sdk_revision":"7539ae8b6568ad29ed78a753404351daf3b5cca7","dxvk":"v2.7.1","vkd3d_proton":"v3.0.1",
        "source_evidence_artifact":16004597559,
        "source_evidence_files":{p.name:digest(p) for p in sorted(source.iterdir()) if p.is_file()},
        "distribution_approved":False,"runtime_approved":False}
    additions[root+"source-provenance.json"]=(json.dumps(provenance,indent=2)+"\n").encode()
    additions[root+"SOURCE-REVIEW.txt"]=(evidence/"README.txt").read_bytes()
    out.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(base) as old:
        original=m.entries(old)
        assert not set(original)&set(additions)
        with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED,compresslevel=5) as z:
            for n,i in original.items():z.writestr(copy.copy(i),old.read(i))
            for n,data in additions.items():
                i=zipfile.ZipInfo(n,(2024,1,1,0,0,0));i.compress_type=zipfile.ZIP_DEFLATED;i.external_attr=0o100644<<16
                z.writestr(i,data)
        with zipfile.ZipFile(out) as z:
            assert set(m.entries(z))==set(original)|set(additions)
            assert all(old.read(n)==z.read(n) and old.getinfo(n).external_attr==z.getinfo(n).external_attr for n in original)
            assert z.testzip() is None
            assert all(z.read(n)==v for n,v in additions.items())
    print("NOTICE_ONLY_OVERLAY_PASS",json.dumps({"new_files":sorted(additions),"unchanged_original_entries":len(original),"package_sha256":digest(out),"published":False}))
if __name__=="__main__":build(*map(Path,sys.argv[1:]))
