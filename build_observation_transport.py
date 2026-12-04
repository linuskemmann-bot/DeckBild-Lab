"""Exact published Lab 0.4.49 -> direct-input evidence controller, CI only."""
import ast,copy,json,sys,zipfile
from pathlib import Path
from build_provider_package import ROOT,validate,require,sha

def replace(s,a,b):
    require(s.count(a)==1)
    return s.replace(a,b)

base,out=map(Path,sys.argv[1:])
require(sha(base.read_bytes())=="2ef07674a92f9b67cb0379370cb10ef97c71084bd3a2eb3740b7c55f0cdeee52")
out.mkdir(parents=True,exist_ok=False)
dest=out/"DeckBild-Lab-0.4.50.zip"
here=Path(__file__).resolve().parent
with zipfile.ZipFile(base) as old:
    original=validate(old)
    s=old.read(ROOT+"fixed_measurement.py").decode()
    s=replace(s,'data={"lab_version":"0.4.49"', 'data={"lab_version":"0.4.50"')
    s=replace(s,'native_protocol=False;route_protocol=False','native_protocol=False;route_protocol=False;direct_protocol=False')
    s=replace(s,'            attached=True\n            route_protocol=', '            attached=True\n            direct_protocol=type(result.get("direct_input_protocol")) is int and result["direct_input_protocol"]==1\n            route_protocol=')
    s=replace(s,'        if route_protocol:\n            from observer_route_client import receipt', '''        if direct_protocol:
            from direct_input_client import receipt as direct_receipt
            data.update(await direct_receipt(self.bridge,run,attached and (ended or self.stop_requested)))
        if route_protocol:
            from observer_route_client import receipt''')
    f=old.read(ROOT+"fixed_report.py").decode()
    f=replace(f,'"0.4.48","0.4.49")','"0.4.48","0.4.49","0.4.50")')
    f=replace(f,'"observer_route_evidence","observer_route_status")','"observer_route_evidence","observer_route_status","direct_input_evidence","direct_input_status")')
    f=replace(f,'    from observer_route_client import validate_fields\n    validate_fields(data)', '''    from direct_input_client import validate_fields as validate_direct
    validate_direct(data)
    from observer_route_client import validate_fields
    validate_fields(data)''')
    f=replace(f,'            validate_fields(data,report["run_id"])','''            validate_fields(data,report["run_id"])
            from direct_input_client import validate_fields as validate_direct
            validate_direct(data,report["run_id"])''')
    changes={ROOT+"fixed_measurement.py":s.encode(),ROOT+"fixed_report.py":f.encode()}
    for n in ("package.json","plugin.json"):
        v=json.loads(old.read(ROOT+n));require(v["version"]=="0.4.49");v["version"]="0.4.50"
        changes[ROOT+n]=(json.dumps(v,indent=2)+"\n").encode()
    additions={ROOT+n:(here/n).read_bytes() for n in ("direct_input_schema.py","direct_input_client.py")}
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
