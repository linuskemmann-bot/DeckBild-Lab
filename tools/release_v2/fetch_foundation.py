"""Resolve the durable, published LAB foundation by immutable release/asset identity."""
import argparse,hashlib,json,subprocess
from pathlib import Path
REPO="linuskemmann-bot/DeckBild-Lab"
TAG="v0.4.63"
RELEASE=473981118
ASSET=851177633
NAME="DeckBild-Lab-0.4.63.zip"
BYTES=1878597
SHA="9176e451cd8032050cd944be292ca9f047aede10f107a69bc960204036917e8b"
def require(ok,why):
    if not ok:raise ValueError(why)
def validate(release):
    require(release["id"]==RELEASE and release["tag_name"]==TAG and release["draft"] is False and release["prerelease"] is False,"foundation release identity")
    assets=[a for a in release["assets"] if a["name"]==NAME]
    require(len(assets)==1,"foundation asset inventory")
    a=assets[0]
    require(a["id"]==ASSET and a["size"]==BYTES and a["digest"]=="sha256:"+SHA,"foundation asset identity")
def fetch(out,api):
    require(not out.exists(),"refuse overwrite")
    validate(json.loads(api("releases/tags/"+TAG)))
    raw=api("releases/assets/"+str(ASSET),binary=True)
    require(len(raw)==BYTES and hashlib.sha256(raw).hexdigest()==SHA,"foundation content identity")
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open("xb") as f:f.write(raw)
    print("V2_LAB_DURABLE_FOUNDATION_PASS",ASSET,SHA,flush=True)
def gh(path,binary=False):
    args=["gh","api","repos/"+REPO+"/"+path]
    if binary:args+=["-H","Accept: application/octet-stream"]
    return subprocess.check_output(args,timeout=90)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("out",type=Path);a=p.parse_args();fetch(a.out,gh)
