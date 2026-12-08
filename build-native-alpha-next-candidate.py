"""Prepare exact public 0.4.62 next comparison review; no public native payload."""
import ast,copy,hashlib,importlib.util,json,subprocess,sys,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("builder",HERE/"build-native-alpha-lab-review.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
PREFIX=m.PREFIX
BASE_SHA="43124089db2b2e772aee40062bf8542cc10021a5a4c8f1d03f12766c8db1043b"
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
        fixed=once(read("fixed_measurement.py").decode(),'data={"lab_version":"0.4.62"','data={"lab_version":"0.4.63"')
        report=read("fixed_report.py").decode()
        report=once(report,'"0.4.54","0.4.55","0.4.56","0.4.57","0.4.58","0.4.59","0.4.60","0.4.61","0.4.62")','"0.4.54","0.4.55","0.4.56","0.4.57","0.4.58","0.4.59","0.4.60","0.4.61","0.4.62","0.4.63")')
        report=once(report,'"0.4.55","0.4.56","0.4.57","0.4.58","0.4.59","0.4.60","0.4.61","0.4.62")','"0.4.55","0.4.56","0.4.57","0.4.58","0.4.59","0.4.60","0.4.61","0.4.62","0.4.63")')
        main=once(read("main.py").decode(),"from native_alpha_private_probe import ProfilePrivateNativeAlphaProbe","from native_alpha_private_probe import NextPrivateNativeAlphaProbe")
        main=once(main,"self.alpha_probe=ProfilePrivateNativeAlphaProbe(","self.alpha_probe=NextPrivateNativeAlphaProbe(")
        changes={PREFIX+"main.py":main.encode(),PREFIX+"dist/index.js":ui.encode(),PREFIX+"fixed_measurement.py":fixed.encode(),PREFIX+"fixed_report.py":report.encode(),
                 **{PREFIX+n:(HERE/n).read_bytes() for n in ("native_alpha_probe.py","native_alpha_probe_child.py","native_alpha_private_probe.py")}}
        for n in ("plugin.json","package.json"):
            d=json.loads(read(n));assert d["version"]=="0.4.62";d["version"]="0.4.63"
            changes[PREFIX+n]=(json.dumps(d,indent=2)+"\n").encode()
        add={PREFIX+n:(HERE/n).read_bytes() for n in ("native_alpha_next_review.py","native_alpha_next_fetch.py","native_alpha_next_receipt.py")}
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
            assert not any(n.endswith(("hardware-review.zip","fused-overlay.zip","fused-dxgi.dll","specialization-overlay.zip","specialized-dxgi.dll","stage-timing-overlay.zip","timing-dxgi.dll","timing-alpha-native-owner.exe","pack-stem-overlay.zip","pack-stem-dxgi.dll","residual-tile-overlay.zip","tiled-dxgi.dll","specialized-profile-overlay.zip")) for n in z.namelist())
            z.extractall(out.parent/"fixture")
        print("NATIVE_NEXT_CANDIDATE",json.dumps({"version":"0.4.63","changed":sorted(changes),"added":sorted(add),"native_payload_public":False,"runtime_approved":False}))
if __name__=="__main__":build(*map(Path,sys.argv[1:]))
