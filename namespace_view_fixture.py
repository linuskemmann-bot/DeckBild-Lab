"""Research-only mount namespace proof using synthetic files, never Steam paths.

This tests a private DX12 directory view using a directory bind mount. It
does not start a game, change launch options, require elevated privileges,
or claim Proton compatibility. There is intentionally no arbitrary-path
entrypoint or production registration.
"""
import hashlib,json,os,shutil,stat,subprocess,sys,tempfile
from pathlib import Path
ORIGINAL="amd_fidelityfx_loader_dx12.dll"
BACKUP="DeckBildNativeOriginal.dll"
MARKER=".deckbild-native-session"
ORIGINAL_BYTES=b"synthetic original"
CANDIDATE_BYTES=b"synthetic observer"
RESOURCE_BYTES=b"synthetic adjacent resource"
SCHEMA="private-dx12-view-fixture-v1"

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def snapshot(root):
    return {p.name:sha(p) for p in root.iterdir() if p.is_file() and not p.is_symlink()}

def build_fixture(root):
    game=root/"game"/"bin"/"x64_dx12"
    view=root/"private-view"
    game.mkdir(parents=True,mode=0o700);view.mkdir(mode=0o700)
    for name,value in ((ORIGINAL,ORIGINAL_BYTES),("resource.bin",RESOURCE_BYTES)):
        (game/name).write_bytes(value)
        (view/name).write_bytes(value)
    (view/BACKUP).write_bytes(ORIGINAL_BYTES)
    (view/ORIGINAL).write_bytes(CANDIDATE_BYTES)
    return game,view

def expected_view():
    return {ORIGINAL:hashlib.sha256(CANDIDATE_BYTES).hexdigest(),
            BACKUP:hashlib.sha256(ORIGINAL_BYTES).hexdigest(),
            "resource.bin":hashlib.sha256(RESOURCE_BYTES).hexdigest()}

def child_code():
    # The only mutable directory is the private staged view. No host paths
    # or machine identifiers are emitted. Never allow a general command.
    return ("import hashlib,json,pathlib,sys; "
        "p=pathlib.Path(sys.argv[1]); "
        "d={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in p.iterdir() if f.is_file()}; "
        "(p/"+repr(MARKER)+").write_bytes(b'fixture'); "
        "print(json.dumps(d,sort_keys=True))")

def command(bwrap,game,view):
    return [bwrap,"--unshare-user","--die-with-parent","--new-session","--cap-drop","ALL",
            "--ro-bind","/","/","--bind",str(view),str(game),
            "--chdir",str(game),"--",sys.executable,"-I","-c",child_code(),str(game)]

def probe():
    result={"schema":SCHEMA,"status":"blocked","reason":"namespace_unavailable",
            "host_unchanged":False,"private_marker_verified":False,
            "view_identity_verified":False,"actual_game_route":False,
            "installation_authorized":False,"runtime_approved":False}
    bwrap=shutil.which("bwrap")
    if not bwrap:return result
    if os.geteuid()==0:
        result["reason"]="non_root_required";return result
    with tempfile.TemporaryDirectory(prefix="deckbild-view-fixture-") as tmp:
        game,view=build_fixture(Path(tmp))
        before=snapshot(game)
        try:
            p=subprocess.run(command(bwrap,game,view),stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL,timeout=12,check=False)
        except (OSError,subprocess.TimeoutExpired):
            result["reason"]="namespace_launch_failed"
        else:
            if p.returncode==0 and len(p.stdout)<=2048:
                try:value=json.loads(p.stdout)
                except (ValueError,TypeError):value=None
                result["view_identity_verified"]=value==expected_view()
                marker=view/MARKER
                result["private_marker_verified"]=marker.is_file() and marker.read_bytes()==b"fixture"
                result["reason"]="view_mismatch"
            else:result["reason"]="namespace_launch_failed"
        result["host_unchanged"]=snapshot(game)==before and not (game/MARKER).exists() and not (game/BACKUP).exists()
        if not result["host_unchanged"]:
            result.update(status="failed",reason="host_changed")
        elif result["view_identity_verified"] and result["private_marker_verified"]:
            result.update(status="passed",reason="synthetic_directory_view_verified")
        elif result["reason"]=="view_mismatch":
            result["status"]="failed"
        return result

if __name__=="__main__":
    r=probe();print(json.dumps(r,sort_keys=True))
    sys.exit(1 if r["status"]=="failed" else 0)
