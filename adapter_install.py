"""Explicit, reversible installation of our metadata add-on only.
Runs as the Steam user, never root. No proxy DLL, INI or launch-option writes.
"""
import configparser, hashlib, json, os, stat, sys, tempfile
from pathlib import Path
from adapter_discovery import inspect_witcher
from adapter_package import package_status

NAME='DeckBildLabMetadata.addon64'
RECEIPT='.deckbild-lab-addon.json'
LIMIT=16*1024*1024

def _read_at(dfd,name,limit):
    fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=dfd)
    with os.fdopen(fd,'rb') as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):raise ValueError('not_regular')
        b=f.read(limit+1)
        if len(b)>limit:raise ValueError('too_large')
        return b

def _exists(dfd,name):
    try:os.stat(name,dir_fd=dfd,follow_symlinks=False);return True
    except FileNotFoundError:return False

def _create(dfd,name,data):
    # Publish a fully written file, without replacing an existing name.
    tmp='.deckbild-lab-'+os.urandom(16).hex()+'.tmp'
    fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=dfd)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        os.link(tmp,name,src_dir_fd=dfd,dst_dir_fd=dfd,follow_symlinks=False)
    finally:os.unlink(tmp,dir_fd=dfd)

def _digest(data):return hashlib.sha256(data).hexdigest()

def game_running():
    # Best-effort second guard, not a substitute for explicitly closing the game.
    for p in Path('/proc').iterdir():
        if not p.name.isdigit():continue
        try:
            if p.stat().st_uid!=os.geteuid():continue
            if (p/'comm').read_text().strip().lower()=='witcher3.exe':return True
            with (p/'cmdline').open('rb') as f:args=f.read(65536).split(b'\0')
            if any(a.replace(b'\\',b'/').rsplit(b'/',1)[-1].lower()==b'witcher3.exe' for a in args):return True
        except (OSError,UnicodeError):continue
    return False

def _operate(dfd, action, binary):
    if action=='remove':
        if not _exists(dfd,RECEIPT):return 'not_managed'
        receipt=json.loads(_read_at(dfd,RECEIPT,4096))
        if receipt.get('schema')!=1 or receipt.get('name')!=NAME:return 'not_managed'
        if _exists(dfd,NAME):
            if _digest(_read_at(dfd,NAME,LIMIT))!=receipt.get('sha256'):return 'changed_file'
            os.unlink(NAME,dir_fd=dfd)
        os.unlink(RECEIPT,dir_fd=dfd)
        return 'removed'
    if _exists(dfd,NAME) or _exists(dfd,RECEIPT):return 'existing_file'
    config=configparser.ConfigParser(interpolation=None,strict=True)
    config.read_string(_read_at(dfd,'ReShade.ini',1024*1024).decode('utf-8-sig'))
    sections=[s for s in config.sections() if s.lower()=='addon']
    if len(sections)>1:return 'custom_path'
    path=config.get(sections[0],'AddonPath',fallback='.') if sections else '.'
    if path.strip() not in ('','.','./','.\\'):return 'custom_path'
    if not binary:return 'package_unavailable'
    receipt=json.dumps({'schema':1,'name':NAME,'sha256':_digest(binary)}).encode()
    # Receipt first: interrupted installation can be explicitly cleaned up.
    _create(dfd,RECEIPT,receipt)
    try:_create(dfd,NAME,binary)
    except Exception:
        # Keep receipt for explicit recovery; never overwrite another file.
        raise
    return 'installed'

def manage(home,root,mode,action,confirmed):
    if os.geteuid()==0:return 'wrong_user'
    if confirmed is not True or mode not in ('DX11','DX12') or action not in ('install','remove'):return 'confirmation_required'
    try:
        if game_running():return 'game_running'
        scan=inspect_witcher(home,include_paths=True)
        matches=[t for t in scan['targets'] if t['mode']==mode]
        if scan['state']!='found' or len(matches)!=1:return 'target_unavailable'
        target=matches[0]
        if action=='install' and target['state']!='reshade_candidate':return 'reshade_required'
        binary=None
        if action=='install':
            if package_status(root)!='bundled':return 'package_unavailable'
            with (Path(root)/'adapter'/NAME).open('rb') as f:binary=f.read(LIMIT+1)
            if len(binary)>LIMIT:return 'package_unavailable'
        folder=Path(target['folder'])
        if folder.resolve()!=folder:return 'target_unavailable'
        dfd=os.open(folder,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            if os.fstat(dfd).st_uid!=os.geteuid():return 'wrong_user'
            if game_running():return 'game_running'
            return _operate(dfd,action,binary)
        finally:os.close(dfd)
    except (OSError,ValueError,TypeError,AttributeError,configparser.Error):return 'filesystem_conflict'

if __name__=='__main__':
    if len(sys.argv)!=4:print(json.dumps('confirmation_required'))
    else:print(json.dumps(manage(Path.home(),Path(__file__).resolve().parent,sys.argv[1],sys.argv[2],sys.argv[3]=='confirmed')))
