"""REDengine resource directory discovery (no payload extraction).

POTATO70 v3 and v5 index layout based on public WolvenKit-7/w3edit format
documentation. Reject unknown layouts and disclose partial coverage. Only fixed
archive labels, resource-type counts and naming hints leave the device.
"""
import json,os,re,stat,struct,time
from pathlib import Path
from adapter_discovery import inspect_witcher
WORLDS=("bob","island_of_mist","kaer_morhen","novigrad","prolog_village","prolog_village_winter","skellige","the_spiral","world","wyzima_castle")
BUNDLES=tuple(sorted({"blob","bob","buffers","bumpers","dlc0","ep1","movies","r4gui","r4items","startup","xml"}|{"world_"+w+"_"+phase for w in WORLDS for phase in ("runtime","startup")}))
SCOPES={"base":"content/content0","ep1":"dlc/ep1/content","bob":"dlc/bob/content"}
# Prioritize material-containing archives over video and raw buffers.
ORDER=tuple(x for x in ("blob","startup","r4items","bob","ep1","dlc0","xml") if x in BUNDLES)+tuple(x for x in BUNDLES if x.startswith("world_"))+("r4gui","buffers","bumpers","movies")
CACHE={"textures":"texture.cache","shader_dx12":"shaderdx12_0.cache","shader_cut_dx12":"shaderDx12_0.cachecutted","static_shader_dx12":"staticshaderDx12_0.cache","pso_dx12":"psodx12.cache","dependencies":"dep.cache"}
FILES={"engine_ini":"bin/config/base/engine.ini","render_ini":"bin/config/base/rendering.ini","render_platform":"bin/config/platform/pc/rendering.ini","graphics_xml":"bin/config/r4game/user_config_matrix/pc/graphicsdx12.xml","render_xml":"bin/config/r4game/user_config_matrix/pc/rendering.xml","hud_xml":"bin/config/r4game/user_config_matrix/pc/hud.xml","camera_script":"content/content0/scripts/engine/CCameraComponent.ws","environment_script":"content/content0/scripts/engine/CEnvironmentDefinition.ws","environment_area_script":"content/content0/scripts/engine/CAreaEnvironmentComponent.ws","profiler_script":"content/content0/scripts/game/profiler.ws"}
TYPES={"w2mi":"material_instance","w2mg":"material_graph","w2mesh":"mesh","xbm":"texture","w2cube":"cubemap","w2texarray":"texture_array","w2ent":"entity","w2rig":"rig","w2anims":"animation","w2anim":"animation","redcloth":"cloth","w2fur":"hair_fur","w2ter":"terrain","w2w":"world","w2l":"level","w2env":"environment","env":"environment","w2em":"environment","w2p":"particle","w2effect":"effect","w2light":"light","w2f":"foliage","redswf":"ui","gfx":"ui","dds":"texture","hlsl":"shader_source","fx":"shader_source","hlsli":"shader_source","buffer":"buffer"}
HINTS={
"albedo_diffuse":("albedo","diffuse","basecolor","base_color","basecolour","base_colour"),
"normals":("normal","normals","normalmap","normal_map"),
"roughness_gloss":("roughness","gloss","smoothness","rough"),
"metal_specular":("metallic","metalness","specular","specularity","spec"),
"ambient_occlusion":("occlusion","ssao","hbao","ambientocclusion","ambient_occlusion","ao"),
"emissive":("emissive","emission","selfillumination"),
"opacity_transparency":("opacity","alpha","transparent","transparency","translucent","translucency","reactive"),
"height_displacement":("heightmap","height_map","displacement","parallax"),
"skin_subsurface":("skin","subsurface","sss"),
"hair_fur":("hair","fur","hairworks"),
"water":("water","ocean","river","foam"),
"vegetation":("vegetation","grass","foliage","leaves","tree"),
"lighting":("lighting","lightprobe","light_probe","lightmap","light_map","irradiance","radiance","illumination"),
"reflection":("reflection","reflections","cubemap","ssr"),
"shadows":("shadow","shadows","shadowmap","shadow_map"),
"fog_clouds":("fog","cloud","clouds","volumetric"),
"depth":("depth","zbuffer","z_buffer"),
"motion":("motionvector","motionvectors","motion_vector","velocity"),
"gbuffer":("gbuffer","g_buffer","deferred"),
"exposure_hdr":("exposure","hdr","tonemap","tone_mapping"),
"postprocess":("postprocess","post_process","bloom","dof","motionblur","motion_blur"),
"camera":("camera","projection","jitter"),
"frame_generation":("framegeneration","frame_generation","interpolation"),
"raytracing":("raytracing","ray_tracing","rtgi","rtao","raytrace","ray_traced"),
"upscaling":("fsr","xess","dlss","upscaling","upsampling"),
"ui":("hud","interface","ui"),
}
# Naming hints only; a substring does not identify a live buffer or channel.
PATTERNS={k:re.compile(rb"(?:^|[^a-z0-9])(?:"+b"|".join(re.escape(x.encode()) for x in v)+rb")(?:$|[^a-z0-9])") for k,v in HINTS.items()}
# One compiled matcher for fast archive indexing; group labels are deduplicated.
# Short texture suffixes remain explicitly labelled naming conventions.
TOKEN_LABELS={}
for label,words in HINTS.items():
    for word in words:TOKEN_LABELS.setdefault(word.encode(),set()).add(label)
TOKEN_PATTERN=re.compile(rb"(?<![a-z0-9])(?:"+b"|".join(re.escape(x) for x in sorted(TOKEN_LABELS,key=lambda x:(-len(x),x)))+rb")(?![a-z0-9])")
TEXTURE_SUFFIX={b"_n":"texture_suffix_n",b"_d":"texture_suffix_d",b"_s":"texture_suffix_s",b"_a":"texture_suffix_a",b"_r":"texture_suffix_r",b"_m":"texture_suffix_m"}
BUDGET=160*1024*1024
MAX_PER=64*1024*1024
MAX_CONFIG=128*1024
def require(ok):
    if not ok:raise ValueError("invalid material inventory")
def empty(status="unavailable"):
    return {"status":status,"archives":[],"caches":[],"declarations":[],"index_bytes_read":0}
def safe(root,rel):
    p=root/rel
    try:
        if p.resolve()!=p or not p.is_file():return None
        return p
    except (OSError,RuntimeError):return None
def open_regular(p):
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    f=os.fdopen(fd,"rb")
    try:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):raise ValueError("not regular")
        return f
    except BaseException:f.close();raise
def classify(name,types,hints):
    name=name.lower()
    # Cooked buffers can append .N.buffer. Keep buffer separate from material.
    ext=name.rsplit(b".",1)[-1].decode("ascii","ignore") if b"." in name else ""
    kind=TYPES.get(ext,"other");types[kind]=types.get(kind,0)+1
    # Only relevant resource types or paths with known extensions; don't
    # classify unrelated quest/audio/text filenames as render semantics.
    if kind!="other":
        found=set()
        for match in TOKEN_PATTERN.finditer(name):found.update(TOKEN_LABELS[match.group(0)])
        if kind=="texture":
            stem=name.rsplit(b".",1)[0]
            key=TEXTURE_SUFFIX.get(stem[-2:])
            if key:found.add(key)
        for key in found:hints[key]=hints.get(key,0)+1
def index(p,remaining,deadline):
    result={"format":None,"status":"unavailable","entries_total":None,"entries_read":0,"types":{},"hints":{}}
    used=0
    try:
        with open_regular(p) as f:
            before=os.fstat(f.fileno());size=before.st_size
            header=f.read(32)
            if len(header)!=32 or header[:8]!=b"POTATO70":
                result["status"]="unsupported";return result,used
            version=struct.unpack_from("<H",header,20)[0]
            if version not in (3,5):
                result["status"]="unsupported";return result,used
            stride=320 if version==3 else 304
            toc=struct.unpack_from("<I",header,16)[0]
            if toc%stride or toc+32>size or toc//stride>2_000_000:raise ValueError("index bounds")
            if version==5 and struct.unpack_from("<I",header,22)[0]!=toc+32:raise ValueError("header offset")
            result["format"]=version;result["entries_total"]=toc//stride
            n=min(toc//stride,min(MAX_PER,remaining)//stride)
            # Read a deterministic prefix when budgets are exhausted, not a
            # statistically representative sample. Expose exact coverage.
            for start in range(0,n,512):
                if time.monotonic()>=deadline:break
                count=min(512,n-start);raw=f.read(count*stride);used+=len(raw)
                if len(raw)!=count*stride:raise ValueError("truncated")
                for i in range(count):
                    row=raw[i*stride:(i+1)*stride]
                    name,sep,_=row[:256].partition(b"\0")
                    if not sep or not name:raise ValueError("name")
                    if version==5:
                        offset,_,packed=struct.unpack_from("<QII",row,272)
                    else:
                        packed,offset=struct.unpack_from("<II",row,280)
                    if offset<toc+32 or offset+packed>size:raise ValueError("range")
                    classify(name,result["types"],result["hints"])
                    result["entries_read"]+=1
            after=os.fstat(f.fileno())
            if (before.st_size,before.st_mtime_ns,before.st_ino)!=(after.st_size,after.st_mtime_ns,after.st_ino):raise ValueError("changed")
            result["status"]="complete" if result["entries_read"]==result["entries_total"] else "partial"
    except (OSError,ValueError,struct.error):
        result={"format":None,"status":"invalid","entries_total":None,"entries_read":0,"types":{},"hints":{}}
    return result,used
def declarations(root):
    out=[]
    for label,rel in FILES.items():
        p=safe(root,rel)
        if p is None:continue
        row={"file":label,"status":"unavailable","hints":[]}
        try:
            with open_regular(p) as f:raw=f.read(MAX_CONFIG+1)
            if len(raw)<=MAX_CONFIG and b"\0" not in raw:
                # Match source/config tokens locally; no values or raw text
                # transferred. These are clues, not callable API signatures.
                text=re.sub(rb"([a-z0-9])([A-Z])",rb"\1_\2",raw).lower()
                row={"file":label,"status":"read","hints":sorted(k for k,pat in PATTERNS.items() if pat.search(text))}
        except (OSError,ValueError):pass
        out.append(row)
    return sorted(out,key=lambda r:r["file"])
def scan(home,seconds=12):
    result=empty()
    info=inspect_witcher(home,include_paths=True)
    targets=[t for t in info.get("targets",[]) if t.get("mode")=="DX12"]
    if info.get("state")!="found" or len(targets)!=1:return result
    root=Path(targets[0]["folder"]).parent.parent
    result["status"]="observed";deadline=time.monotonic()+seconds
    for scope,rel in SCOPES.items():
        for key,name in CACHE.items():
            if safe(root,rel+"/"+name):result["caches"].append(scope+":"+key)
        for name in ORDER:
            p=safe(root,rel+"/bundles/"+name+".bundle")
            if p is None:continue
            if time.monotonic()>=deadline or result["index_bytes_read"]>=BUDGET:
                row={"format":None,"status":"budget","entries_total":None,"entries_read":0,"types":{},"hints":{}}
            else:
                row,used=index(p,BUDGET-result["index_bytes_read"],deadline);result["index_bytes_read"]+=used
            result["archives"].append({"archive":scope+":"+name,**row})
    result["archives"].sort(key=lambda r:r["archive"])
    result["caches"].sort();result["declarations"]=declarations(root)
    return canonical(result)
def canonical(d):
    require(type(d) is dict and set(d)==set(empty()) and d["status"] in ("observed","unavailable","timeout"))
    def integer(v,lo,hi):require(type(v) is int and lo<=v<=hi)
    integer(d["index_bytes_read"],0,BUDGET)
    require(type(d["archives"]) is list and len(d["archives"])<=len(SCOPES)*len(BUNDLES))
    allowed={s+":"+b for s in SCOPES for b in BUNDLES};names=[]
    for r in d["archives"]:
        require(type(r) is dict and set(r)=={"archive","format","status","entries_total","entries_read","types","hints"} and r["archive"] in allowed)
        names.append(r["archive"])
        require(r["status"] in ("complete","partial","budget","invalid","unsupported","unavailable"))
        integer(r["entries_read"],0,2_000_000)
        if r["status"] in ("complete","partial"):
            require(type(r["format"]) is int and r["format"] in (3,5))
            integer(r["entries_total"],r["entries_read"],2_000_000)
            require((r["entries_read"]==r["entries_total"])==(r["status"]=="complete"))
        else:require(r["format"] is None and r["entries_total"] is None and r["entries_read"]==0)
        for k,keys in (("types",set(TYPES.values())|{"other"}),("hints",set(HINTS)|set(TEXTURE_SUFFIX.values()))):
            require(type(r[k]) is dict and set(r[k])<=set(keys))
            for n in r[k].values():integer(n,1,r["entries_read"])
        require(sum(r["types"].values())==r["entries_read"])
    require(names==sorted(set(names)))
    def enums(v,allowed):require(type(v) is list and all(type(x) is str and x in allowed for x in v) and v==sorted(set(v)))
    enums(d["caches"],{s+":"+k for s in SCOPES for k in CACHE})
    names=[];require(type(d["declarations"]) is list and len(d["declarations"])<=len(FILES))
    for r in d["declarations"]:
        require(type(r) is dict and set(r)=={"file","status","hints"} and r["file"] in FILES and r["status"] in ("read","unavailable"))
        names.append(r["file"]);enums(r["hints"],HINTS)
        if r["status"]!="read":require(not r["hints"])
    require(names==sorted(set(names)))
    if d["status"]!="observed":require(d==empty(d["status"]))
    return d
if __name__=="__main__":
    try:
        if os.geteuid()==0:raise ValueError("wrong user")
        os.nice(10)
        print(json.dumps(scan(Path.home()),allow_nan=False,separators=(",",":")))
    except (OSError,ValueError,TypeError,KeyError):print(json.dumps(empty()))
