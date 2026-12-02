"""CI-only: compare every output frame to the SHA-verified original fixture."""
import sys
from pathlib import Path
from fsr_full_test import MODES,data
original,sm51,sm50=map(Path,sys.argv[1:])
for mode in MODES:
    for folder,profile in ((sm51,"sm51"),(sm50,"sm50")):
        raw=(folder/(mode+".txt")).read_bytes()
        assert b"fixture_revision=precompiled-dxbc-v1" in raw
        assert ("fixture_pso_profile="+profile+" hr=0").encode() in raw
        assert ("fixture_pso_profile="+("sm50" if profile=="sm51" else "sm51")).encode() not in raw
    for i in range(6):
        suffix="bypass" if mode=="bypass" else "queued-upscale"
        name=f"{mode}-{i}-{suffix}.f32"
        ref=original/name
        assert ref.read_bytes()==(sm51/name).read_bytes(),("SM5.1 not bit exact",name)
        a,b=data(ref),data(sm50/name)
        assert max(abs(x-y) for x,y in zip(a,b))<=2e-5,("SM5.0 deviation",name)
print("PASS: original vs precompiled SM5.1 24/24 bit exact; SM5.0 24/24 within 2e-5")
