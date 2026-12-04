"""Build an isolated provider test update from exact published Lab 0.4.39.
No live game hook, no rendering profile changes. Preserve existing ZIP entries.
"""
import argparse,ast,copy,hashlib,json,stat,zipfile
from pathlib import Path,PurePosixPath
ROOT="DeckBild Lab/"
BASE_SHA="626ea05dbc7fbb36fefcff11bbeb7e637edd1488160d5ec875aa5aed917e3c80"
PYTHON=("fsr_benchmark_child.py","fsr_report.py","hardware_benchmark.py")
MODULES=("namespace_trial_receipt.py","fixed_namespace_trial.py","private_proton_fixture.py","private_namespace_support.py","provider_trial_receipt.py","provider_trial_worker.py","provider_trial_runner.py","game_provider_trial.py","fixed_provider_trial.py","qualify_ffx_forwarder.py","forwarder_abi.py","native_dispatch_receipt.py","native_abi.py")
PAYLOAD=("provider-fixture.exe","BufferStatistics.hlsl","NativeSessionForwarder.dll","manifest.json")
CANDIDATE="a6eb5cc58703830ad7b14f687545084a098fd1d0412503cce09e531ef9255cf1"
def sha(data):return hashlib.sha256(data).hexdigest()
def require(value):
    if not value:raise ValueError("package invariant")
def validate(z):
    seen=set();total=0
    for i in z.infolist():
        p=PurePosixPath(i.filename)
        require(p.parts and p.parts[0]=="DeckBild Lab" and not p.is_absolute() and ".." not in p.parts and "\\" not in i.filename and not stat.S_ISLNK(i.external_attr>>16) and i.filename not in seen)
        seen.add(i.filename);total+=i.file_size
        require(total<=256*1024**2 and len(seen)<=20000)
    require(z.testzip() is None)
    return seen
def build(base,source,payload,out):
    require(sha(base.read_bytes())==BASE_SHA)
    out.mkdir(parents=True,exist_ok=False)
    dest=out/"DeckBild-Lab-0.4.46.zip"
    with zipfile.ZipFile(base) as old:
        original=validate(old)
        changes={ROOT+n:(source/n).read_bytes() for n in PYTHON}
        for name in ("fixed_measurement.py","fixed_report.py"):
            raw=old.read(ROOT+name);require(raw.count(b'"0.4.39"')==1)
            if name=="fixed_report.py":raw=raw.replace(b'"0.4.39"',b'"0.4.39","0.4.40","0.4.41","0.4.42","0.4.43","0.4.44","0.4.45","0.4.46"')
            else:raw=raw.replace(b'"0.4.39"',b'"0.4.46"')
            changes[ROOT+name]=raw
        report=changes[ROOT+"fixed_report.py"]
        before=b'"incomplete_timing","bridge_unavailable"'
        require(report.count(before)==1)
        changes[ROOT+"fixed_report.py"]=report.replace(before,b'"incomplete_timing","provider_trial_incomplete","namespace_trial_incomplete","observation_invalid_receipt","bridge_failed","session_missing","invalid_phase","response_limit","bridge_unavailable"')
        controller=changes[ROOT+"fixed_measurement.py"]
        # FSR compatibility/timing and the independent provider receipt have
        # different scopes. Neither a blocked nor a failed optional trial
        # changes the regular FSR result. The receipt and visible reason remain.
        before=b'        self.benchmark=kind(root,self.user,None)'
        require(controller.count(before)==1)
        controller=controller.replace(before,b'        self.benchmark=kind(root,self.user,None)\n        if name=="fsr":\n            profile=((self.report or {}).get("stages",{}).get("environment",{}).get("data") or {}).get("requested_profile",{})\n            self.benchmark.managed_profile=profile.get("scale") in ("fsr3","fsr4") and profile.get("fg")=="off"')
        before=b'    if code=="bridge_unavailable":return code'
        require(controller.count(before)==1)
        controller=controller.replace(before,b'    if code in ("bridge_unavailable","observation_invalid_receipt","bridge_failed","session_missing","invalid_phase","response_limit"):return code')
        before=b'self.benchmark.progress if self.benchmark else ""'
        require(controller.count(before)==1)
        controller=controller.replace(before,b'self.benchmark.progress if self.benchmark else self.provider_status_text()')
        before=b'    async def release(self):'
        require(controller.count(before)==1)
        controller=controller.replace(before,b'    def provider_status_text(self):\n        from provider_trial_receipt import status_text\n        row=(self.report or {}).get("stages",{}).get("fsr",{})\n        from namespace_trial_receipt import status_text as namespace_text\n        data=row.get("data") or {}\n        return " ".join(x for x in (status_text(data.get("provider_trial")),namespace_text(data.get("namespace_trial"))) if x)\n    async def release(self):')
        before=b'        self.slot("gameplay","passed" if ok else "partial" if obs or retained else "failed",reason,data)'
        require(controller.count(before)==1)
        controller=controller.replace(before,b'        if self.stop_requested and self.elapsed==0 and not retained:\n            self.slot("gameplay","cancelled","cancelled",data)\n        else:\n    '+before)
        changes[ROOT+"fixed_measurement.py"]=controller
        for name in ("package.json","plugin.json"):
            d=json.loads(old.read(ROOT+name));require(d["version"]=="0.4.39");d["version"]="0.4.46"
            changes[ROOT+name]=(json.dumps(d,indent=2)+"\n").encode()
        require(set(changes)<=original)
        new={}
        for name in MODULES:
            n=ROOT+name;raw=(source/name).read_bytes()
            if n in original:require(old.read(n)==raw)
            else:new[n]=raw
        manifest=json.loads((payload/"manifest.json").read_bytes())
        require(set(manifest)==set(PAYLOAD)-{"manifest.json"} and manifest["NativeSessionForwarder.dll"]==CANDIDATE)
        for name in PAYLOAD:
            p=payload/name;require(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=32*1024**2)
            raw=p.read_bytes()
            if name!="manifest.json":require(sha(raw)==manifest[name])
            new[ROOT+"fsr-benchmark/provider-qualification/"+name]=raw
        require(not set(new)&original)
        with zipfile.ZipFile(dest,"w",zipfile.ZIP_DEFLATED,compresslevel=5) as z:
            for i in old.infolist():z.writestr(copy.copy(i),changes.get(i.filename,old.read(i)))
            for n,v in new.items():
                info=zipfile.ZipInfo(n);info.create_system=3;info.external_attr=0o100644<<16;info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,v)
        with zipfile.ZipFile(dest) as z:
            require(validate(z)==original|set(new))
            require(all(z.getinfo(n).external_attr==old.getinfo(n).external_attr for n in original))
            require({n for n in original if z.read(n)!=old.read(n)}=={n for n,v in changes.items() if old.read(n)!=v})
            for n in original|set(new):
                if n.endswith(".py"):ast.parse(z.read(n).decode("utf-8-sig"))
            require(all("native-render-probe" not in n for n in original))
            z.extractall(out/"fixture")
    (out/"SHA256SUMS").write_text(sha(dest.read_bytes())+"  "+dest.name+"\n")
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for arg in ("base","source","payload","out"):p.add_argument(arg,type=Path)
    a=p.parse_args();build(a.base,a.source,a.payload,a.out)
