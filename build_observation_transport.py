"""Exact published Lab 0.4.47 -> profile revalidation candidate, control only."""
import ast,copy,json,sys,zipfile
from pathlib import Path
from build_provider_package import ROOT,validate,require,sha

def replace(s,a,b):
    require(s.count(a)==1)
    return s.replace(a,b)

base,out=map(Path,sys.argv[1:])
require(sha(base.read_bytes())=="9dd14b8cd30d273fc9842bf5c1aae57c01ba13d550e1b51a5b0c956f86914eae")
out.mkdir(parents=True,exist_ok=False)
dest=out/"DeckBild-Lab-0.4.48.zip"
here=Path(__file__).resolve().parent
codes='"observer_pin_unavailable","observer_profile_read_failed","observer_profile_record_invalid","observer_game_lookup_failed","observer_patch_check_failed"'
with zipfile.ZipFile(base) as old:
    original=validate(old)
    s=old.read(ROOT+"fixed_measurement.py").decode()
    s=replace(s,'data={"lab_version":"0.4.47"', 'data={"lab_version":"0.4.48"')
    s=replace(s,'"observer_profile_check_failed","observation_module_unavailable"', '"observer_profile_check_failed",'+codes+',"observation_module_unavailable"')
    f=old.read(ROOT+"fixed_report.py").decode()
    f=replace(f,'"0.4.46","0.4.47")','"0.4.46","0.4.47","0.4.48")')
    f=replace(f,'"observer_profile_check_failed","observation_module_unavailable"', '"observer_profile_check_failed",'+codes+',"observation_module_unavailable"')
    changes={ROOT+"fixed_measurement.py":s.encode(),ROOT+"fixed_report.py":f.encode(),
             ROOT+"observation_transport.py":(here/"observation_transport.py").read_bytes()}
    for n in ("package.json","plugin.json"):
        v=json.loads(old.read(ROOT+n));require(v["version"]=="0.4.47");v["version"]="0.4.48"
        changes[ROOT+n]=(json.dumps(v,indent=2)+"\n").encode()
    require(set(changes)<=original)
    with zipfile.ZipFile(dest,"w",zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for i in old.infolist():z.writestr(copy.copy(i),changes.get(i.filename,old.read(i)))
    with zipfile.ZipFile(dest) as z:
        require(validate(z)==original)
        require({n for n in original if z.read(n)!=old.read(n)}==set(changes))
        require(all(z.getinfo(n).external_attr==old.getinfo(n).external_attr for n in original))
        for n in z.namelist():
            if n.endswith(".py"):ast.parse(z.read(n).decode("utf-8-sig"))
        z.extractall(out/"fixture")
(out/"SHA256SUMS").write_text(sha(dest.read_bytes())+"  "+dest.name+"\n")
