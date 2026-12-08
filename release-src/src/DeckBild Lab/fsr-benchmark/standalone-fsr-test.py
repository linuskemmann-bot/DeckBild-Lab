#!/usr/bin/env python3
"""Standalone AMD compatibility probe, no game/DeckBild install. Python stdlib only."""
import argparse,array,hashlib,json,math,os,re,subprocess,sys,urllib.request
from pathlib import Path
SDK_PIN="7539ae8b6568ad29ed78a753404351daf3b5cca7"
MODEL="02037681689532012d4ccd9a0f5d1679b1bf4630834335c6243a236cffdc289e"
DLLS={"amd_fidelityfx_loader_dx12.dll":"e2191d3c0828be45eb8affd4e3ec0378f2293adc345b772a7170edcf3b021ecb",
      "amd_fidelityfx_upscaler_dx12.dll":"aad4fccccb29084a655f9a4f9f613bd22c8c03fb4a0f8840148cc6543b4ccace"}
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def data(p):
    x=array.array('f')
    if x.itemsize!=4 or p.stat().st_size!=192*128*4*4:raise ValueError('bad output size')
    with p.open('rb') as f:x.fromfile(f,192*128*4)
    if sys.byteorder!='little':x.byteswap()
    if not all(map(math.isfinite,x)) or not any(v>0 for i,v in enumerate(x) if i%4!=3):raise ValueError('bad output')
    return x
def main():
    a=argparse.ArgumentParser()
    a.add_argument('--out',type=Path,required=True,help='New report directory, never overwritten')
    sdk=a.add_mutually_exclusive_group(required=True)
    sdk.add_argument('--sdk-dir',type=Path,help='Directory containing the two exact official AMD DLLs')
    sdk.add_argument('--fetch-sdk',action='store_true',help='Download only pinned official AMD DLLs and verify hashes')
    a.add_argument('--proton',type=Path,help='Explicit installed Proton executable on Linux')
    a.add_argument('--steam-root',type=Path,default=Path.home()/'.local/share/Steam')
    a.add_argument('--software-check',action='store_true',help='Windows CI only; never qualifies physical hardware')
    p=a.parse_args();root=Path(__file__).resolve().parent
    manifest=json.loads((root/'manifest.json').read_text())
    if manifest['model_sha256']!=MODEL:raise ValueError('wrong model')
    for n,h in manifest['files'].items():
        f=(root/n).resolve()
        if not f.is_relative_to(root) or sha(f)!=h:raise ValueError('hash mismatch: '+n)
    p.out=p.out.resolve();p.out.mkdir(parents=True,exist_ok=False)
    report={'runtime_approved':False,'actual_game_route':False,'physical_amd_requested':not p.software_check,
            'physical_device_reported':False,'steam_deck_identity_unverified':True,'resolution':[192,128],
            'source_commit':manifest['source_commit'],'model_sha256':MODEL,'status':'pending','modes':{}}
    def save():(p.out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    save()
    try:
        sdkdir=p.sdk_dir.resolve() if p.sdk_dir else p.out/'sdk'
        if p.fetch_sdk:
            sdkdir.mkdir()
            for n,h in DLLS.items():
                url=f'https://raw.githubusercontent.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/{SDK_PIN}/Kits/FidelityFX/signedbin/{n}'
                with urllib.request.urlopen(url,timeout=60) as r,(sdkdir/n).open('xb') as f:
                    size=0
                    while True:
                        b=r.read(1024*1024)
                        if not b:break
                        size+=len(b)
                        if size>256*1024*1024:raise ValueError('SDK size limit')
                        f.write(b)
        for n,h in DLLS.items():
            if sha(sdkdir/n)!=h:raise ValueError('SDK hash mismatch: '+n)
        env=os.environ.copy()
        env.pop('DECKBILD_FSR_PHYSICAL_AMD',None)
        if not p.software_check:env['DECKBILD_FSR_PHYSICAL_AMD']='1'
        def win(v):
            path=str(Path(v).resolve())
            return path if os.name=='nt' else 'Z:'+path.replace('/','\\')
        exe=root/'direct-fsr.exe'
        if os.name=='nt':
            if p.proton:raise ValueError('Proton is for Linux')
            prefix=[str(exe)]
        else:
            if not p.proton or p.software_check:raise ValueError('Linux requires explicit Proton and physical mode')
            proton=p.proton.resolve()
            if not proton.is_file():raise ValueError('Proton executable missing')
            steam=p.steam_root.resolve()
            if not steam.is_dir():raise ValueError('Steam root missing')
            compat=p.out/'compatdata';compat.mkdir()
            env['STEAM_COMPAT_DATA_PATH']=str(compat)
            env['STEAM_COMPAT_CLIENT_INSTALL_PATH']=str(steam)
            prefix=[str(proton),'run',str(exe)]
        identity=None;outputs={}
        for mode in ('same-off','same-on','on','bypass'):
            target=p.out/mode
            weights=root/'data/weights.f32' if mode!='bypass' else p.out/'absent-weights.f32'
            if mode=='bypass' and weights.exists():raise ValueError('unexpected weights')
            cmd=prefix+[win(root/'data/frame'),win(weights),win(target),'96','64','1','pooled','1','4','guard-compact-texture-queued',win(sdkdir/'amd_fidelityfx_loader_dx12.dll'),mode,'6']
            r=subprocess.run(cmd,cwd=root,env=env,capture_output=True,text=True,errors='replace',timeout=300)
            (p.out/(mode+'.log')).write_text(r.stdout+'\n'+r.stderr)
            if r.returncode or 'sequence_contexts=1 completed_frames=6' not in r.stdout:raise RuntimeError('failed mode '+mode)
            ids=re.findall(r'adapter_vendor=(\d+) adapter_device=(\d+) physical_amd_requested=(\d+)',r.stdout)
            if len(ids)!=1:raise RuntimeError('adapter identity missing')
            v,dev,physical=map(int,ids[0]);current=[v,dev,physical]
            if physical!=int(not p.software_check) or (physical and v!=0x1002):raise RuntimeError('hardware gate failed')
            if identity is not None and current!=identity:raise RuntimeError('adapter changed')
            identity=current
            if 'available_provider=3.1.6 id=17700776140660019206' not in r.stdout:raise RuntimeError('provider mismatch')
            rows=[]
            for i in range(6):
                reset=int(i in (0,3))
                if mode.startswith('same-'):
                    marker=f'same_list_fsr=1 frame={i} reset={reset} on={int(mode=="same-on")} fence={i+1} submissions=1 intermediate_cpu_wait=0'
                    if f'host_slot_frame={i} exact_owner_receipt=1 retired=1' not in r.stdout:raise RuntimeError('missing owner receipt')
                elif mode=='bypass':marker=f'bypass_frame={i} reset={reset} fence={i+1} model_dispatches=0 model_allocations=0'
                else:marker=f'producer_fence={2*i+1} consumer_fence={2*i+2} intermediate_readbacks=0 intermediate_uploads=0 no_intermediate_cpu_wait=1'
                if marker not in r.stdout:raise RuntimeError('missing dispatch evidence')
                suffix='bypass' if mode=='bypass' else 'queued-upscale'
                rows.append(data(Path(str(target)+f'-{i}-{suffix}.f32')))
            outputs[mode]=rows;report['modes'][mode]={'frames':6,'adapter':current};save()
        parity=[];changes=[]
        for i in range(6):
            a,b,c,d=[outputs[m][i] for m in ('same-off','same-on','on','bypass')]
            off=max(abs(x-y) for x,y in zip(a,d));on=max(abs(x-y) for x,y in zip(b,c))
            if max(off,on)>2e-5:raise ValueError('on/off route mismatch')
            parity.append({'frame':i,'off_vs_bypass_max':off,'same_vs_two_list_max':on})
            n=sum(any(abs(a[j+k]-b[j+k])>2e-5 for k in range(3)) for j in range(0,len(a),4))
            if not n:raise ValueError('no model correction detected')
            changes.append(n)
        report.update(status='passed',adapter=identity,physical_device_reported=bool(identity[2]),parity=parity,changed_pixels=changes)
        save();print('Standalone test passed:',p.out/'report.json')
    except BaseException as e:
        report.update(status='failed',error=str(e));save();raise
if __name__=='__main__':main()
