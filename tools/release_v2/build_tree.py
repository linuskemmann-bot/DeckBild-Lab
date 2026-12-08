"""Build from the canonical editable LAB tree and immutable binary foundation.

The base ZIP supplies immutable entries and original ZIP metadata only.
Editable code always comes from release-src/src. A reviewed candidate plan
explicitly pins all changed/added file hashes, so no incidental edits ship.
No release or binary approval. The first replay is version 0.4.63.
"""
import argparse,ast,copy,json,re,stat,zipfile
from pathlib import Path
from build_lab import entries,require,file_sha,digest,strict_json,relative,text_path,compare,HASH,VERSION,MAX_TEXT
from snapshot_release import EDITABLE
PREFIX="DeckBild Lab/"
def editable_path(n):
    relative(n)
    require(n.startswith(PREFIX) and Path(n).suffix.lower() in EDITABLE and not any(x.startswith(".") for x in Path(n).parts),"editable source path")
    return n
def load_plan(path):
    require(path.stat().st_size<=65536,"plan size")
    p=strict_json(path.read_bytes())
    require(type(p) is dict and set(p)=={"schema","version","foundation_sha256","changes","additions"} and p["schema"]=="deckbild-lab-tree-plan-v2" and type(p["version"]) is str and VERSION.fullmatch(p["version"]) and type(p["foundation_sha256"]) is str and HASH.fullmatch(p["foundation_sha256"]),"tree plan")
    for key in ("changes","additions"):
        require(type(p[key]) is dict and len(p[key])<=128,"source delta")
        for n,h in p[key].items():editable_path(n);require(type(h) is str and HASH.fullmatch(h),"source digest")
    require(not set(p["changes"])&set(p["additions"]),"overlapping source delta")
    return p
def source(src,n):
    p=src/editable_path(n)
    require(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(src.resolve()) and p.stat().st_size<=MAX_TEXT,"source file")
    b=p.read_bytes();b.decode("utf-8-sig")
    if n.endswith(".py"):ast.parse(b.decode("utf-8-sig"))
    return b
def build(foundation,tree,plan_path,out):
    p=load_plan(plan_path);m=strict_json((tree/"snapshot.json").read_bytes());src=tree/"src"
    require(m["schema"]=="deckbild-release-source-snapshot-v2" and m["runtime_approved"] is False and file_sha(foundation)==m["base_zip_sha256"]==p["foundation_sha256"],"foundation identity")
    require(tuple(map(int,p["version"].split(".")))>=tuple(map(int,m["version"].split("."))),"version downgrade")
    require(not out.exists(),"refuse overwrite")
    with zipfile.ZipFile(foundation) as old:
        original=entries(old);rows=m["entries"]
        require([r["path"] for r in rows]==list(original),"snapshot entries")
        expected={r["path"] for r in rows if r["editable"]}
        present=set()
        for f in src.rglob("*"):
            require(not f.is_symlink(),"source symlink")
            if f.is_file():present.add(f.relative_to(src).as_posix())
        require(set(p["changes"])<=expected and not set(p["additions"])&set(original) and present==expected|set(p["additions"]),"source tree/delta inventory")
        data={}
        for r in rows:
            n=r["path"];i=original[n];b=old.read(i)
            require(len(b)==r["bytes"] and digest(b)==r["sha256"] and i.external_attr==r["external_attr"],"foundation entry drift")
            if r["editable"]:
                b=source(src,n)
                require(digest(b)==p["changes"].get(n,r["sha256"]),"undeclared source edit: "+n)
                if n in p["changes"]:require(digest(b)!=r["sha256"],"declared no-op")
            data[n]=b
        for n,h in p["additions"].items():
            b=source(src,n);require(digest(b)==h,"added source digest");data[n]=b
        for n in ("plugin.json","package.json"):require(strict_json(data[PREFIX+n])["version"]==p["version"],"source version mismatch")
        if p["version"]==m["version"]:require(not p["changes"] and not p["additions"],"same-version changed package")
        out.parent.mkdir(parents=True,exist_ok=True)
        try:
            with zipfile.ZipFile(out,"x",zipfile.ZIP_DEFLATED,compresslevel=5) as z:
                for n,i in original.items():z.writestr(copy.copy(i),data[n])
                for n in sorted(p["additions"]):
                    i=zipfile.ZipInfo(n,(2024,1,1,0,0,0));i.compress_type=zipfile.ZIP_DEFLATED;i.external_attr=0o100644<<16
                    z.writestr(i,data[n])
            with zipfile.ZipFile(out) as z:
                require(set(entries(z))==set(data) and z.testzip() is None,"package inventory")
                require(all(z.read(n)==b for n,b in data.items()) and all(z.getinfo(n).external_attr==i.external_attr for n,i in original.items()),"package bytes/mode")
            return dict(schema="deckbild-lab-tree-build-receipt-v2",version=p["version"],source_files=len(present),immutable_entries=len(original)-len(expected),zip_sha256=file_sha(out),changes=sorted(p["changes"]),additions=sorted(p["additions"]),runtime_approved=False,published=False)
        except Exception:
            out.unlink(missing_ok=True);raise
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for n in ("foundation","tree","plan","out"):p.add_argument(n,type=Path)
    p.add_argument("--compare",type=Path);a=p.parse_args()
    r=build(a.foundation,a.tree,a.plan,a.out)
    if a.compare:r["replay"]=compare(a.compare,a.out)
    print("LAB_DIRECT_TREE_BUILD_PASS "+json.dumps(r,sort_keys=True,allow_nan=False),flush=True)
