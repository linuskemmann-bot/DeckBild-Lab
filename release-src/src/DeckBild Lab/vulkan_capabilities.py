"""Independent physical-device capability query. No logical device or submission.

Run as Steam's non-root user in an isolated bounded subprocess. No arbitrary
driver names, identifiers, paths, or unsupported capabilities in the receipt.
"""
import ctypes as C,json,os
EXTENSIONS=frozenset(("VK_KHR_performance_query","VK_EXT_memory_budget","VK_EXT_memory_priority","VK_EXT_calibrated_timestamps","VK_KHR_calibrated_timestamps","VK_KHR_pipeline_executable_properties","VK_KHR_shader_float16_int8","VK_KHR_8bit_storage","VK_KHR_16bit_storage","VK_KHR_shader_integer_dot_product","VK_KHR_cooperative_matrix","VK_NV_cooperative_matrix","VK_KHR_synchronization2","VK_KHR_timeline_semaphore","VK_EXT_host_query_reset","VK_KHR_dynamic_rendering","VK_KHR_present_wait","VK_KHR_present_id","VK_EXT_present_timing","VK_GOOGLE_display_timing","VK_EXT_device_fault","VK_KHR_fragment_shading_rate","VK_EXT_mesh_shader","VK_KHR_ray_query","VK_KHR_acceleration_structure","VK_KHR_ray_tracing_pipeline","VK_EXT_descriptor_buffer","VK_EXT_subgroup_size_control","VK_KHR_shader_subgroup_extended_types","VK_KHR_external_memory_fd","VK_KHR_external_semaphore_fd","VK_EXT_image_drm_format_modifier"))
class App(C.Structure):
    _fields_=[("sType",C.c_uint32),("pNext",C.c_void_p),("pApplicationName",C.c_char_p),("applicationVersion",C.c_uint32),("pEngineName",C.c_char_p),("engineVersion",C.c_uint32),("apiVersion",C.c_uint32)]
class Instance(C.Structure):
    _fields_=[("sType",C.c_uint32),("pNext",C.c_void_p),("flags",C.c_uint32),("pApplicationInfo",C.POINTER(App)),("enabledLayerCount",C.c_uint32),("ppEnabledLayerNames",C.c_void_p),("enabledExtensionCount",C.c_uint32),("ppEnabledExtensionNames",C.c_void_p)]
class Extension(C.Structure):
    _fields_=[("name",C.c_char*256),("version",C.c_uint32)]
class Queue(C.Structure):
    _fields_=[("flags",C.c_uint32),("count",C.c_uint32),("timestampBits",C.c_uint32),("granularity",C.c_uint32*3)]
def empty():
    return {"status":"unavailable","api_version":None,"extensions":[],"queues":[]}
def query():
    # The helper is deliberately incapable of running with root privileges.
    if os.geteuid()==0:return empty()
    v=C.CDLL("libvulkan.so.1")
    def fn(name,result,*args):
        f=getattr(v,name);f.restype=result;f.argtypes=args;return f
    u=C.c_uint32;ptr=C.c_void_p;up=C.POINTER(u);pp=C.POINTER(ptr)
    create=fn("vkCreateInstance",C.c_int,C.POINTER(Instance),ptr,pp)
    destroy=fn("vkDestroyInstance",None,ptr,ptr)
    enumerate_=fn("vkEnumeratePhysicalDevices",C.c_int,ptr,up,pp)
    props=fn("vkGetPhysicalDeviceProperties",None,ptr,ptr)
    exts=fn("vkEnumerateDeviceExtensionProperties",C.c_int,ptr,C.c_char_p,up,C.POINTER(Extension))
    queues=fn("vkGetPhysicalDeviceQueueFamilyProperties",None,ptr,up,C.POINTER(Queue))
    app=App(0,None,b"DeckBild Lab capability query",0,None,0,1<<22)
    ci=Instance(1,None,0,C.pointer(app),0,None,0,None)
    instance=ptr()
    if create(C.byref(ci),None,C.byref(instance))!=0:return empty()
    try:
        count=u()
        if enumerate_(instance,C.byref(count),None)!=0 or not 1<=count.value<=16:return empty()
        devs=(ptr*count.value)();cap=count.value
        if enumerate_(instance,C.byref(count),devs)!=0 or count.value>cap:return empty()
        candidates=[]
        for dev in devs[:count.value]:
            # VkPhysicalDeviceProperties starts with apiVersion, driverVersion,
            # vendorID, deviceID, deviceType. Aligned oversized storage for the
            # fixed core Vulkan 1.0 struct; no private fields are exported.
            raw=(C.c_uint64*512)();props(dev,C.byref(raw))
            header=C.cast(raw,up)
            if header[2]==0x1002:candidates.append((dev,int(header[0])))
        if len(candidates)!=1:
            return {**empty(),"status":"ambiguous" if candidates else "unavailable"}
        dev,api=candidates[0];count=u()
        if exts(dev,None,C.byref(count),None)!=0 or count.value>2048:return empty()
        cap=count.value;rows=(Extension*cap)()
        if exts(dev,None,C.byref(count),rows)!=0 or count.value>cap:return empty()
        names={r.name.decode("ascii","ignore") for r in rows[:count.value]}
        n=u();queues(dev,C.byref(n),None)
        if not 1<=n.value<=64:return empty()
        cap=n.value;qs=(Queue*cap)();queues(dev,C.byref(n),qs)
        if n.value>cap:return empty()
        result={"status":"observed","api_version":[(api>>22)&127,(api>>12)&1023,api&4095],"extensions":sorted(names&EXTENSIONS),"queues":[{"graphics":bool(q.flags&1),"compute":bool(q.flags&2),"transfer":bool(q.flags&4),"count":int(q.count),"timestamp_bits":int(q.timestampBits)} for q in qs[:n.value]]}
        return canonical(result)
    finally:destroy(instance,None)
def canonical(d):
    def req(ok):
        if not ok:raise ValueError("invalid Vulkan capability report")
    req(type(d) is dict and set(d)==set(empty()) and d["status"] in ("unavailable","ambiguous","observed"))
    if d["status"]!="observed":
        req(d["api_version"] is None and d["extensions"]==[] and d["queues"]==[]);return d
    a=d["api_version"];req(type(a) is list and len(a)==3 and all(type(x) is int and 0<=x<=n for x,n in zip(a,(127,1023,4095))) and a[0]>=1)
    e=d["extensions"];req(type(e) is list and all(type(x) is str and x in EXTENSIONS for x in e) and e==sorted(set(e)))
    q=d["queues"];req(type(q) is list and 1<=len(q)<=64)
    for r in q:
        req(type(r) is dict and set(r)=={"graphics","compute","transfer","count","timestamp_bits"})
        req(all(type(r[k]) is bool for k in ("graphics","compute","transfer")) and type(r["count"]) is int and 1<=r["count"]<=1024 and type(r["timestamp_bits"]) is int and 0<=r["timestamp_bits"]<=64)
    return d
if __name__=="__main__":
    try:print(json.dumps(query(),allow_nan=False))
    except (OSError,ValueError,TypeError,AttributeError):print(json.dumps(empty()))
