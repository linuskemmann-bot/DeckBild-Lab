"""Review-only package staging; exact CI archive, no downloads or game changes."""
import hashlib
import json
from pathlib import Path,PurePosixPath
import re
import stat
import zipfile

ARCHIVE_SHA="a374776f5b432527f3d05b7c727decf5c7e099c370ea94da3a45eeb7edebc4e9"
ARCHIVE_SIZE=120352523
CALLER="45e74daae5b7a180d4e37f103e6a0e511e7b2c24"
DLL="85a1c4caccbbbcdba2f6d7ab346f24ffbdeaa743"
RUN=47628252350
SOURCE=15978128370
REQUIRED={"README.txt","run-alpha-native-hardware-probe.py","verify-alpha-native-hardware-probe.py",
          "fixture/alpha-native-owner.exe","fixture/dxgi.dll","fixture/dxgi-original.dll","fixture/d3d12.dll",
          "fixture/d3d12core.dll","fixture/amd_fidelityfx_loader_dx12.dll","fixture/OptiScaler.ini"}
def require(ok,why):
    if not ok:raise ValueError(why)
def digest(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()
def valid_name(n):
    if not isinstance(n,str) or len(n)>180 or "\\" in n:return False
    p=PurePosixPath(n)
    if p.is_absolute() or p.as_posix()!=n or any(x in (".","..") for x in p.parts):return False
    return n in REQUIRED or (len(p.parts)==2 and p.parts[0]=="fixture" and bool(re.fullmatch(r"[a-zA-Z0-9_.-]+\.dll",p.name)))
def stage(source,target):
    source,target=Path(source),Path(target)
    require(source.is_file() and not source.is_symlink() and source.stat().st_size==ARCHIVE_SIZE,"archive_missing_or_size")
    require(digest(source)==ARCHIVE_SHA,"archive_hash")
    with zipfile.ZipFile(source) as z:
        infos=z.infolist()
        require(len(infos)<=80,"archive_entries")
        files={}
        for i in infos:
            if i.is_dir():
                require(i.filename=="fixture/","archive_directory");continue
            n=i.filename
            require(n not in files and (n=="package-manifest.json" or valid_name(n)),"archive_path")
            require(stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG),"archive_file_type")
            require(0<i.file_size<=128*1024*1024 and not i.flag_bits&1,"archive_file_size")
            files[n]=i
        require(sum(i.file_size for i in files.values())<=512*1024*1024,"archive_total")
        require("package-manifest.json" in files and files["package-manifest.json"].file_size<=32768,"manifest_missing")
        raw=z.read("package-manifest.json")
        m=json.loads(raw)
        require(m.get("schema")=="native-alpha-hardware-review-package-v1" and m.get("runtime_approved") is False
                and m.get("physical_game_approved") is False and m.get("qualified_software_run")==RUN and m.get("source_artifact")==SOURCE
                and m.get("caller_revision")==CALLER and m.get("dll_revision")==DLL,"manifest_identity")
        listed=m.get("files")
        require(type(listed) is dict and REQUIRED<=set(listed) and set(listed)==set(files)-{"package-manifest.json"},"manifest_file_set")
        target.mkdir(mode=0o700)
        for n,h in listed.items():
            require(type(h) is str and bool(re.fullmatch(r"[a-f0-9]{64}",h)),"manifest_hash")
            out=target/n;out.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            with z.open(files[n]) as inp,out.open("xb") as dst:
                for chunk in iter(lambda:inp.read(1024*1024),b""):dst.write(chunk)
            require(digest(out)==h,"file_hash")
        (target/"package-manifest.json").write_bytes(raw)
    return m
