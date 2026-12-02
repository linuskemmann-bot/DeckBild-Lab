"""CI-only native Windows exercise of actual executable capture and original FSR payload."""
import argparse,hashlib,json,os,subprocess
from pathlib import Path
from fsr_preflight import DLLS
from fsr_full_test import MODES,verify_mode,data
def main():
    a=argparse.ArgumentParser()
    for n in ('probe','payload','sdk','out'):a.add_argument(n,type=Path)
    p=a.parse_args();probe=p.probe.resolve();payload=p.payload.resolve();sdk=p.sdk.resolve();out=p.out.resolve();out.mkdir()
    manifest=json.loads((payload/'manifest.json').read_text())
    for n,h in manifest['files'].items():assert hashlib.sha256((payload/n).read_bytes()).hexdigest()==h,n
    for n,h in DLLS.items():assert hashlib.sha256((sdk/n).read_bytes()).hexdigest()==h,n
    env=os.environ.copy();env.pop('DECKBILD_FSR_PHYSICAL_AMD',None)
    r=out/'hello receipt.txt';env['DECKBILD_PROBE_RECEIPT']=str(r)
    p1=subprocess.run([str(probe),'hello'],env=env,capture_output=True,timeout=30)
    assert p1.returncode==0 and b'probe_entered=1' in r.read_bytes() and b'probe_hello=1' in r.read_bytes()
    env.pop('DECKBILD_PROBE_RECEIPT')
    r=out/'child receipt.txt'
    p1=subprocess.run([str(probe),'exec',str(r),str(probe),'hello'],env=env,capture_output=True,timeout=30)
    assert p1.returncode==0 and b'probe_child_exit=0' in r.read_bytes() and b'probe_hello=1' in r.read_bytes()
    r=out/'child failure.txt'
    p1=subprocess.run([str(probe),'exec',str(r),str(probe),'invalid-mode'],env=env,capture_output=True,timeout=30)
    assert p1.returncode==25 and b'probe_child_exit=2' in r.read_bytes()
    outputs={};identity=None
    for mode in MODES:
        target=out/mode;weights=payload/'data/weights.f32' if mode!='bypass' else out/'absent-weights.f32'
        args=[str(payload/'direct-fsr.exe'),str(payload/'data/frame'),str(weights),str(target),'96','64','1','pooled','1','4','guard-compact-texture-queued',str(sdk/'amd_fidelityfx_loader_dx12.dll'),mode,'6']
        log=out/(mode+'.txt')
        r=subprocess.run([str(probe),'exec',str(log),*args],cwd=payload,env=env,capture_output=True,timeout=180)
        raw=log.read_bytes()
        if r.returncode!=0 or b'probe_child_exit=0' not in raw:
            print(raw.decode('utf-8','replace')[-4000:]);raise RuntimeError('child failure')
        id=verify_mode(mode,raw,physical=False)
        if identity is not None:assert identity==id
        identity=id
        suffix='bypass' if mode=='bypass' else 'queued-upscale'
        outputs[mode]=[data(Path(str(target)+f'-{i}-{suffix}.f32')) for i in range(6)]
    for i in range(6):
        a,b,c,d=[outputs[m][i] for m in MODES]
        assert max(abs(x-y) for x,y in zip(a,d))<=2e-5
        assert max(abs(x-y) for x,y in zip(b,c))<=2e-5
        assert any(abs(x-y)>2e-5 for x,y in zip(a,b))
    print('PASS: independent hello receipt, actual child exit including failure, 24 original FSR WARP frames and unchanged parity thresholds')
if __name__=='__main__':main()
