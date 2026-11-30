"""Package an experimental build and its exact patched source for CI review.
Never installs anything; no Steam files, credentials, or build caches included.
"""
import argparse, hashlib, json, pathlib, shutil, subprocess, zipfile

PIN="90d9568d576d93ebb2d6c1c207596d21e9900651"
HERE=pathlib.Path(__file__).resolve().parent

def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()

def git(root,*args):
    return subprocess.check_output(["git","-C",str(root),*args])

def package(root,dll,dest):
    root=root.resolve();dll=dll.resolve();dest=dest.resolve()
    if git(root,"rev-parse","HEAD").decode().strip()!=PIN:
        raise ValueError("unexpected upstream")
    expected=(root/"x64"/"Release").resolve()
    if dll.name.casefold()!="optiscaler.dll":raise ValueError(f"unexpected binary name: {dll.name}")
    if not dll.is_file():raise ValueError(f"binary missing: {dll}")
    if not dll.is_relative_to(expected):raise ValueError(f"binary outside build directory: {dll}; expected {expected}")
    paths=set(git(root,"ls-files","--recurse-submodules","-z").decode("utf-8").split("\0"))
    paths.discard("")
    paths.add("OptiScaler/inputs/DeckBildProbe.h")
    if "LICENSE" not in paths or "OptiScaler/inputs/FfxApi_Dx12.cpp" not in paths:
        raise ValueError("missing corresponding source")
    dest.mkdir(parents=True,exist_ok=False)
    source=dest/"OptiScaler-corresponding-source.zip"
    with zipfile.ZipFile(source,"w",zipfile.ZIP_DEFLATED,compresslevel=5,allowZip64=True) as z:
        for rel in sorted(paths):
            p=root/rel
            if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(root):
                raise ValueError("unexpected source entry: "+rel)
            z.write(p,"OptiScaler/"+rel)
        for name in ("instrument.py","DeckBildProbe.h","package_candidate.py","README.md"):
            z.write(HERE/name,"DeckBild-experiment/"+name)
        z.write(HERE.parent.parent/".github/workflows/optiscaler-experiment.yml",
                "DeckBild-experiment/optiscaler-experiment.yml")
        z.writestr("DeckBild-experiment/UPSTREAM.txt",
                   PIN+"\n"+git(root,"submodule","status","--recursive").decode())
    with zipfile.ZipFile(source) as z:
        if z.testzip() is not None:raise ValueError("damaged source archive")
    target=dest/"OptiScaler.dll"
    shutil.copyfile(dll,target)
    shutil.copyfile(root/"LICENSE",dest/"LICENSE")
    manifest={"schema":1,"channel":"experimental-ci-only","upstream_commit":PIN,
              "experiment_commit":git(HERE,"rev-parse","HEAD").decode().strip(),
              "dll_sha256":digest(target),"source_sha256":digest(source),
              "source_entries":len(paths),"device_tested":False,"installation_approved":False}
    (dest/"candidate.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
    (dest/"README.txt").write_text(
        "Experimental CI artifact, not an approved installer. Do not replace a working DLL. "
        "Contains the exact patched upstream tracked files, recursive submodule files and build procedure. "
        "Upstream license and third-party notices remain applicable. Device and rollback tests pending.\n",
        encoding="utf-8")
    print(json.dumps(manifest))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("checkout",type=pathlib.Path)
    p.add_argument("dll",type=pathlib.Path)
    p.add_argument("output",type=pathlib.Path)
    a=p.parse_args();package(a.checkout,a.dll,a.output)
