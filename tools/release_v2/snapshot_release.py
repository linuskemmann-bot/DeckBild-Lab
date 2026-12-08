"""Import exact editable source from an already public, verified LAB release.

No native binary is copied into Git. The original package is the immutable
binary foundation during migration. First prove exact source-tree replay.
"""
import argparse,copy,json,stat,zipfile
from pathlib import Path,PurePosixPath
from build_lab import entries,require,file_sha,digest,compare
EDITABLE={".py",".js",".json",".md",".txt",".css",".html",".sh",".cpp",".h",".hpp",".ini",".cfg",".toml",".yaml",".yml",".ts",".tsx"}
def snapshot(package,out,expected_sha,version):
    require(file_sha(package)==expected_sha and not out.exists(),"snapshot source")
    out.mkdir(parents=True)
    with zipfile.ZipFile(package) as z:
        a=entries(z);rows=[]
        require(json.loads(z.read("DeckBild Lab/plugin.json"))["version"]==version,"version")
        for n,i in a.items():
            b=z.read(i);rel=PurePosixPath(n)
            edit=not i.is_dir() and rel.suffix.lower() in EDITABLE and not any(x.startswith(".") for x in rel.parts)
            if edit:
                try:b.decode("utf-8-sig")
                except UnicodeDecodeError:edit=False
                # Snapshot only publicly released text bytes; no external files.
                if edit:
                    p=out/"src"/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
                    p.chmod(0o755 if (i.external_attr>>16)&0o111 else 0o644)
            rows.append(dict(path=n,sha256=digest(b),bytes=len(b),external_attr=i.external_attr,editable=edit,directory=i.is_dir()))
    m=dict(schema="deckbild-release-source-snapshot-v2",version=version,base_zip_sha256=expected_sha,entries=rows,runtime_approved=False)
    (out/"snapshot.json").write_text(json.dumps(m,indent=2,sort_keys=True,allow_nan=False)+"\n")
    return m
def replay(package,tree,out):
    require(not out.exists(),"replay target")
    m=json.loads((tree/"snapshot.json").read_bytes())
    require(m["schema"]=="deckbild-release-source-snapshot-v2" and m["runtime_approved"] is False and file_sha(package)==m["base_zip_sha256"],"snapshot identity")
    with zipfile.ZipFile(package) as old:
        original=entries(old)
        require([r["path"] for r in m["entries"]]==list(original),"snapshot entries")
        expected={r["path"] for r in m["entries"] if r["editable"]}
        present={p.relative_to(tree/"src").as_posix() for p in (tree/"src").rglob("*") if p.is_file()}
        require(present==expected,"source tree inventory")
        with zipfile.ZipFile(out,"x",zipfile.ZIP_DEFLATED,compresslevel=5) as z:
            for r in m["entries"]:
                n=r["path"];i=original[n]
                b=(tree/"src"/n).read_bytes() if r["editable"] else old.read(i)
                require(len(b)==r["bytes"] and digest(b)==r["sha256"] and i.external_attr==r["external_attr"],"snapshot drift: "+n)
                z.writestr(copy.copy(i),b)
    result=compare(package,out)
    result.update(editable_files=len(expected),immutable_entries=len(original)-len(expected))
    return result
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("package",type=Path);p.add_argument("tree",type=Path);p.add_argument("rebuilt",type=Path);p.add_argument("sha");p.add_argument("version")
    a=p.parse_args();snapshot(a.package,a.tree,a.sha,a.version);r=replay(a.package,a.tree,a.rebuilt)
    print("LAB_SOURCE_SNAPSHOT_REPLAY_PASS "+json.dumps(r,sort_keys=True),flush=True)
