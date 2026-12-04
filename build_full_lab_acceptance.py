"""Exact published Lab 0.4.51 -> complete Lab acceptance of actual readbacks."""
import ast,copy,json,sys,zipfile
from pathlib import Path
from build_provider_package import ROOT,validate,require,sha

def replace(s,a,b):
    require(s.count(a)==1)
    return s.replace(a,b)

base,out=map(Path,sys.argv[1:])
require(sha(base.read_bytes())=="31dc4ee8b4af5ef08549e306a20c405a55b73d73d8c78bc379c8552d4de5181b")
out.mkdir(parents=True,exist_ok=False)
dest=out/"DeckBild-Lab-0.4.52.zip"
here=Path(__file__).resolve().parent
with zipfile.ZipFile(base) as old:
    original=validate(old)
    s=old.read(ROOT+"fixed_measurement.py").decode()
    s=replace(s,'data={"lab_version":"0.4.51"', 'data={"lab_version":"0.4.52"')
    s=replace(s,'        finished=ended or self.stop_requested\n        ok=finished and self.elapsed>=120 and pstatus==ostatus=="passed"', '''        finished=ended or self.stop_requested
        if live_protocol:
            from gameplay_acceptance import evaluate
            data["input_acceptance"]=evaluate(data,run)
            # New protocol success must prove actual GPU data, not the legacy backend.
            ok=finished and data["input_acceptance"]["complete"]
        else:ok=finished and self.elapsed>=120 and pstatus==ostatus=="passed"''')
    f=old.read(ROOT+"fixed_report.py").decode()
    f=replace(f,'"live_readback_evidence","live_readback_status")','"live_readback_evidence","live_readback_status","input_acceptance")')
    f=replace(f,'    validate_live(data)\n','''    validate_live(data)
    if "input_acceptance" in data:
        from gameplay_acceptance import evaluate
        a=data["input_acceptance"];require(type(a) is dict and type(a.get("run_id")) is str and a==evaluate(data,a["run_id"]))
''')
    f=replace(f,'            validate_live(data,report["run_id"])','''            validate_live(data,report["run_id"])
            if "input_acceptance" in data:
                require(data["input_acceptance"]["run_id"]==report["run_id"])''')
    f=replace(f,'            if name=="gameplay":require(data["duration_s"]>=120 and data["performance_status"]==data["observation_status"]=="passed")','''            if name=="gameplay":
                if "input_acceptance" in data:require(data["input_acceptance"]["complete"] is True)
                else:require(data["duration_s"]>=120 and data["performance_status"]==data["observation_status"]=="passed")''')
    f=replace(f,'"0.4.50","0.4.51")','"0.4.50","0.4.51","0.4.52")')
    changes={ROOT+"fixed_measurement.py":s.encode(),ROOT+"fixed_report.py":f.encode()}
    for n in ("package.json","plugin.json"):
        v=json.loads(old.read(ROOT+n));require(v["version"]=="0.4.51");v["version"]="0.4.52"
        changes[ROOT+n]=(json.dumps(v,indent=2)+"\n").encode()
    additions={ROOT+"gameplay_acceptance.py":(here/"gameplay_acceptance.py").read_bytes()}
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
