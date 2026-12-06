"""Version the exact qualified LAB hardware review package as a candidate.
Never publish or install. Only four version/compatibility files may change.
"""
import ast,copy,hashlib,json,sys,zipfile
from pathlib import Path
import importlib.util
spec=importlib.util.spec_from_file_location("review_builder",Path(__file__).with_name("build-native-alpha-lab-review.py"))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
PREFIX=m.PREFIX
OLD,NEW="0.4.56","0.4.57"
def once(s,a,b):
    if s.count(a)!=1:raise ValueError("version anchor mismatch: "+a)
    return s.replace(a,b)
def manifest(raw):
    obj=json.loads(raw)
    if obj.get("version")!=OLD:raise ValueError("wrong base version")
    obj["version"]=NEW
    return (json.dumps(obj,indent=2)+"\n").encode()
def build(base,out):
    with zipfile.ZipFile(base) as old:
        original=m.entries(old)
        read=lambda n:old.read(PREFIX+n)
        fixed=once(read("fixed_measurement.py").decode(),'data={"lab_version":"0.4.56"','data={"lab_version":"0.4.57"')
        report=once(read("fixed_report.py").decode(),'"0.4.54","0.4.55","0.4.56")','"0.4.54","0.4.55","0.4.56","0.4.57")')
        report=once(report,'.get("lab_version") in ("0.4.55","0.4.56")','.get("lab_version") in ("0.4.55","0.4.56","0.4.57")')
        changes={PREFIX+"fixed_measurement.py":fixed.encode(),PREFIX+"fixed_report.py":report.encode(),
                 **{PREFIX+n:manifest(read(n)) for n in ("plugin.json","package.json")}}
        if not set(changes)<=set(original):raise ValueError("missing version files")
        out.parent.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED,compresslevel=5) as z:
            for n,i in original.items():z.writestr(copy.copy(i),changes.get(n,old.read(i)))
        with zipfile.ZipFile(out) as z:
            if set(m.entries(z))!=set(original) or z.testzip() is not None:raise ValueError("archive")
            if {n for n in original if z.read(n)!=old.read(n)}!=set(changes):raise ValueError("unexpected changes")
            if any(z.getinfo(n).external_attr!=i.external_attr for n,i in original.items()):raise ValueError("permissions")
            for n in z.namelist():
                if n.endswith(".py"):ast.parse(z.read(n).decode("utf-8-sig"))
            z.extractall(out.parent/"fixture")
        print("VERSIONED_LAB_CANDIDATE",json.dumps(dict(version=NEW,changed=sorted(changes),published=False,runtime_approved=False)))
if __name__=="__main__":build(*map(Path,sys.argv[1:]))
