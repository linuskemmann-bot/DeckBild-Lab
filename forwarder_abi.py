"""Read-only, local ABI qualification for candidate FFX/Streamline forwarding.

Full export surface is checked locally, not sent to Lab telemetry. This module
does not generate or install a DLL, invoke game code, or mutate the game.
"""
import hashlib,os,re,stat,struct
from native_abi import PE,MAX_TABLE,InvalidPE
def export_surface(pe):
    r,n=pe.directory(0)
    if not r or n<40:raise InvalidPE("exports")
    e=pe.at(r,40);base,functions,names,addr,nptr,ords=struct.unpack_from("<6I",e,16)
    if not 1<=base<=65535 or not 1<=functions<=MAX_TABLE or names>MAX_TABLE or base+functions-1>65535:
        raise InvalidPE("export count")
    result={}
    for i in range(functions):
        v=struct.unpack("<I",pe.at(addr+i*4,4))[0]
        if not v:continue
        forwarded=r<=v<r+n
        if forwarded:pe.name(v)
        else:pe.rva(v)
        result[base+i]={"names":[],"forwarded":forwarded}
    seen=set()
    for i in range(names):
        name=pe.name(struct.unpack("<I",pe.at(nptr+i*4,4))[0])
        ordinal=base+struct.unpack("<H",pe.at(ords+i*2,2))[0]
        if ordinal not in result or name in seen:raise InvalidPE("export names")
        seen.add(name);result[ordinal]["names"].append(name)
    for row in result.values():row["names"].sort()
    return result
def inspect(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        before=os.fstat(f.fileno())
        if not stat.S_ISREG(before.st_mode):raise InvalidPE("file")
        surface=export_surface(PE(f));f.seek(0)
        h=hashlib.sha256()
        for data in iter(lambda:f.read(1024*1024),b""):h.update(data)
        after=os.fstat(f.fileno())
        if (before.st_size,before.st_mtime_ns,before.st_ctime_ns,before.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ctime_ns,after.st_ino):raise InvalidPE("changed")
        return {"sha256":h.hexdigest(),"exports":surface}
def parity(original,proxy):
    # Every name, alias, ordinal and ordinal-only slot must survive.
    # Forwarding implementation may differ, but ABI surface must not.
    return {i:r["names"] for i,r in original.items()}=={i:r["names"] for i,r in proxy.items()}
def requirements(surface,intercept):
    names={n for r in surface.values() for n in r["names"]}
    if not set(intercept)<=names:raise InvalidPE("missing intercepted entry")
    for r in surface.values():
        if len(r["names"])!=1:raise InvalidPE("alias or ordinal-only export needs explicit qualification")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_@$?]*",r["names"][0]):raise InvalidPE("unsupported export name")
    return True
def definition(surface,intercept,sibling):
    """Research-only build plan. No file writes; reject unqualified surfaces."""
    if sibling not in ("DeckBildSemanticOriginal","DeckBildNativeOriginal"):raise InvalidPE("sibling")
    requirements(surface,intercept)
    result=["EXPORTS"]
    for i,row in sorted(surface.items()):
        n=row["names"][0]
        result.append(f"    {n} @{i}" if n in intercept else f"    {n}={sibling}.{n} @{i}")
    return "\n".join(result)+"\n"
