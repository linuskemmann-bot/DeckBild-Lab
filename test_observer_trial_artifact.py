"""Use the actual previously qualified SDK DLL and receipt in a temporary
installation fixture. Fake proc mappings are explicit; no real game is touched.
"""
import asyncio,hashlib,json,os,shutil,tempfile,sys
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from observer_trial import preflight,install,restore,producer,CANDIDATE_SCHEMA,EXE,PROVIDER
from native_loader_transaction import ORIGINAL,BACKUP,JOURNAL
from native_render_evidence import canonical,summarize
from native_dispatch_receipt import parse
from test_native_abi import fixture
from measurement_bridge import SessionBridge
from fixed_measurement import Bridge
RUN="b"*32
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
async def exercise(sdk,candidate,receipt,manifest):
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);game=root/"game-fixture";game.mkdir()
        proc=root/"proc-fixture";proc.mkdir()
        (game/EXE).write_bytes(fixture("direct"))
        for n in (ORIGINAL,PROVIDER):shutil.copyfile(sdk/n,game/n)
        # Exact candidate and real AMD SDK provider bytes; not Witcher.
        cand=root/"observer.dll";shutil.copyfile(candidate,cand)
        info={"state":"found","targets":[{"mode":"DX12","folder":str(game),"proxies":[],"addon_present":False}]}
        patches=[patch(m+".inspect_witcher",return_value=info) for m in ("observer_trial","qualified_ffx_producer","native_route")]
        for p in patches:p.start()
        bridge=None
        try:
            plan=preflight(root,cand,manifest);assert plan.sdk_exact
            assert not (game/JOURNAL).exists()
            before={n:sha(game/n) for n in (EXE,ORIGINAL,PROVIDER)}
            assert install(plan,manifest,lambda:True,lambda:True,proc)=="installed"
            assert sha(game/ORIGINAL)==manifest["candidate_sha256"] and sha(game/BACKUP)==before[ORIGINAL]
            p=proc/"123";p.mkdir()
            (p/"comm").write_bytes(b"witcher3.exe\n")
            (p/"cmdline").write_bytes(b"witcher3.exe\0")
            (p/"stat").write_text("123 (witcher3.exe) S "+"0 "*18+"42 0\n")
            lines=[]
            for i,n in enumerate((EXE,ORIGINAL,BACKUP,PROVIDER)):
                s=(game/n).stat()
                lines.append(f"{0x1000+i*0x1000:x}-{0x2000+i*0x1000:x} r-xp 0 {os.major(s.st_dev):x}:{os.minor(s.st_dev):x} {s.st_ino} /fixture/{n}\n")
            (p/"maps").write_text("".join(lines))
            host=producer(plan,lambda:True,proc)
            settings=root/"DeckBild";settings.mkdir()
            async def run(fn,*args):return fn(*args)
            plugin=SimpleNamespace(_file=lambda app:root/"absent.json",_read=lambda app:{},_run=run)
            runtime=SimpleNamespace(processes=lambda app:[123] if p.exists() else [])
            bridge=SessionBridge(plugin,settings,runtime,host,canonical)
            await bridge.start()
            client=Bridge(root/"Lab")
            result=await client.request(RUN,"attach")
            assert result["native_evidence_protocol"]==1
            # Copy the actual isolated WARP receipt with its original run ID.
            # It remains fixture evidence and is never uploaded as game data.
            out=game/host.session.filename
            shutil.copyfile(receipt,out)
            data=(await client.request(RUN,"native_snapshot"))["evidence"]
            assert data["ffx"]==parse(receipt.read_bytes(),RUN)
            assert summarize(data,RUN)["ffx"]["dispatch_samples"]==3
            assert await client.request(RUN,"release")=={"phase":"released"}
            assert p.exists() and not (game/".deckbild-native-session").exists()
            await bridge.stop();bridge=None
            shutil.rmtree(p)
            assert restore(plan,lambda:True,proc)=="restored"
            assert {n:sha(game/n) for n in before}==before
            assert not (game/BACKUP).exists() and not (game/JOURNAL).exists()
            print("PASS: actual compiled SDK candidate, real WARP receipt, actual DeckBild/Lab socket, exact rollback; simulated game mappings only")
        finally:
            if bridge is not None:await bridge.stop()
            for p in reversed(patches):p.stop()
if __name__=="__main__":
    if len(sys.argv)!=5:raise SystemExit("fixture only: sdk candidate receipt manifest")
    sdk,candidate,receipt,manifest=map(Path,sys.argv[1:])
    asyncio.run(exercise(sdk,candidate,receipt,json.loads(manifest.read_text())))
