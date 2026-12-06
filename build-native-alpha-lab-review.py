"""Add an isolated native alpha probe to the exact qualified LAB package.
Review only. Preserve every existing unrelated file and the published version.
"""
import ast,copy,hashlib,json,stat,sys,zipfile
from pathlib import Path,PurePosixPath
from native_alpha_probe_package import ARCHIVE_SHA,ARCHIVE_SIZE
HERE=Path(__file__).resolve().parent
PREFIX="DeckBild Lab/"
def check(ok,why):
    if not ok:raise ValueError(why)
def once(s,a,b):
    check(s.count(a)==1,"anchor mismatch: "+a[:100])
    return s.replace(a,b)
def between(s,start,end):
    a=s.index(start);b=s.index(end,a+len(start));return s[a:b]
def patch_main(s,source):
    s=once(s,"from hardware_benchmark import HardwareBenchmark,FSRBenchmark","from hardware_benchmark import HardwareBenchmark,FSRBenchmark\nfrom native_alpha_probe import NativeAlphaProbe\nfrom native_alpha_outbox import NativeAlphaOutbox")
    a="        self.fixed=FixedMeasurement("
    s=once(s,a,between(source,"        self.alpha_outbox=NativeAlphaOutbox(","        self.fixed=FixedMeasurement(")+a)
    a="            if not self.sync.config():return"
    s=once(s,a,between(source,"            # Native probe local recovery","            if not self.sync.config():return")+a)
    a="                # Preserve earlier pending synthetic reports."
    s=once(s,a,between(source,"                # New probe uses the same private repository guard","                # Preserve earlier pending synthetic reports.")+a)
    a="            if enabled and getattr(self,'fixed',None) and self.fixed.busy:return await self.status()"
    s=once(s,a,a+"\n            if enabled and getattr(self,'alpha_probe',None) and self.alpha_probe.status()['state']=='running':return await self.status()")
    methods=between(source,"    async def start_native_alpha_probe(","    async def start_realism_benchmark(")
    s=once(s,"    async def start_realism_benchmark(self,confirmed:bool):",methods+"    async def start_realism_benchmark(self,confirmed:bool):")
    a="            if getattr(self,'fixed',None) and self.fixed.busy:return 'measurement_running'"
    check(s.count(a)==2,"benchmark guards")
    s=s.replace(a,a+"\n            if getattr(self,'alpha_probe',None) and self.alpha_probe.status()['state']=='running':return 'already_running'")
    s=once(s,"    async def _unload(self):\n","    async def _unload(self):\n        if hasattr(self,'alpha_probe'):await self.stop_native_alpha_probe()\n")
    return s
def patch_fixed(s):
    a='if any(b.status()["state"]=="running" for b in (self.plugin.realism_benchmark,self.plugin.fsr_benchmark)):'
    return once(s,a,'if any(b is not None and b.status()["state"]=="running" for b in (self.plugin.realism_benchmark,self.plugin.fsr_benchmark,getattr(self.plugin,"alpha_probe",None))):')
def patch_ui(s):
    a="function Content() {"
    rpc='const startNativeAlphaProbe=callable("start_native_alpha_probe");\nconst stopNativeAlphaProbe=callable("stop_native_alpha_probe");\nconst nativeAlphaProbeStatus=callable("native_alpha_probe_status");\n'
    s=once(s,a,rpc+(HERE/"native-alpha-probe-ui.js").read_text()+"\n"+a)
    # Independent child component, its own state and polling. No replacement
    # of the fixed-measurement component or its launch/cleanup behavior.
    a='SP_JSX.jsxs(DFL.PanelSection,{title:"Verbindung",children:['
    s=once(s,a,'SP_JSX.jsx(NativeAlphaProbePanel,{fixedActive:!!f?.active||!!f?.cleanup_pending,mainBusy:busy}),\n      '+a)
    return s
def entries(z):
    seen={};total=0
    for i in z.infolist():
        p=PurePosixPath(i.filename)
        check(p.parts and p.parts[0]=="DeckBild Lab" and not p.is_absolute() and ".." not in p.parts and "\\" not in i.filename and not stat.S_ISLNK(i.external_attr>>16) and i.filename not in seen,"unsafe package")
        total+=i.file_size
        check(total<=768*1024**2 and len(seen)<20000,"package bounds")
        seen[i.filename]=i
    return seen
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def build(base,hardware,out):
    check(hardware.stat().st_size==ARCHIVE_SIZE and digest(hardware)==ARCHIVE_SHA,"hardware archive")
    with zipfile.ZipFile(base) as old:
        original=entries(old)
        def read(n):return old.read(PREFIX+n)
        check(json.loads(read("plugin.json"))["version"]=="0.4.56","published LAB version")
        changes={PREFIX+"main.py":patch_main(read("main.py").decode(),(HERE/"main.py").read_text()).encode(),
                 PREFIX+"fixed_measurement.py":patch_fixed(read("fixed_measurement.py").decode()).encode(),
                 PREFIX+"dist/index.js":patch_ui(read("dist/index.js").decode()).encode()}
        add={PREFIX+n:(HERE/n).read_bytes() for n in ("native_alpha_probe.py","native_alpha_probe_child.py","native_alpha_probe_package.py","native_alpha_outbox.py","native_alpha_probe_diagnostic.py")}
        add[PREFIX+"native-alpha-probe/hardware-review.zip"]=hardware.read_bytes()
        check(set(changes)<=set(original) and not set(add)&set(original),"unexpected paths")
        out.parent.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED,compresslevel=5) as z:
            for n,i in original.items():
                z.writestr(copy.copy(i),changes.get(n,old.read(i)))
            for n,data in add.items():
                i=zipfile.ZipInfo(n,(2024,1,1,0,0,0));i.compress_type=zipfile.ZIP_DEFLATED;i.external_attr=0o100644<<16
                z.writestr(i,data)
        with zipfile.ZipFile(out) as z:
            check(set(entries(z))==set(original)|set(add),"package paths")
            check({n for n in original if z.read(n)!=old.read(n)}==set(changes),"unexpected modifications")
            check(all(z.getinfo(n).external_attr==i.external_attr for n,i in original.items()),"permissions")
            for n in z.namelist():
                if n.endswith(".py"):ast.parse(z.read(n).decode("utf-8-sig"))
            check(z.testzip() is None,"CRC")
            z.extractall(out.parent/"fixture")
        print("LAB_NATIVE_ALPHA_REVIEW_PACKAGE",json.dumps({"changed":sorted(changes),"added":sorted(add),"published":False,"runtime_approved":False}))
if __name__=="__main__":
    build(*map(Path,sys.argv[1:]))
