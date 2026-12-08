"""Manifest-driven LAB package builder, initially a shadow/replay tool.

Only reviewed source replacements, explicit exact text transformations, and
version changes are supported. Existing executable/binary assets are copied
byte-for-byte, permissions unchanged. No network, publication or credentials.
Run with Python 3.11+ (stdlib only).
"""
import argparse,ast,copy,hashlib,json,re,stat,zipfile
from pathlib import Path,PurePosixPath
PREFIX="DeckBild Lab/"
SCHEMA="deckbild-lab-build-v2"
MAX_ZIP=64*1024*1024
MAX_EXPANDED=128*1024*1024
MAX_TEXT=8*1024*1024
HASH=re.compile(r"[a-f0-9]{64}")
VERSION=re.compile(r"0\.\d{1,4}\.\d{1,4}")
def require(ok,why):
    if not ok:raise ValueError(why)
def digest(b):return hashlib.sha256(b).hexdigest()
def file_sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def relative(n):
    require(type(n) is str and 0<len(n)<=220 and "\\" not in n and ":" not in n and "\0" not in n,"invalid path")
    p=PurePosixPath(n)
    require(not p.is_absolute() and p.as_posix()==n and all(x not in ("",".","..") for x in p.parts),"invalid path")
    return n
def text_path(n):
    relative(n)
    require(PurePosixPath(n).suffix in (".py",".js",".json",".md",".txt",".css"),"not a source text path")
    require(not any(x.startswith(".") for x in PurePosixPath(n).parts),"hidden source path")
    return n
def strict_json(data):
    def pairs(xs):
        d={}
        for k,v in xs:
            require(k not in d,"duplicate JSON key")
            d[k]=v
        return d
    return json.loads(data,object_pairs_hook=pairs,parse_constant=lambda x:(_ for _ in ()).throw(ValueError("nonfinite JSON")))
def fields(d,keys):
    require(type(d) is dict and set(d)==set(keys),"unexpected manifest fields")
def entries(z):
    infos=z.infolist()
    require(len(infos)<=2048 and len({i.filename for i in infos})==len(infos),"duplicate/excess archive entries")
    require(sum(i.file_size for i in infos)<=MAX_EXPANDED,"archive too large")
    result={}
    for i in infos:
        n=i.filename
        require(n.startswith(PREFIX),"archive outside LAB")
        if n!=PREFIX:relative(n.rstrip("/"))
        mode=stat.S_IFMT(i.external_attr>>16)
        require(not i.flag_bits&1 and mode in (0,stat.S_IFREG,stat.S_IFDIR),"nonregular archive entry")
        require(i.is_dir() or mode!=stat.S_IFDIR,"directory mismatch")
        if i.is_dir():require(i.file_size==0,"nonempty directory")
        result[n]=i
    return result
def load_manifest(p):
    require(p.stat().st_size<=65536,"manifest too large")
    m=strict_json(p.read_bytes())
    fields(m,("schema","base_version","version","base_sha256","operations"))
    require(m["schema"]==SCHEMA and all(type(m[k]) is str and VERSION.fullmatch(m[k]) for k in ("base_version","version")),"version")
    require(tuple(map(int,m["version"].split(".")))>tuple(map(int,m["base_version"].split("."))),"version not increasing")
    require(type(m["base_sha256"]) is str and HASH.fullmatch(m["base_sha256"]),"base hash")
    require(type(m["operations"]) is list and 1<=len(m["operations"])<=64,"operation count")
    for op in m["operations"]:
        require(type(op) is dict,"operation")
        kind=op.get("kind")
        keys={"replace":("kind","target","source"),"add":("kind","target","source"),"text":("kind","target","old","new"),"fragment":("kind","target","source","start","end")}.get(kind)
        require(keys is not None,"unknown operation")
        fields(op,keys);text_path(op["target"])
        require(op["target"] not in ("plugin.json","package.json"),"versions are managed separately")
        if "source" in op:text_path(op["source"])
        for k in ("old","new","start","end"):
            if k in op:require(type(op[k]) is str and len(op[k])<=16384 and (k=="new" or bool(op[k])),"invalid text operation")
    return m
def source_bytes(root,n):
    p=root/text_path(n)
    require(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root.resolve()) and p.stat().st_size<=MAX_TEXT,"source file")
    b=p.read_bytes();b.decode("utf-8-sig");return b
def build(base,source,manifest,out):
    m=load_manifest(manifest)
    require(base.is_file() and base.stat().st_size<=MAX_ZIP and file_sha(base)==m["base_sha256"],"wrong base archive")
    require(not out.exists(),"refuse overwrite")
    with zipfile.ZipFile(base) as old:
        original=entries(old)
        changes={};added={}
        def read(n):return changes.get(n,old.read(n))
        for op in m["operations"]:
            n=PREFIX+op["target"];kind=op["kind"]
            if kind=="add":
                require(n not in original and n not in added,"add overwrites")
                added[n]=source_bytes(source,op["source"]);continue
            require(n in original and not original[n].is_dir(),"missing replacement")
            require(original[n].file_size<=MAX_TEXT,"oversize replacement")
            if kind=="replace":
                changes[n]=source_bytes(source,op["source"]);continue
            s=read(n).decode("utf-8")
            if kind=="text":
                require(s.count(op["old"])==1,"text anchor not unique")
                changes[n]=s.replace(op["old"],op["new"]).encode()
            else:
                require(s.count(op["start"])==s.count(op["end"])==1,"fragment anchor not unique")
                a,b=s.index(op["start"]),s.index(op["end"])
                require(a<b,"fragment order")
                fragment=source_bytes(source,op["source"]).decode("utf-8")
                require(fragment.count(op["start"])==1,"fragment signature")
                preamble=fragment[:fragment.index(op["start"])]
                require(all(not line.strip() or line.lstrip().startswith("//") for line in preamble.splitlines()),"unexpected fragment preamble")
                changes[n]=(s[:a]+fragment.rstrip()+s[b:]).encode()
        for name in ("plugin.json","package.json"):
            n=PREFIX+name;d=strict_json(old.read(n))
            require(d["version"]==m["base_version"],"base version mismatch")
            d["version"]=m["version"];changes[n]=(json.dumps(d,indent=2)+"\n").encode()
        require(all(old.read(n)!=b for n,b in changes.items()),"no-op replacement")
        out.parent.mkdir(parents=True,exist_ok=True)
        try:
            with zipfile.ZipFile(out,"x",zipfile.ZIP_DEFLATED,compresslevel=5) as z:
                for n,i in original.items():z.writestr(copy.copy(i),changes.get(n,old.read(i)))
                for n,b in added.items():
                    i=zipfile.ZipInfo(n,(2024,1,1,0,0,0));i.compress_type=zipfile.ZIP_DEFLATED;i.external_attr=0o100644<<16
                    z.writestr(i,b)
            with zipfile.ZipFile(out) as z:
                require(set(entries(z))==set(original)|set(added),"entry mismatch")
                require({n for n in original if z.read(n)!=old.read(n)}==set(changes),"unexpected file changes")
                require(all(z.getinfo(n).external_attr==i.external_attr for n,i in original.items()),"permissions changed")
                require(z.testzip() is None,"archive corrupt")
                for n in z.namelist():
                    if n.endswith(".py"):ast.parse(z.read(n).decode("utf-8-sig"))
            return dict(schema="deckbild-lab-build-receipt-v2",version=m["version"],base_sha256=m["base_sha256"],output_sha256=file_sha(out),changed=sorted(changes),added=sorted(added),runtime_approved=False,published=False)
        except Exception:
            out.unlink(missing_ok=True);raise
def compare(a,b):
    with zipfile.ZipFile(a) as x,zipfile.ZipFile(b) as y:
        left,right=entries(x),entries(y)
        require(set(left)==set(right),"different archive files")
        for n in left:
            require(x.read(n)==y.read(n) and left[n].external_attr==right[n].external_attr,"replay mismatch: "+n)
        return dict(entries=len(left),content_and_permissions_equal=True,archive_bytes_equal=file_sha(a)==file_sha(b))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("base",type=Path);p.add_argument("source",type=Path);p.add_argument("manifest",type=Path);p.add_argument("out",type=Path)
    p.add_argument("--compare",type=Path)
    a=p.parse_args();r=build(a.base,a.source,a.manifest,a.out)
    if a.compare:r["replay"]=compare(a.out,a.compare)
    print("LAB_BUILD_V2_RECEIPT "+json.dumps(r,sort_keys=True,allow_nan=False),flush=True)
