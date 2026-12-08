"""Patch exact public 0.4.59 LAB with optional native comparison; retain one button."""
import ast,copy,hashlib,importlib.util,json,sys,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("builder",HERE/"build-native-alpha-lab-review.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
PREFIX=m.PREFIX
BASE_SHA="aa5ced41c8e28d5ac9011c3df206ae782405d7534bb7ad08042e59055c48f3e0"
def once(s,a,b):
    if s.count(a)!=1:raise ValueError("anchor "+a[:80])
    return s.replace(a,b)
def build(base,out):
    with base.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==BASE_SHA
    with zipfile.ZipFile(base) as old:
        original=m.entries(old)
        read=lambda n:old.read(PREFIX+n)
        ui=read("dist/index.js").decode()
        i=ui.index("function NativeAlphaProbePanel(");j=ui.index("\nfunction Content() {",i)
        ui=ui[:i]+(HERE/"native-alpha-probe-ui.js").read_text().rstrip()+ui[j:]
        fixed=once(read("fixed_measurement.py").decode(),'data={"lab_version":"0.4.59"','data={"lab_version":"0.4.60"')
        report=once(read("fixed_report.py").decode(),'"0.4.54","0.4.55","0.4.56","0.4.57","0.4.58","0.4.59")','"0.4.54","0.4.55","0.4.56","0.4.57","0.4.58","0.4.59","0.4.60")')
        report=once(report,'"0.4.55","0.4.56","0.4.57","0.4.58","0.4.59")','"0.4.55","0.4.56","0.4.57","0.4.58","0.4.59","0.4.60")')
        main=once(read("main.py").decode(),"from native_alpha_private_probe import PrivateNativeAlphaProbe","from native_alpha_private_probe import ComparisonPrivateNativeAlphaProbe")
        main=once(main,"self.alpha_probe=PrivateNativeAlphaProbe(","self.alpha_probe=ComparisonPrivateNativeAlphaProbe(")
        changes={PREFIX+"main.py":main.encode(),PREFIX+"dist/index.js":ui.encode(),PREFIX+"fixed_measurement.py":fixed.encode(),PREFIX+"fixed_report.py":report.encode(),
                 **{PREFIX+n:(HERE/n).read_bytes() for n in ("native_alpha_probe.py","native_alpha_private_probe.py","native_alpha_probe_child.py")}}
        for n in ("plugin.json","package.json"):
            d=json.loads(read(n));assert d["version"]=="0.4.59";d["version"]="0.4.60"
            changes[PREFIX+n]=(json.dumps(d,indent=2)+"\n").encode()
        add={PREFIX+n:(HERE/n).read_bytes() for n in ("native_alpha_comparison.py","native_alpha_overlay_fetch.py")}
        assert set(changes)<=set(original) and not set(add)&set(original)
        out.parent.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED,compresslevel=5) as z:
            for n,i in original.items():z.writestr(copy.copy(i),changes.get(n,old.read(i)))
            for n,data in add.items():
                i=zipfile.ZipInfo(n,(2024,1,1,0,0,0));i.compress_type=zipfile.ZIP_DEFLATED;i.external_attr=0o100644<<16
                z.writestr(i,data)
        with zipfile.ZipFile(out) as z:
            assert set(m.entries(z))==set(original)|set(add)
            assert {n for n in original if z.read(n)!=old.read(n)}==set(changes)
            assert all(z.getinfo(n).external_attr==i.external_attr for n,i in original.items())
            assert z.testzip() is None
            for n in z.namelist():
                if n.endswith(".py"):ast.parse(z.read(n).decode("utf-8-sig"))
            assert not any(n.endswith(("hardware-review.zip","fused-overlay.zip","fused-dxgi.dll")) for n in z.namelist())
            z.extractall(out.parent/"fixture")
        print("NATIVE_COMPARISON_CANDIDATE",json.dumps({"version":"0.4.60","changed":sorted(changes),"added":sorted(add),"native_payload_public":False,"runtime_approved":False}))
if __name__=="__main__":build(*map(Path,sys.argv[1:]))
