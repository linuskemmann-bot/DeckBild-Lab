"""Exact published Lab 0.4.53 -> identity-gated 0.4.55 review candidate."""
import ast,copy,json,sys,zipfile
from pathlib import Path
from build_provider_package import ROOT,validate,require,sha

def replace(s,a,b):
    require(s.count(a)==1)
    return s.replace(a,b)

base,out=map(Path,sys.argv[1:])
require(sha(base.read_bytes())=="ab389bec543dae04d8f78506d3ca90d71b76089bab17ed0fdd93eca2cc24a038")
out.mkdir(parents=True,exist_ok=False)
dest=out/"DeckBild-Lab-0.4.55.zip"
here=Path(__file__).resolve().parent
with zipfile.ZipFile(base) as old:
    original=validate(old)
    s=old.read(ROOT+"fixed_measurement.py").decode()
    s=replace(s,'data={"lab_version":"0.4.53"', 'data={"lab_version":"0.4.55"')
    s=replace(s,'        finished=ended or self.stop_requested\n        if live_protocol:', '''        if live_protocol:
            # Snapshot before release. Missing or incompatible host identity
            # remains incomplete, but all independently valid data is retained.
            try:
                from runtime_identity_schema import canonical
                snap=await asyncio.wait_for(self.bridge.request(run,"runtime_identity_snapshot"),8)
                if snap.get("historical") is True and snap.get("evidence") is not None:
                    data["runtime_identity"]=canonical(snap["evidence"],run)
            except (ValueError,TypeError,KeyError,OSError,RuntimeError,asyncio.TimeoutError):
                pass
        finished=ended or self.stop_requested
        if live_protocol:''')
    s=replace(s,'ok=finished and data["input_acceptance"]["complete"]','''from runtime_identity_schema import qualified
            ok=finished and data["input_acceptance"]["complete"] and qualified(data.get("runtime_identity"),run)''')
    f=old.read(ROOT+"fixed_report.py").decode()
    f=replace(f,'"0.4.51","0.4.52","0.4.53")','"0.4.51","0.4.52","0.4.53","0.4.54","0.4.55")')
    f=replace(f,'"live_readback_evidence","live_readback_status","input_acceptance")','"live_readback_evidence","live_readback_status","input_acceptance","runtime_identity")')
    f=replace(f,'    validate_live(data)\n','''    validate_live(data)
    if "runtime_identity" in data:
        from runtime_identity_schema import canonical
        require(type(data["runtime_identity"]) is dict)
        canonical(data["runtime_identity"],data["runtime_identity"].get("run_id"))
''')
    f=replace(f,'            validate_live(data,report["run_id"])','''            validate_live(data,report["run_id"])
            if "runtime_identity" in data:
                from runtime_identity_schema import canonical
                canonical(data["runtime_identity"],report["run_id"])
            if name=="gameplay" and (report["stages"]["environment"].get("data") or {}).get("lab_version")=="0.4.55" and report["stages"]["gameplay"]["status"]=="passed" and "input_acceptance" in data:
                from runtime_identity_schema import qualified
                require(qualified(data.get("runtime_identity"),report["run_id"]))''')
    changes={ROOT+"fixed_measurement.py":s.encode(),ROOT+"fixed_report.py":f.encode(),
             ROOT+"live_readback_schema.py":(here/"live_readback_schema.py").read_bytes()}
    for n in ("package.json","plugin.json"):
        v=json.loads(old.read(ROOT+n));require(v["version"]=="0.4.53");v["version"]="0.4.55"
        changes[ROOT+n]=(json.dumps(v,indent=2)+"\n").encode()
    additions={ROOT+'runtime_identity_schema.py':(here/'runtime_identity_schema.py').read_bytes()}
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
