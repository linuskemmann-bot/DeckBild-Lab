"""Exact published Lab 0.4.53 -> resource-state admission schema, preserve acceptance."""
import ast,copy,json,sys,zipfile
from pathlib import Path
from build_provider_package import ROOT,validate,require,sha

def replace(s,a,b):
    require(s.count(a)==1)
    return s.replace(a,b)

base,out=map(Path,sys.argv[1:])
require(sha(base.read_bytes())=="ab389bec543dae04d8f78506d3ca90d71b76089bab17ed0fdd93eca2cc24a038")
out.mkdir(parents=True,exist_ok=False)
dest=out/"DeckBild-Lab-0.4.54.zip"
here=Path(__file__).resolve().parent
with zipfile.ZipFile(base) as old:
    original=validate(old)
    s=old.read(ROOT+"fixed_measurement.py").decode()
    s=replace(s,'data={"lab_version":"0.4.53"', 'data={"lab_version":"0.4.54"')
    f=old.read(ROOT+"fixed_report.py").decode()
    f=replace(f,'"0.4.51","0.4.52","0.4.53")','"0.4.51","0.4.52","0.4.53","0.4.54")')
    changes={ROOT+"fixed_measurement.py":s.encode(),ROOT+"fixed_report.py":f.encode(),
             ROOT+"live_readback_schema.py":(here/"live_readback_schema.py").read_bytes()}
    for n in ("package.json","plugin.json"):
        v=json.loads(old.read(ROOT+n));require(v["version"]=="0.4.53");v["version"]="0.4.54"
        changes[ROOT+n]=(json.dumps(v,indent=2)+"\n").encode()
    additions={}
    require(set(changes)<=original and not(set(additions)&original))
    with zipfile.ZipFile(dest,"w",zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for i in old.infolist():z.writestr(copy.copy(i),changes.get(i.filename,old.read(i)))
        for n,b in additions.items():
            i=zipfile.ZipInfo(n);i.create_system=3;i.external_attr=0o100644<<16;i.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(i,b)
    with zipfile.ZipFile(dest) as z:
        require(validate(z)==original|set(additions))
        require({n for n in original if z.read(n)!=old.read(n)}==set(changes))
        require(all(z.getinfo(n).external_attr==old.getinfo(n).external_attr for n in original))
        for n in z.namelist():
            if n.endswith(".py"):ast.parse(z.read(n).decode("utf-8-sig"))
        z.extractall(out/"fixture")
(out/"SHA256SUMS").write_text(sha(dest.read_bytes())+"  "+dest.name+"\n")
