"""Exact published Lab 0.4.48 -> bounded observer route evidence, control only."""
import ast,copy,json,sys,zipfile
from pathlib import Path
from build_provider_package import ROOT,validate,require,sha

def replace(s,a,b):
    require(s.count(a)==1)
    return s.replace(a,b)

base,out=map(Path,sys.argv[1:])
require(sha(base.read_bytes())=="381fee036db2ac9baa7251ab3bea94948b7546ead4255c242c1e71af41d4e1a6")
out.mkdir(parents=True,exist_ok=False)
dest=out/"DeckBild-Lab-0.4.49.zip"
here=Path(__file__).resolve().parent
with zipfile.ZipFile(base) as old:
    original=validate(old)
    s=old.read(ROOT+"fixed_measurement.py").decode()
    s=replace(s,'data={"lab_version":"0.4.48"', 'data={"lab_version":"0.4.49"')
    s=replace(s,'attached=False;observation_error=None;native_protocol=False','attached=False;observation_error=None;native_protocol=False;route_protocol=False')
    s=replace(s,'            attached=True\n            native_protocol=', '            attached=True\n            route_protocol=type(result.get("route_evidence_protocol")) is int and result["route_evidence_protocol"]==1\n            native_protocol=')
    s=replace(s,'        if transport is not None:\n            data["observation_transport"]=transport','''        if route_protocol:
            from observer_route_client import receipt
            data.update(await receipt(self.bridge,run,attached and (ended or self.stop_requested)))
        if transport is not None:
            data["observation_transport"]=transport''')
    f=old.read(ROOT+"fixed_report.py").decode()
    f=replace(f,'"0.4.47","0.4.48")','"0.4.47","0.4.48","0.4.49")')
    f=replace(f,'("render_inputs","native_render_evidence","native_evidence_status","observation_transport")','("render_inputs","native_render_evidence","native_evidence_status","observation_transport","observer_route_evidence","observer_route_status")')
    f=replace(f,'    if "observation_transport" in data:', '''    from observer_route_client import validate_fields
    validate_fields(data)
    if "observation_transport" in data:''')
    f=replace(f,'        if row["status"]=="passed":','''        if name=="gameplay" and data is not None:
            from observer_route_client import validate_fields
            validate_fields(data,report["run_id"])
        if row["status"]=="passed":''')
    changes={ROOT+"fixed_measurement.py":s.encode(),ROOT+"fixed_report.py":f.encode()}
    for n in ("package.json","plugin.json"):
        v=json.loads(old.read(ROOT+n));require(v["version"]=="0.4.48");v["version"]="0.4.49"
        changes[ROOT+n]=(json.dumps(v,indent=2)+"\n").encode()
    additions={ROOT+n:(here/n).read_bytes() for n in ("observer_route_schema.py","observer_route_client.py")}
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
