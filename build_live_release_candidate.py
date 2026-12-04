"""Exact published Lab 0.4.50 -> experimental live GPU receipt transport only."""
import ast,copy,json,sys,zipfile
from pathlib import Path
from build_provider_package import ROOT,validate,require,sha

def replace(s,a,b):
    require(s.count(a)==1)
    return s.replace(a,b)

base,out=map(Path,sys.argv[1:])
require(sha(base.read_bytes())=="0d26e57ac004b45059698b3d026d5ebe67120c76c354f0b42460141656708716")
out.mkdir(parents=True,exist_ok=False)
dest=out/"DeckBild-Lab-0.4.51.zip"
here=Path(__file__).resolve().parent
with zipfile.ZipFile(base) as old:
    original=validate(old)
    s=old.read(ROOT+"fixed_measurement.py").decode()
    s=replace(s,'native_protocol=False;route_protocol=False;direct_protocol=False','native_protocol=False;route_protocol=False;direct_protocol=False;live_protocol=False')
    s=replace(s,'            attached=True\n            direct_protocol=', '            attached=True\n            live_protocol=type(result.get("live_readback_protocol")) is int and result["live_readback_protocol"]==1\n            direct_protocol=')
    s=replace(s,'        if direct_protocol:\n            from direct_input_client import receipt as direct_receipt', '''        if live_protocol:
            from live_readback_client import receipt as live_receipt
            data.update(await live_receipt(self.bridge,run,attached and (ended or self.stop_requested)))
        if direct_protocol:
            from direct_input_client import receipt as direct_receipt''')
    f=old.read(ROOT+"fixed_report.py").decode()
    f=replace(f,'"direct_input_evidence","direct_input_status")','"direct_input_evidence","direct_input_status","live_readback_evidence","live_readback_status")')
    f=replace(f,'    from direct_input_client import validate_fields as validate_direct\n    validate_direct(data)', '''    from live_readback_client import validate_fields as validate_live
    validate_live(data)
    from direct_input_client import validate_fields as validate_direct
    validate_direct(data)''')
    f=replace(f,'            validate_direct(data,report["run_id"])','''            validate_direct(data,report["run_id"])
            from live_readback_client import validate_fields as validate_live
            validate_live(data,report["run_id"])''')
    f=replace(f,'        result[role]={"status":', '''        # Historical reports retain their original canonical derivation. New
        # protocol receipts distinguish metadata from actual GPU statistics.
        if "live_readback_status" in data:
            from live_readback_schema import canonical as canonical_live,summarize
            direct=data.get("direct_input_evidence") or {}
            for row in direct.get("rows",[]):
                size=row[role+"_size"];fmt=row[role+"_fmt"]
                if all(size) and fmt:
                    item={"width":size[0],"height":size[1],"format_id":fmt}
                    if role=="motion":item["motion_scale"]=row["motion_scale"]
                    if item not in descriptors and len(descriptors)<16:descriptors.append(item)
            receipt=data.get("live_readback_evidence")
            if receipt is not None:
                for row in canonical_live(receipt,receipt["run_id"])["rows"]:
                    stat=summarize(row["counters"])[metric]
                    if stat is not None:values.append(stat)
        result[role]={"status":''')
    s=replace(s,'data={"lab_version":"0.4.50"', 'data={"lab_version":"0.4.51"')
    f=replace(f,'"0.4.49","0.4.50")','"0.4.49","0.4.50","0.4.51")')
    changes={ROOT+"fixed_measurement.py":s.encode(),ROOT+"fixed_report.py":f.encode()}
    for n in ("package.json","plugin.json"):
        v=json.loads(old.read(ROOT+n));require(v["version"]=="0.4.50");v["version"]="0.4.51"
        changes[ROOT+n]=(json.dumps(v,indent=2)+"\n").encode()
    additions={ROOT+n:(here/n).read_bytes() for n in ("live_readback_schema.py","live_readback_client.py")}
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
