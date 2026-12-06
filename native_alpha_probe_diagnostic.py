"""Fixed, non-sensitive failure signals from the controlled review process."""
import re
PROTONS={"ge_10_32","experimental","proton_10"}
STRATEGIES={"direct","runtime"}
SIGNALS={"timeout","spawn","device_lost","loader_exports","provider_identity","review_open","dispatch","route","retirement","adapter","sequence","no_marker"}
KEYS={"phase","proton","strategy","exit_code","display","wayland","provider_listed","context_created","backend_open","frames_seen","sequence_pass","adapter_kind","signal"}
def require(ok):
    if not ok:raise ValueError("invalid native probe diagnostic")
def canonical_diagnostic(d):
    require(type(d) is dict and set(d)==KEYS)
    require(d["phase"] in ("control","probe") and d["proton"] in PROTONS and d["strategy"] in STRATEGIES)
    require(type(d["exit_code"]) is int and -2147483648<=d["exit_code"]<=4294967295)
    require(type(d["frames_seen"]) is int and 0<=d["frames_seen"]<=3)
    require(d["adapter_kind"] in ("amd_candidate","software","other","unknown"))
    require(d["signal"] in SIGNALS)
    for k in ("display","wayland","provider_listed","context_created","backend_open","sequence_pass"):require(type(d[k]) is bool)
    return dict(d)
def sample(path):
    try:
        with path.open("rb") as f:
            head=f.read(65536)
            f.seek(0,2);size=f.tell()
            if size>65536:
                f.seek(max(65536,size-65536));head+=b"\n"+f.read(65536)
        return head
    except OSError:return b""
def diagnose(path,mode,kind,strategy,rc,g):
    raw=sample(path)
    lines=raw.splitlines()
    def exact(x):return x in lines
    adapter="unknown"
    a=re.findall(rb"(?m)^NATIVE_REVIEW_ADAPTER vendor=(\d{1,10}) device=(\d{1,10}) software_flag=([01])\r?$",raw)
    if len(a)==1:
        v,d,s=map(int,a[0])
        adapter="software" if s or v in (65541,5140) else "amd_candidate" if v==4098 and 0<d<=65535 else "other"
    rows=re.findall(rb"(?m)^NATIVE_ALPHA_FRAME mode="+mode.encode()+rb" frame=([012]) ",raw)
    signal="no_marker"
    if rc==-124:signal="timeout"
    elif rc==-125:signal="spawn"
    elif any(x in raw for x in (b"DXGI_ERROR_DEVICE_REMOVED",b"DXGI_ERROR_DEVICE_HUNG",b"D3D12 HRESULT 2289696773",b"D3D12 HRESULT 2289696774",b"D3D12 HRESULT 2289696775")):signal="device_lost"
    elif b"official API exports missing" in raw:signal="loader_exports"
    elif b"provider identity mismatch" in raw or b"FSR 3.1.6 not available" in raw:signal="provider_identity"
    elif b"native review session creation / actual provider version" in raw:signal="review_open"
    elif b"native DLL FFX dispatch" in raw:signal="dispatch"
    elif b"native DLL exact alpha route" in raw or b"native DLL active/bypass decision" in raw:signal="route"
    elif any(x in raw for x in (b"native retired cost receipt",b"native close",b"native submit",b"native reset",b"native retirement before reset")):signal="retirement"
    elif adapter in ("software","other"):signal="adapter"
    elif rows or b"ALPHA_SEQUENCE_PASS" in raw:signal="sequence"
    return canonical_diagnostic(dict(phase="control" if mode=="bypass" else "probe",proton=kind,strategy=strategy,exit_code=rc,
        display=g.get("display") is True,wayland=g.get("wayland") is True,
        provider_listed=any(re.fullmatch(rb"available_provider=3\.1\.6 id=\d+",l) for l in lines),
        context_created=exact(b"create_rc=0"),backend_open=exact(b"NATIVE_REVIEW_BACKEND_OPEN_PASS version=3.1.6"),
        frames_seen=len(set(rows)),sequence_pass=exact(f"ALPHA_SEQUENCE_PASS mode={mode} frames=3 fixture_only=1 runtime_approved=0".encode()),
        adapter_kind=adapter,signal=signal))
