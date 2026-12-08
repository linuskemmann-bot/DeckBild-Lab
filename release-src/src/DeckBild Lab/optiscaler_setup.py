"""Opt-in local connection setup for a separately verified OptiScaler build.

No installation or replacement of DLLs. Only our sidecar and receipt are
created, using an approved binary hash from a future verified package.
This module is experimental and not exposed to the stable UI.
"""
import hashlib, json, os, re, stat
from pathlib import Path
from adapter_install import _read_at, _exists, _create, _bridge_bytes, game_running
from adapter_discovery import inspect_witcher

NAME='DeckBildOptiScaler.bridge'
RECEIPT='.deckbild-optiscaler-bridge.json'
DLL_NAMES=('OptiScaler.dll','dxgi.dll','d3d12.dll','d3d11.dll','winmm.dll','version.dll','nvngx.dll')
MAX_DLL=128*1024*1024
# Exact instrumented telemetry candidate. Realism .4 has no DeckBildProbe
# producer; its hash must NOT be added simply because its DLL is newer.
CANDIDATE_SHA='36df7e05aabd809335ed276b7bd68083a9144d1c25dddc5e68c300393cadcf2c'
HEX=re.compile(r'[a-f0-9]{64}')

def _hash(data):return hashlib.sha256(data).hexdigest()

def _binary_hash(dfd,name):
    fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=dfd)
    with os.fdopen(fd,'rb') as f:
        info=os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size>MAX_DLL:raise ValueError('invalid binary')
        digest=hashlib.sha256();total=0
        while True:
            data=f.read(1024*1024)
            if not data:break
            total+=len(data)
            if total>MAX_DLL:raise ValueError('binary too large')
            digest.update(data)
        return digest.hexdigest()

def _proxy_hash(dfd,name,library_root,approved):
    info=os.stat(name,dir_fd=dfd,follow_symlinks=False)
    if not stat.S_ISLNK(info.st_mode):
        return _binary_hash(dfd,name)
    if name!='dxgi.dll' or library_root is None:
        raise ValueError('unapproved proxy link')
    expected=Path(library_root)/'versions'/('telemetry-0.9.5-'+approved[:12])/'files'/'OptiScaler.dll'
    actual=os.readlink(name,dir_fd=dfd)
    if not os.path.isabs(actual) or Path(actual)!=expected or expected.resolve(strict=True)!=expected:
        raise ValueError('unapproved proxy target')
    parent=os.open(expected.parent,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        if os.fstat(parent).st_uid!=os.geteuid():raise ValueError('wrong library owner')
        result=_binary_hash(parent,expected.name)
        if os.readlink(name,dir_fd=dfd)!=actual:raise ValueError('proxy changed')
        return result
    finally:os.close(parent)

def _owned(dfd):
    if not _exists(dfd,RECEIPT):return None
    r=json.loads(_read_at(dfd,RECEIPT,4096))
    if not isinstance(r,dict) or r.get('schema')!=1 or r.get('name')!=NAME:
        raise ValueError('invalid receipt')
    if not isinstance(r.get('sha256'),str) or not HEX.fullmatch(r['sha256']):
        raise ValueError('invalid digest')
    return r

def _operate(dfd, action, bridge=None, approved=None, library_root=None):
    if action=='disconnect':
        receipt=_owned(dfd)
        if receipt is None:return 'not_managed'
        if _exists(dfd,NAME):
            if _hash(_read_at(dfd,NAME,4096))!=receipt['sha256']:return 'changed_file'
            os.unlink(NAME,dir_fd=dfd)
        os.unlink(RECEIPT,dir_fd=dfd)
        return 'disconnected'
    if action not in ('check','connect'):return 'unsupported'
    if not isinstance(approved,str) or not HEX.fullmatch(approved):return 'build_not_approved'
    matched=[]
    for name in DLL_NAMES:
        if not _exists(dfd,name):continue
        try:
            if _proxy_hash(dfd,name,library_root,approved)==approved:matched.append(name)
        except (OSError,ValueError):continue
    if len(matched)!=1:
        if not matched and _exists(dfd,RECEIPT):
            receipt=_owned(dfd)
            if receipt and (not _exists(dfd,NAME) or _hash(_read_at(dfd,NAME,4096))==receipt['sha256']):
                return 'inactive_connection'
        return 'ambiguous_binary' if matched else 'compatible_build_missing'
    if _exists(dfd,NAME) or _exists(dfd,RECEIPT):
        receipt=_owned(dfd)
        if receipt and _exists(dfd,NAME) and _hash(_read_at(dfd,NAME,4096))==receipt['sha256']:
            if bridge is not None and _hash(_bridge_bytes(bridge))!=receipt['sha256']:return 'bridge_changed'
            return 'already_configured'
        return 'existing_file'
    if action=='check':return 'ready'
    data=_bridge_bytes(bridge)
    # Atomic no-overwrite publication; interrupted setup can be disconnected.
    _create(dfd,RECEIPT,json.dumps({'schema':1,'name':NAME,'sha256':_hash(data)}).encode())
    _create(dfd,NAME,data)
    return 'connected'

def manage(home, action, bridge=None, approved=None, confirmed=False):
    # Must be invoked as the actual non-root Steam user.
    if os.geteuid()==0:return 'wrong_user'
    if action!='check' and confirmed is not True:return 'confirmation_required'
    try:
        if action!='check' and game_running():return 'game_running'
        scan=inspect_witcher(home,include_paths=True)
        targets=[t for t in scan['targets'] if t['mode']=='DX12']
        if scan['state']!='found' or len(targets)!=1:return 'target_unavailable'
        folder=Path(targets[0]['folder'])
        if folder.resolve()!=folder:return 'target_unavailable'
        fd=os.open(folder,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            if os.fstat(fd).st_uid!=os.geteuid():return 'wrong_user'
            if action!='check' and game_running():return 'game_running'
            if action in ('check','connect') and _exists(fd,'DeckBildLabMetadata.addon64'):return 'other_adapter_present'
            return _operate(fd,action,bridge,approved,Path(home)/'deckbild'/'library')
        finally:os.close(fd)
    except (OSError,ValueError,TypeError):return 'filesystem_conflict'

if __name__=='__main__':
    import sys
    if len(sys.argv)!=4 or sys.argv[1] not in ('check','connect','disconnect'):
        raise SystemExit(2)
    # The approved checksum is fixed by the build, never supplied by the UI.
    print(json.dumps(manage(Path.home(),sys.argv[1],sys.argv[2],CANDIDATE_SHA,sys.argv[3]=='confirmed')))
