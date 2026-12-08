"""Read-only native FSR ABI preflight; research only, no game modification.
Inspect bounded PE headers/import/export tables without mapping executable code.
Never infer a dispatch from a DLL name or export alone.
"""
import os,stat,struct
from pathlib import Path
MAX_FILE=512*1024*1024
MAX_TABLE=4096
LOADER="amd_fidelityfx_loader_dx12.dll"
EXPORTS=frozenset(("ffxCreateContext","ffxDestroyContext","ffxConfigure","ffxQuery","ffxDispatch"))
class InvalidPE(ValueError):pass

class PE:
    def __init__(self,f):
        self.f=f;self.size=os.fstat(f.fileno()).st_size
        if not 64<=self.size<=MAX_FILE:raise InvalidPE("size")
        if self.read(0,2)!=b"MZ":raise InvalidPE("dos")
        off=self.u32(0x3c)
        if self.read(off,4)!=b"PE\0\0":raise InvalidPE("signature")
        machine,n,_,_,_,opt,_=struct.unpack("<HHIIIHH",self.read(off+4,20))
        if machine!=0x8664 or not 1<=n<=96 or not 112<=opt<=4096:raise InvalidPE("architecture")
        self.optional=off+24
        if self.u16(self.optional)!=0x20b:raise InvalidPE("format")
        self.imagebase=struct.unpack("<Q",self.read(self.optional+24,8))[0]
        self.headers=self.u32(self.optional+60)
        if not 0<self.headers<=self.size:raise InvalidPE("headers")
        self.dirs=min(self.u32(self.optional+108),16)
        if 112+self.dirs*8>opt:raise InvalidPE("directory")
        self.sections=[]
        for i in range(n):
            sec=self.read(self.optional+opt+40*i,40)
            vs,va,rs,rp=struct.unpack_from("<IIII",sec,8)
            if rp+rs>self.size or va+max(vs,rs)>2**32:raise InvalidPE("section")
            self.sections.append((va,rs,rp))
    def read(self,off,n):
        if off<0 or n<0 or off+n>self.size:raise InvalidPE("range")
        self.f.seek(off);data=self.f.read(n)
        if len(data)!=n:raise InvalidPE("short")
        return data
    def u16(self,o):return struct.unpack("<H",self.read(o,2))[0]
    def u32(self,o):return struct.unpack("<I",self.read(o,4))[0]
    def rva(self,r,n=1):
        matches=[]
        if 0<=r and r+n<=self.headers:matches.append(r)
        for va,rs,rp in self.sections:
            if va<=r and r+n<=va+rs:matches.append(rp+r-va)
        if len(matches)!=1:raise InvalidPE("unmapped")
        return matches[0]
    def at(self,r,n):return self.read(self.rva(r,n),n)
    def name(self,r):
        data=bytearray()
        for i in range(256):
            c=self.at(r+i,1)
            if c==b"\0":
                if not data:raise InvalidPE("empty name")
                try:return data.decode("ascii")
                except UnicodeError:raise InvalidPE("name")
            if c[0]<32 or c[0]>126:raise InvalidPE("name")
            data.extend(c)
        raise InvalidPE("name length")
    def directory(self,i):
        if i>=self.dirs:return (0,0)
        return struct.unpack("<II",self.read(self.optional+112+i*8,8))
    def imported_libraries(self,delay=False):
        r,n=self.directory(13 if delay else 1)
        if not r and not n:return set()
        stride=32 if delay else 20
        if not r or n<stride or n>MAX_TABLE*stride:raise InvalidPE("import table")
        names=set()
        for i in range(min(n//stride,MAX_TABLE)):
            row=struct.unpack("<"+("8I" if delay else "5I"),self.at(r+i*stride,stride))
            if not any(row):return names
            if delay:
                # PE32+ delay descriptors must express their addresses as RVAs.
                if row[0]!=1:raise InvalidPE("delay attributes")
                name=row[1]
            else:name=row[3]
            names.add(self.name(name).lower())
        raise InvalidPE("import terminator")
    def loader_symbols(self,delay=False):
        # Only inspect thunks belonging to the allowlisted native AMD DLL.
        r,n=self.directory(13 if delay else 1)
        if not r and not n:return set()
        stride=32 if delay else 20
        if not r or n<stride or n>MAX_TABLE*stride:raise InvalidPE("import table")
        found=set()
        for i in range(n//stride):
            row=struct.unpack("<"+("8I" if delay else "5I"),self.at(r+i*stride,stride))
            if not any(row):return found
            if delay and row[0]!=1:raise InvalidPE("delay attributes")
            if self.name(row[1] if delay else row[3]).lower()!=LOADER:continue
            table=(row[4] if delay else row[0] or row[4])
            if not table:raise InvalidPE("thunk missing")
            for j in range(MAX_TABLE):
                v=struct.unpack("<Q",self.at(table+j*8,8))[0]
                if not v:break
                if v&(1<<63):continue
                if v>0xffffffff-2:raise InvalidPE("thunk")
                symbol=self.name(v+2)
                if symbol in EXPORTS:found.add(symbol)
            else:raise InvalidPE("thunk limit")
        raise InvalidPE("import terminator")
    def named_exports(self):
        r,n=self.directory(0)
        if not r and not n:return set()
        if not r or n<40:raise InvalidPE("export directory")
        e=self.at(r,40);functions,names,addr,nptr,ords=struct.unpack_from("<IIIII",e,20)
        if names>MAX_TABLE or functions>MAX_TABLE or names>functions:raise InvalidPE("export count")
        result=set()
        for i in range(names):
            name=self.name(struct.unpack("<I",self.at(nptr+i*4,4))[0])
            ordinal=struct.unpack("<H",self.at(ords+i*2,2))[0]
            if ordinal>=functions:raise InvalidPE("ordinal")
            target=struct.unpack("<I",self.at(addr+ordinal*4,4))[0]
            if not target:continue
            # Forwarded exports are not proof that this loader supplies the ABI.
            if r<=target<r+n:continue
            self.rva(target)
            result.add(name)
        return result

def inspect_file(path,callback):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):raise InvalidPE("file")
        return callback(PE(f))

def preflight(folder):
    """Allowlisted booleans only. No path, binary bytes, or game identifiers exported."""
    folder=Path(folder)
    result={"loader_import":"unknown","loader_exports":"unknown","dispatch_verified":False,"imported_symbols":[],"exported_symbols":[]}
    try:
        regular,delay=inspect_file(folder/"witcher3.exe",lambda p:(p.imported_libraries(),p.imported_libraries(True)))
        result["loader_import"]="direct" if LOADER in regular else "delay" if LOADER in delay else "not_in_import_table"
    except (OSError,ValueError,struct.error):pass
    try:
        symbols=inspect_file(folder/"witcher3.exe",lambda p:p.loader_symbols()|p.loader_symbols(True))
        result["imported_symbols"]=sorted(symbols)
    except (OSError,ValueError,struct.error):pass
    try:
        exports=inspect_file(folder/LOADER,lambda p:p.named_exports())
        result["loader_exports"]="complete" if EXPORTS<=exports else "incomplete"
        result["exported_symbols"]=sorted(EXPORTS&exports)
    except FileNotFoundError:result["loader_exports"]="missing"
    except (OSError,ValueError,struct.error):pass
    return result
