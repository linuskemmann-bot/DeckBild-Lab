"""Strict semantic metadata and GPU histogram evidence, pinned public SL role IDs.
Synthetic fixture and observed runtime provenance must remain separate.
"""
import json,math
ROLES=["Depth","MotionVectors","HUDLessColor","ScalingInputColor","ScalingOutputColor","Normals","Roughness","Albedo","SpecularAlbedo","IndirectAlbedo","SpecularMotionVectors","DisocclusionMask","Emissive","Exposure","NormalRoughness","DiffuseHitNoisy","DiffuseHitDenoised","SpecularHitNoisy","SpecularHitDenoised","ShadowNoisy","ShadowDenoised","AmbientOcclusionNoisy","AmbientOcclusionDenoised","UIColorAndAlpha","ShadowHint","ReflectionHint","ParticleHint","TransparencyHint","AnimatedTextureHint","BiasCurrentColorHint","RaytracingDistance","ReflectionMotionVectors","Position","InvalidDepthMotionHint","Alpha","OpaqueColor","ReactiveMaskHint","TransparencyAndCompositionMaskHint","ReflectedAlbedo","ColorBeforeParticles","ColorBeforeTransparency","ColorBeforeFog","SpecularHitDistance","SpecularRayDirectionHitDistance","SpecularRayDirection","DiffuseHitDistance","DiffuseRayDirectionHitDistance","DiffuseRayDirection","HiResDepth","LinearDepth","BidirectionalDistortionField","TransparencyLayer","TransparencyLayerOpacity","Backbuffer","NoWarpMask","ColorAfterParticles","ColorAfterTransparency","ColorAfterFog","ScreenSpaceSubsurfaceScatteringGuide","ColorBeforeScreenSpaceSubsurfaceScattering","ColorAfterScreenSpaceSubsurfaceScattering","ScreenSpaceRefractionGuide","ColorBeforeScreenSpaceRefraction","ColorAfterScreenSpaceRefraction","DepthOfFieldGuide","ColorBeforeDepthOfField","ColorAfterDepthOfField","ScalingOutputAlpha","ResponsivityMask","UIAlpha","UpliftInputColor","UpliftOutputColor","UpliftControlMask"]
def req(ok):
    if not ok:raise ValueError("invalid semantic evidence")
def uint(v,hi,lo=0):
    req(type(v) is int and lo<=v<=hi);return v
def pair(v,hi,lo=0):
    req(type(v) is list and len(v)==2);return [uint(x,hi,lo) for x in v]
def dims(v):
    a=pair(v,16384);req(bool(a[0])==bool(a[1]));return a
def tags(p,source="native_streamline"):
    req(source in ("native_streamline","synthetic_sdk_fixture"))
    req(type(p) is dict and set(p)=={"schema","source","command_buffer_present","rejected","rows"} and p["schema"]=="semantic-tag-batch-v1" and p["source"]==source)
    req(type(p["command_buffer_present"]) is bool);uint(p["rejected"],2**32-1)
    rows=p["rows"];req(type(rows) is list and len(rows)<=128)
    for r in rows:
        req(type(r) is dict and set(r)=={"role","lifecycle","size","format","state","extent","present","removed"})
        uint(r["role"],len(ROLES)-1);uint(r["lifecycle"],2)
        w,h=dims(r["size"]);uint(r["format"],2**32-1);uint(r["state"],2**32-1)
        e=r["extent"];req(type(e) is list and len(e)==4)
        top,left=[uint(x,16384) for x in e[:2]];ew,eh=dims(e[2:])
        req(top+eh<=16384 and left+ew<=16384 and (ew or not(top or left)))
        req(type(r["present"]) is bool and type(r["removed"]) is bool and r["present"]!=r["removed"])
        if r["removed"]:req(not any((w,h,r["format"],r["state"])))
        elif w and ew:req(left+ew<=w and top+eh<=h)
    return p
def hist(p,source="native_gpu"):
    req(source in ("native_gpu","synthetic_warp"))
    req(type(p) is dict and set(p)=={"schema","source","role","channels","encoding","size","grid","counters"} and p["schema"]=="semantic-channel-histogram-v1" and p["source"]==source)
    uint(p["role"],len(ROLES)-1);channels=uint(p["channels"],4,1);uint(p["encoding"],2)
    pair(p["size"],16384,1);gx,gy=pair(p["grid"],64,1)
    c=p["counters"];req(type(c) is list and len(c)==69)
    for n in c:uint(n,gx*gy)
    req(c[0]==gx*gy)
    for i in range(4):
        req(sum(c[5+i*16:5+(i+1)*16])==c[1+i])
        if i>=channels:req(c[1+i]==0)
    return p
def summarize_tags(rows,source="native_streamline"):
    req(type(rows) is list and len(rows)<=64)
    by={}
    for b in rows:
        tags(b,source)
        for r in b["rows"]:
            key=ROLES[r["role"]]
            v=by.setdefault(key,{"present_samples":0,"removed_samples":0,"dimensions":[],"formats":[],"lifecycles":[]})
            if r["removed"]:v["removed_samples"]+=1;continue
            v["present_samples"]+=1
            if r["size"]!=[0,0] and r["size"] not in v["dimensions"]:v["dimensions"].append(r["size"])
            if r["format"] not in v["formats"]:v["formats"].append(r["format"])
            if r["lifecycle"] not in v["lifecycles"]:v["lifecycles"].append(r["lifecycle"])
    return {"source":source,"batches":len(rows),"roles":by,"raw_buffer_captured":False,"gpu_contents_verified":False}
def constants(p,source="native_streamline"):
    req(source in ("native_streamline","synthetic_sdk_fixture"))
    req(type(p) is dict and set(p)=={"schema","source","version","near","far","fov","aspect","invalid_motion","depth_separation","jitter","motion_scale","pinhole","matrices","flags"} and p["schema"]=="semantic-constants-v1" and p["source"]==source)
    uint(p["version"],2,1)
    def scalar(v,lo,hi):
        req(v is None or type(v) in (int,float) and math.isfinite(v) and lo<=v<=hi)
    for k,lo,hi in (("near",-1e9,1e9),("far",-1e9,1e9),("fov",0,3.141593),("aspect",.01,100),("invalid_motion",-1e9,1e9),("depth_separation",0,1e9)):
        scalar(p[k],lo,hi)
    if p["version"]==1:req(p["depth_separation"] is None)
    for k,bound in (("jitter",16),("motion_scale",16384),("pinhole",1e6)):
        v=p[k];req(type(v) is list and len(v)==2)
        for x in v:scalar(x,-bound,bound)
    m=p["matrices"];req(type(m) is list and len(m)==5)
    for a in m:
        if a is None:continue
        req(type(a) is list and len(a)==16)
        for x in a:req(x is not None);scalar(x,-1e9,1e9)
    f=p["flags"];req(type(f) is list and len(f)==7)
    for x in f:uint(x,2)
    return p
def interval(p,source="native_streamline"):
    req(source in ("native_streamline","synthetic_sdk_fixture"))
    req(type(p) is dict and set(p)=={"schema","source","successful_calls","rejected_tags","contention_drops","camera_samples","camera","roles"} and p["schema"]=="semantic-tag-interval-v1" and p["source"]==source)
    calls=uint(p["successful_calls"],2**32-1);uint(p["rejected_tags"],2**32-1)
    req(p["contention_drops"] is None) # not counted, never falsely claim zero
    n=uint(p["camera_samples"],2**32-1)
    req(bool(n)==(p["camera"] is not None))
    if n:constants(p["camera"],source)
    rows=p["roles"];req(type(rows) is list and len(rows)<=len(ROLES))
    previous=-1;total=0
    for r in rows:
        req(type(r) is dict and set(r)=={"role","present_tags","removed_tags","last"})
        role=uint(r["role"],len(ROLES)-1);req(role>previous);previous=role
        a=uint(r["present_tags"],2**32-1);b=uint(r["removed_tags"],2**32-1);req(a+b>0)
        total+=a+b
        req(bool(a)==(r["last"] is not None))
        if a:
            tags({"schema":"semantic-tag-batch-v1","source":source,"command_buffer_present":False,"rejected":0,"rows":[r["last"]]},source)
            req(r["last"]["role"]==role and r["last"]["present"])
    req(total<=calls*128)
    return p
def read_fixture(log,kind):
    req(type(log) is str and len(log)<=256*1024)
    if kind=="tags":
        prefix="SEMANTIC_RECEIPT ";fn=lambda v:tags(v,"synthetic_sdk_fixture")
    elif kind=="hist":
        prefix="SEMANTIC_GPU ";fn=lambda v:hist(v,"synthetic_warp")
    elif kind=="constants":
        prefix="SEMANTIC_CONSTANTS ";fn=lambda v:constants(v,"synthetic_sdk_fixture")
    elif kind=="interval":
        prefix="SEMANTIC_INTERVAL ";fn=lambda v:interval(v,"synthetic_sdk_fixture")
    else:raise ValueError("unknown fixture")
    return [fn(json.loads(line[len(prefix):])) for line in log.splitlines() if line.startswith(prefix)]
