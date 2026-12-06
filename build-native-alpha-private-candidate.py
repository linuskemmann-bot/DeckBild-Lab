"""Strip native model binary from reviewed LAB; public code only, private asset on demand."""
import ast,copy,hashlib,importlib.util,json,sys,zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("builder",HERE/"build-native-alpha-lab-review.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
PREFIX=m.PREFIX
BASE_SHA="50ad268aad7ffd404f0a2cd97583d0981d2005503a91126f6718c250f1cdceba"
def once(s,a,b):
    if s.count(a)!=1:raise ValueError("anchor mismatch "+a[:80])
    return s.replace(a,b)
def build(base,out):
    with base.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==BASE_SHA
    with zipfile.ZipFile(base) as old:
        original=m.entries(old)
        read=lambda n:old.read(PREFIX+n)
        removed=PREFIX+"native-alpha-probe/hardware-review.zip"
        assert removed in original
        main=once(read("main.py").decode(),"from native_alpha_probe import NativeAlphaProbe","from native_alpha_private_probe import PrivateNativeAlphaProbe")
        main=once(main,"self.alpha_probe=NativeAlphaProbe(","self.alpha_probe=PrivateNativeAlphaProbe(")
        ui=read("dist/index.js").decode()
        i=ui.index("function NativeAlphaProbePanel(")
        j=ui.index("\nfunction Content() {",i)
        ui=ui[:i]+(HERE/"native-alpha-probe-ui.js").read_text().rstrip()+ui[j:]
        fixed=once(read("fixed_measurement.py").decode(),'data={"lab_version":"0.4.57"','data={"lab_version":"0.4.58"')
        report=once(read("fixed_report.py").decode(),'"0.4.54","0.4.55","0.4.56","0.4.57")','"0.4.54","0.4.55","0.4.56","0.4.57","0.4.58")')
        report=once(report,'"0.4.55","0.4.56","0.4.57")','"0.4.55","0.4.56","0.4.57","0.4.58")')
        changes={PREFIX+"main.py":main.encode(),PREFIX+"dist/index.js":ui.encode(),
                 PREFIX+"fixed_measurement.py":fixed.encode(),PREFIX+"fixed_report.py":report.encode(),
                 PREFIX+"native_alpha_probe.py":(HERE/"native_alpha_probe.py").read_bytes()}
        for n in ("plugin.json","package.json"):
            d=json.loads(read(n));assert d["version"]=="0.4.57";d["version"]="0.4.58"
            changes[PREFIX+n]=(json.dumps(d,indent=2)+"\n").encode()
        add={PREFIX+n:(HERE/n).read_bytes() for n in ("native_alpha_private_fetch.py","native_alpha_private_probe.py")}
        assert set(changes)<=set(original) and not set(add)&set(original)
        out.parent.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED,compresslevel=5) as z:
            for n,i in original.items():
                if n!=removed:z.writestr(copy.copy(i),changes.get(n,old.read(i)))
            for n,data in add.items():
                i=zipfile.ZipInfo(n,(2024,1,1,0,0,0));i.compress_type=zipfile.ZIP_DEFLATED;i.external_attr=0o100644<<16
                z.writestr(i,data)
        with zipfile.ZipFile(out) as z:
            assert set(m.entries(z))==(set(original)-{removed})|set(add)
            assert {n for n in original if n!=removed and z.read(n)!=old.read(n)}==set(changes)
            assert all(z.getinfo(n).external_attr==i.external_attr for n,i in original.items() if n!=removed)
            assert z.testzip() is None
            for n in z.namelist():
                if n.endswith(".py"):ast.parse(z.read(n).decode("utf-8-sig"))
            assert not any(n.endswith("hardware-review.zip") for n in z.namelist())
            z.extractall(out.parent/"fixture")
        print("PRIVATE_PAYLOAD_LAB_CANDIDATE",json.dumps({"version":"0.4.58","removed":[removed],"changed":sorted(changes),"added":sorted(add),"native_payload_public":False,"runtime_approved":False}))
if __name__=="__main__":build(*map(Path,sys.argv[1:]))
