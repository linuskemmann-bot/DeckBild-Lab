"""Conservative, read-only Steam installation discovery for Witcher 3.
No launch-option parsing, game writes, executable loading or network access.
"""
from pathlib import Path
import re, stat, json, hashlib

APP_ID=292030
MAX_VDF=2*1024*1024

def _read(path):
    try:
        if not stat.S_ISREG(path.stat().st_mode): return ''
        with path.open('rb') as f: data=f.read(MAX_VDF+1)
        return data.decode('utf-8-sig') if len(data)<=MAX_VDF else ''
    except (OSError,UnicodeError): return ''

def _value(data,key):
    matches=re.findall(r'(?im)^\s*"'+re.escape(key)+r'"\s+"([^"\r\n]+)"\s*$',data)
    return matches[0] if len(matches)==1 else None

def _libraries(home):
    roots=[home/'.local/share/Steam',home/'.steam/steam',home/'.steam/root']
    seen=set()
    for root in roots:
        data=_read(root/'steamapps/libraryfolders.vdf')
        paths=[root]
        paths.extend(Path(p.replace('\\\\','\\')) for p in re.findall(r'(?im)^\s*"path"\s+"([^"\r\n]+)"\s*$',data)[:32] if p.startswith('/'))
        for p in paths:
            try: p=p.resolve()
            except (OSError,RuntimeError): continue
            if p not in seen:
                seen.add(p)
                yield p/'steamapps'

def managed_addon(folder):
    # Read only; the installer rechecks the digest before removal.
    try:
        receipt=folder/'.deckbild-lab-addon.json';binary=folder/'DeckBildLabMetadata.addon64'
        if receipt.is_symlink() or binary.is_symlink() or not receipt.is_file() or receipt.stat().st_size>4096:return False
        r=json.loads(receipt.read_text())
        if not isinstance(r,dict) or r.get('schema')!=1 or r.get('name')!=binary.name:return False
        sidecar=folder/'DeckBildLabMetadata.bridge'
        if 'bridge_sha256' in r and (sidecar.exists() or sidecar.is_symlink()):
            if sidecar.is_symlink() or not sidecar.is_file() or sidecar.stat().st_size>4096:return False
            with sidecar.open('rb') as f: data=f.read(4097)
            if len(data)>4096 or hashlib.sha256(data).hexdigest()!=r['bridge_sha256']:return False
        if not binary.exists():return True
        if not binary.is_file() or binary.stat().st_size>16*1024*1024:return False
        with binary.open('rb') as f: data=f.read(16*1024*1024+1)
        return len(data)<=16*1024*1024 and hashlib.sha256(data).hexdigest()==r.get('sha256')
    except (OSError,ValueError,TypeError):return False

def inspect_witcher(home, include_paths=False):
    result={'app_id':APP_ID,'state':'not_found','targets':[]}
    if not home or not Path(home).is_absolute():
        result['state']='home_unavailable';return result
    found=[]
    for apps in _libraries(Path(home)):
        manifest=_read(apps/'appmanifest_292030.acf')
        if _value(manifest,'appid')!=str(APP_ID):continue
        name=_value(manifest,'installdir')
        if not name or name in ('.','..') or '/' in name or '\\' in name:continue
        try:
            common=(apps/'common').resolve()
            install=(common/name).resolve()
            if install.parent!=common:continue
        except (OSError,RuntimeError):continue
        if install.is_dir() and install not in found:found.append(install)
    if len(found)>1:
        result['state']='ambiguous';return result
    if not found:return result
    result['state']='found'
    for mode,subdir in [('DX12','x64_dx12'),('DX11','x64')]:
        folder=found[0]/'bin'/subdir
        if not (folder/'witcher3.exe').is_file():continue
        try:
            if folder.resolve()!=folder or (folder/'witcher3.exe').is_symlink():continue
        except (OSError,RuntimeError):continue
        proxies=[n for n in ('dxgi.dll','d3d11.dll','d3d12.dll','dinput8.dll','version.dll','winmm.dll') if (folder/n).exists() or (folder/n).is_symlink()]
        ini=(folder/'ReShade.ini').is_file()
        addon=(folder/'DeckBildLabMetadata.addon64').is_file()
        # A proxy can be another mod. An INI alone is not proof of ReShade loading.
        state='reshade_candidate' if ini and proxies else 'proxy_present' if proxies else 'reshade_config_only' if ini else 'no_reshade_evidence'
        target={'mode':mode,'state':state,'proxies':proxies,'addon_present':addon,'addon_managed':managed_addon(folder)}
        sidecar=folder/'DeckBildLabMetadata.bridge'
        target['bridge_configured']=False
        if addon and target['addon_managed'] and sidecar.is_file() and not sidecar.is_symlink():
            try:
                r=json.loads(_read(folder/'.deckbild-lab-addon.json'))
                target['bridge_configured']=isinstance(r,dict) and 'bridge_sha256' in r
            except (ValueError,TypeError):pass
        if include_paths:target['folder']=str(folder)
        result['targets'].append(target)
    if not result['targets']:result['state']='exe_not_found'
    return result
