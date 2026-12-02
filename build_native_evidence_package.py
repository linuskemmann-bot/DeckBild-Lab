"""Build the next Lab test update from the exact published, qualified 0.4.32.
Do not install the research GPU probe or modify the rendering binaries.
"""
import argparse,ast,copy,hashlib,json,stat,zipfile
from pathlib import Path,PurePosixPath
ROOT="DeckBild Lab/"
BASE_SHA="64fa77cc77f7205387343a8d83687863a11e698f6bded0716d6cec52854d9c8f"
PYTHON=("fixed_measurement.py","fixed_report.py","native_route.py")
def sha(data):return hashlib.sha256(data).hexdigest()
def require(value):
    if not value:raise ValueError("package invariant")
def validate(z):
    seen=set();total=0
    for i in z.infolist():
        p=PurePosixPath(i.filename)
        require(p.parts and p.parts[0]=="DeckBild Lab" and not p.is_absolute() and ".." not in p.parts and "\\" not in i.filename and not stat.S_ISLNK(i.external_attr>>16) and i.filename not in seen)
        seen.add(i.filename);total+=i.file_size
        require(total<=256*1024**2 and len(seen)<=20000)
    require(z.testzip() is None)
    return seen
def build(base,source,out):
    require(sha(base.read_bytes())==BASE_SHA)
    out.mkdir(parents=True,exist_ok=False)
    dest=out/"DeckBild-Lab-0.4.33.zip"
    with zipfile.ZipFile(base) as old:
        original=validate(old)
        changes={ROOT+n:(source/n).read_bytes() for n in PYTHON}
        for name in ("package.json","plugin.json"):
            d=json.loads(old.read(ROOT+name));require(d["version"]=="0.4.32");d["version"]="0.4.33"
            changes[ROOT+name]=(json.dumps(d,indent=2)+"\n").encode()
        require(set(changes)<=original)
        require(ROOT+'native_abi.py' not in original)
        new={ROOT+'native_abi.py':(source/'native_abi.py').read_bytes()}
        with zipfile.ZipFile(dest,"w",zipfile.ZIP_DEFLATED,compresslevel=5) as z:
            for i in old.infolist():z.writestr(copy.copy(i),changes.get(i.filename,old.read(i)))
            for n,v in new.items():
                info=zipfile.ZipInfo(n);info.create_system=3;info.external_attr=0o100644<<16;info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,v)
        with zipfile.ZipFile(dest) as z:
            require(validate(z)==original|set(new))
            require(all(z.getinfo(n).external_attr==old.getinfo(n).external_attr for n in original))
            require({n for n in original if z.read(n)!=old.read(n)}=={n for n,v in changes.items() if old.read(n)!=v})
            for n in original|set(new):
                if n.endswith(".py"):ast.parse(z.read(n).decode("utf-8-sig"))
            require(all("native-render-probe" not in n for n in original))
            z.extractall(out/"fixture")
    (out/"SHA256SUMS").write_text(sha(dest.read_bytes())+"  "+dest.name+"\n")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for arg in ("base","source","out"):p.add_argument(arg,type=Path)
    a=p.parse_args();build(a.base,a.source,a.out)
