"""Exact published Lab 0.4.46 -> observation transport candidate.

Only Python control/validation and manifests change. No new GPU payload,
game-file edits, or new diagnostics controls.
"""
import ast,copy,hashlib,json,sys,zipfile
from pathlib import Path
from build_provider_package import ROOT,validate,require,sha

def replace(s,a,b):
    require(s.count(a)==1)
    return s.replace(a,b)
base,out=map(Path,sys.argv[1:])
require(sha(base.read_bytes())=="975b7372b5d3db83978129efa04b4780b6a77199e29f96111f2bb1835e8a02ae")
out.mkdir(parents=True,exist_ok=False)
dest=out/"DeckBild-Lab-0.4.47.zip"
here=Path(__file__).resolve().parent
with zipfile.ZipFile(base) as old:
    original=validate(old)
    s=old.read(ROOT+"fixed_measurement.py").decode()
    s=replace(s,'data={"lab_version":"0.4.46"', 'data={"lab_version":"0.4.47"')
    s=replace(s,'if code in ("bridge_unavailable","observation_invalid_receipt","bridge_failed","session_missing","invalid_phase","response_limit"):return code',
              'if code in ("bridge_unavailable","observation_invalid_receipt","bridge_failed","session_missing","invalid_phase","response_limit","observation_collect_failed","bridge_probe_failed","observer_profile_check_failed","observation_module_unavailable","observation_journal_failed"):return code')
    s=replace(s,'    async def measure_game(self):','''    async def final_observation(self,run,ended):
        from observation_transport import final_receipt
        return await final_receipt(self.bridge,run,ended)
    async def measure_game(self):''')
    s=replace(s,'        obs=None\n        if attached and (ended or self.stop_requested):',
                '        obs=None;transport=None\n        if attached and (ended or self.stop_requested):')
    s=replace(s,'                obs=(await self.bridge.request(run,"collect" if ended else "snapshot"))["report"];observation_encode(obs)',
                '                obs,transport=await self.final_observation(run,ended);observation_encode(obs)')
    s=replace(s,'        data["render_inputs"]=render_inputs(data)\n        # Backwards compatible:',
                '        if transport is not None:\n            data["observation_transport"]=transport\n            if transport["source"]=="retained_checkpoint":data["observation_status"]=ostatus="partial"\n        data["render_inputs"]=render_inputs(data)\n        # Backwards compatible:')
    f=old.read(ROOT+"fixed_report.py").decode()
    f=replace(f,'"0.4.45","0.4.46")','"0.4.45","0.4.46","0.4.47")')
    f=replace(f,'"observation_invalid_receipt","bridge_failed","session_missing","invalid_phase","response_limit","bridge_unavailable"',
                '"observation_invalid_receipt","bridge_failed","session_missing","invalid_phase","response_limit","observation_collect_failed","bridge_probe_failed","observer_profile_check_failed","observation_module_unavailable","observation_journal_failed","bridge_unavailable"')
    f=replace(f,'("render_inputs","native_render_evidence","native_evidence_status")','("render_inputs","native_render_evidence","native_evidence_status","observation_transport")')
    f=replace(f,'    if "render_inputs" in data:require(data["render_inputs"]==render_inputs(data))',
                '    if "observation_transport" in data:\n        from observation_transport import canonical\n        t=canonical(data["observation_transport"]);require(data["observation"] is not None)\n        if t["source"]=="retained_checkpoint":require(data["observation_status"]=="partial")\n    if "render_inputs" in data:require(data["render_inputs"]==render_inputs(data))')
    changes={ROOT+"fixed_measurement.py":s.encode(),ROOT+"fixed_report.py":f.encode()}
    for n in ("package.json","plugin.json"):
        v=json.loads(old.read(ROOT+n));require(v["version"]=="0.4.46");v["version"]="0.4.47"
        changes[ROOT+n]=(json.dumps(v,indent=2)+"\n").encode()
    name=ROOT+"observation_transport.py";require(name not in original)
    with zipfile.ZipFile(dest,"w",zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for i in old.infolist():z.writestr(copy.copy(i),changes.get(i.filename,old.read(i)))
        i=zipfile.ZipInfo(name);i.create_system=3;i.external_attr=0o100644<<16;i.compress_type=zipfile.ZIP_DEFLATED
        z.writestr(i,(here/"observation_transport.py").read_bytes())
    with zipfile.ZipFile(dest) as z:
        require(validate(z)==original|{name})
        require({n for n in original if z.read(n)!=old.read(n)}==set(changes))
        require(all(z.getinfo(n).external_attr==old.getinfo(n).external_attr for n in original))
        for n in z.namelist():
            if n.endswith(".py"):ast.parse(z.read(n).decode("utf-8-sig"))
        z.extractall(out/"fixture")
(out/"SHA256SUMS").write_text(sha(dest.read_bytes())+"  "+dest.name+"\n")
