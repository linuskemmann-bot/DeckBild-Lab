// Optional metadata-only ReShade add-on. No render commands or GPU readbacks.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <reshade.hpp>
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <cwchar>
#include <ctime>
#include <cstdint>
#include <cstring>
#include <mutex>
#include <array>
using namespace reshade::api;
static std::atomic<uint64_t> last_ms{0}, frame_id{0};
static std::atomic<uint32_t> depth_w{0},depth_h{0},depth_format{0};
static std::atomic<uint64_t> depth_seen{0};
static std::atomic<bool> depth_observed{false};
static wchar_t target[1024]={};
static uint32_t app=0;
struct Bucket{uint32_t w=0,h=0,fmt=0,usage=0,count=0;};
static std::array<Bucket,24> catalog{};
static std::mutex catalog_mutex;
static std::atomic<uint32_t> catalog_dropped{0};
static void on_resource(device*,const resource_desc& d,const subresource_data*,resource_usage,resource){
 if(d.type!=resource_type::texture_2d||d.texture.width<64||d.texture.height<64)return;
 uint32_t usage=static_cast<uint32_t>(d.usage)&static_cast<uint32_t>(resource_usage::render_target|resource_usage::depth_stencil|resource_usage::unordered_access);if(!usage)return;
 std::unique_lock<std::mutex> lock(catalog_mutex,std::try_to_lock);if(!lock.owns_lock()){++catalog_dropped;return;}
 for(auto& b:catalog){if(b.count&&b.w==d.texture.width&&b.h==d.texture.height&&b.fmt==static_cast<uint32_t>(d.texture.format)&&b.usage==usage){if(b.count<1000000000)++b.count;return;}}
 for(auto& b:catalog)if(!b.count){b={d.texture.width,d.texture.height,static_cast<uint32_t>(d.texture.format),usage,1};return;}
 ++catalog_dropped;
}
static bool bridge_path(HMODULE module,wchar_t (&path)[900]){
 // A managed installation carries its local bridge destination next to the add-on.
 // Legacy manual installs may still use the explicit environment assignment.
 wchar_t file[1024]={};DWORD len=GetModuleFileNameW(module,file,1024);
 if(!len||len>=1024)return false;
 wchar_t* slash=wcsrchr(file,L'\\');if(!slash)return false;
 if(wcscpy_s(slash+1,1024-(slash+1-file),L"DeckBildLabMetadata.bridge")!=0)return false;
 HANDLE f=CreateFileW(file,GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);
 if(f==INVALID_HANDLE_VALUE){
  DWORD error=GetLastError();if(error!=ERROR_FILE_NOT_FOUND&&error!=ERROR_PATH_NOT_FOUND)return false;
  DWORD n=GetEnvironmentVariableW(L"DECKBILD_LAB_BRIDGE",path,900);return n>=2&&n<900;
 }
 char bytes[4097];DWORD n=0;BOOL ok=ReadFile(f,bytes,sizeof(bytes),&n,nullptr);CloseHandle(f);
 if(!ok||n<2||n>4096||memchr(bytes,0,n))return false;
 int chars=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,bytes,(int)n,path,899);
 if(chars<2)return false;path[chars]=0;return true;
}
static bool setup(HMODULE module){
 wchar_t path[900]={};if(!bridge_path(module,path)||path[0]!=L'/')return false;
 for(const wchar_t* p=path;*p;++p)if(*p<32||*p==L'\\'||*p==L':'||*p==L'*'||*p==L'?'||*p==L'"'||*p==L'<'||*p==L'>'||*p==L'|')return false;
 // Only a user-configured absolute Wine Z: path with the expected basename.
 const wchar_t* name=wcsrchr(path,L'/');if(!name||wcscmp(name,L"/render-bridge.json")!=0||wcsstr(path,L"/../")||wcsstr(path,L"/./"))return false;
 if(swprintf_s(target,L"Z:%ls",path)<0)return false;
 for(wchar_t* p=target;*p;p++)if(*p==L'/')*p=L'\\';
 char id[32]={};DWORD m=GetEnvironmentVariableA("SteamAppId",id,32);
 if(m==0||m>=32)return false;
 char* end=nullptr;unsigned long v=strtoul(id,&end,10);if(!v||!end||*end||v==769)return false;app=static_cast<uint32_t>(v);return true;
}
static const char* api_name(device_api a){
 switch(a){case device_api::d3d11:return "d3d11";case device_api::d3d12:return "d3d12";case device_api::opengl:return "opengl";case device_api::vulkan:return "vulkan";default:return "unknown";}
}
static const char* encoding(color_space s){
 switch(s){case color_space::srgb:return "srgb";case color_space::scrgb:return "scrgb";case color_space::hdr10_pq:return "pq";case color_space::hdr10_hlg:return "hlg";default:return "unknown";}
}
static void on_effect(effect_runtime* rt){
 // Only query explicitly named semantic probe, never guess arbitrary texture roles.
 auto now=GetTickCount64();auto seen=depth_seen.load();if(now-seen<4000||!depth_seen.compare_exchange_strong(seen,now))return;
 depth_observed=false;depth_w=0;depth_h=0;depth_format=0;
 auto var=rt->find_texture_variable("DeckBildLabProbe.fx","DeckBildLabDepth");if(!var.handle)return;
 resource_view srv{},srgb{};rt->get_texture_binding(var,&srv,&srgb);if(!srv.handle)return;
 auto dev=rt->get_device();if(!dev)return;auto res=dev->get_resource_from_view(srv);if(!res.handle)return;
 auto desc=dev->get_resource_desc(res);if(desc.type!=resource_type::texture_2d||desc.texture.width<2||desc.texture.height<2)return;
 depth_w=desc.texture.width;depth_h=desc.texture.height;depth_format=static_cast<uint32_t>(desc.texture.format);depth_observed=true;
}
static void on_present(command_queue*,swapchain* sc,const rect*,const rect*,uint32_t,const rect*){
 auto seq=++frame_id;auto now=GetTickCount64(),previous=last_ms.load();if(now-previous<5000||!last_ms.compare_exchange_strong(previous,now))return;
 auto dev=sc->get_device();if(!dev)return;auto back=sc->get_current_back_buffer();if(!back.handle)return;
 auto desc=dev->get_resource_desc(back);if(desc.type!=resource_type::texture_2d&&desc.type!=resource_type::surface)return;
 auto cs=sc->get_color_space();bool depth=depth_observed.load()&&now-depth_seen.load()<10000;
 // Swapchain metadata, not internal render resolution, nor confirmed depth semantics.
 char out[6144];int n=snprintf(out,sizeof(out),"{\"schema\":1,\"app_id\":%u,\"unix\":%lld,\"frame_id\":%llu,\"producer\":\"reshade_metadata\",\"api\":\"%s\",\"color_encoding\":\"%s\",\"output_width\":%u,\"output_height\":%u,\"output_format_id\":%u,\"depth_candidate_bound\":%s,\"depth_candidate_width\":%u,\"depth_candidate_height\":%u,\"depth_candidate_format_id\":%u,\"buffers\":{\"color\":true},\"frame_kind\":\"unknown\"%s}",app,(long long)time(nullptr),(unsigned long long)seq,api_name(dev->get_api()),encoding(cs),desc.texture.width,desc.texture.height,(uint32_t)desc.texture.format,depth?"true":"false",depth?depth_w.load():0,depth?depth_h.load():0,depth?depth_format.load():0,cs==color_space::unknown?"":cs==color_space::srgb?",\"output_hdr_encoding\":false":",\"output_hdr_encoding\":true");
 if(n<=0||n>=sizeof(out))return;
 // Cumulative creation descriptors, no handles or inferred material/light roles.
 --n;int add=snprintf(out+n,sizeof(out)-n,",\"resource_catalog\":[");if(add<0||add>=sizeof(out)-n)return;n+=add;
 {std::unique_lock<std::mutex> lock(catalog_mutex,std::try_to_lock);if(lock.owns_lock()){bool comma=false;for(const auto& b:catalog){if(!b.count)continue;add=snprintf(out+n,sizeof(out)-n,"%s{\"width\":%u,\"height\":%u,\"format_id\":%u,\"usage_bits\":%u,\"created\":%u}",comma?",":"",b.w,b.h,b.fmt,b.usage,b.count);if(add<0||add>=sizeof(out)-n)return;n+=add;comma=true;}}}
 add=snprintf(out+n,sizeof(out)-n,"],\"resource_catalog_dropped\":%u}",catalog_dropped.load());if(add<0||add>=sizeof(out)-n)return;n+=add;
 // Small throttled local write. No network, no process-wide hook installation.
 wchar_t tmp[1100];if(swprintf_s(tmp,L"%ls.%lu.tmp",target,GetCurrentProcessId())<0)return;
 HANDLE f=CreateFileW(tmp,GENERIC_WRITE,0,nullptr,CREATE_ALWAYS,FILE_ATTRIBUTE_NORMAL,nullptr);if(f==INVALID_HANDLE_VALUE)return;
 DWORD wrote=0;BOOL ok=WriteFile(f,out,(DWORD)n,&wrote,nullptr);CloseHandle(f);
 if(ok&&wrote==(DWORD)n)MoveFileExW(tmp,target,MOVEFILE_REPLACE_EXISTING);DeleteFileW(tmp);
}
extern "C" __declspec(dllexport) const char* NAME="DeckBild Lab Metadata";
extern "C" __declspec(dllexport) const char* DESCRIPTION="Optional local metadata only; no image processing.";
BOOL APIENTRY DllMain(HMODULE module,DWORD reason,LPVOID){
 if(reason==DLL_PROCESS_ATTACH){
  if(!setup(module))return FALSE;
  if(!reshade::register_addon(module))return FALSE;
  reshade::register_event<reshade::addon_event::init_resource>(on_resource);
  reshade::register_event<reshade::addon_event::present>(on_present);
  reshade::register_event<reshade::addon_event::reshade_present>(on_effect);
 }else if(reason==DLL_PROCESS_DETACH){reshade::unregister_addon(module);}
 return TRUE;
}
