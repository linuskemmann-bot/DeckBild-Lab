"""Research-only build qualification of a complete FFX export surface.

Input: known original x64 loader, candidate compiled from reviewed source.
Output: local hashes / strict equality; never changes the game directory.
Do not infer physical game compatibility from SDK fixture qualification.
"""
import json,sys
from pathlib import Path
from forwarder_abi import inspect,parity,definition,requirements,InvalidPE
from native_abi import EXPORTS
def names(surface):return {n for r in surface.values() for n in r["names"]}
def exact_ffx(surface):
    requirements(surface,EXPORTS)
    if names(surface)!=EXPORTS or len(surface)!=len(EXPORTS) or any(r["forwarded"] for r in surface.values()):
        raise InvalidPE("unqualified FFX export surface")
def build_definition(original):
    a=inspect(original);exact_ffx(a["exports"])
    return definition(a["exports"],EXPORTS,"DeckBildNativeOriginal")
def qualify(original,candidate):
    a=inspect(original);b=inspect(candidate)
    exact_ffx(a["exports"]);exact_ffx(b["exports"])
    if not parity(a["exports"],b["exports"]) or a["sha256"]==b["sha256"]:raise InvalidPE("export parity or identity")
    return {"schema":"ffx-forwarder-abi-v1","original_sha256":a["sha256"],"candidate_sha256":b["sha256"],"export_count":len(a["exports"]),"names_ordinals_equal":True,"game_qualified":False}
if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="definition":print(build_definition(Path(sys.argv[2])),end="")
    elif len(sys.argv)==4 and sys.argv[1]=="compare":print(json.dumps(qualify(Path(sys.argv[2]),Path(sys.argv[3])),sort_keys=True))
    else:raise SystemExit("usage: qualify_ffx_forwarder.py definition original.dll | compare original.dll candidate.dll")
