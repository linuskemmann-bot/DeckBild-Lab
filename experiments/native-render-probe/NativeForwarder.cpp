// Research-only transparent native FFX loader forwarder. Do not deploy in game.
// No DllMain work, hooks, descriptor changes, provider overrides, or GPU commands.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <cstdio>
#include <cmath>
#include <atomic>
#include "ffx_upscale.h"
#ifdef DECKBILD_NATIVE_SESSION_LOG
#include "SessionReceipt.h"
#endif
namespace {
struct Functions {
 PfnFfxCreateContext create=nullptr;
 PfnFfxDestroyContext destroy=nullptr;
 PfnFfxConfigure configure=nullptr;
 PfnFfxQuery query=nullptr;
 PfnFfxDispatch dispatch=nullptr;
};
INIT_ONCE once=INIT_ONCE_STATIC_INIT;
Functions original{};
HMODULE originalModule=nullptr;
bool ready=false;
#ifdef DECKBILD_NATIVE_SESSION_LOG
deckbild::native_probe::SessionReceipt sessionReceipt;
#endif
#ifdef DECKBILD_NATIVE_FIXTURE_LOG
// CI fixture only. No path is accepted from a dispatch descriptor.
// A single newly-created local file, bounded to 64 fixed records.
HANDLE receipt=INVALID_HANDLE_VALUE;
SRWLOCK receiptLock=SRWLOCK_INIT;
unsigned receiptCount=0;
void initReceipt() noexcept {
 wchar_t path[32768]{};
 DWORD n=GetEnvironmentVariableW(L"DECKBILD_NATIVE_FIXTURE_RECEIPT",path,32768);
 if(!n||n>=32768)return;
 receipt=CreateFileW(path,GENERIC_WRITE,FILE_SHARE_READ,nullptr,CREATE_NEW,
                     FILE_ATTRIBUTE_NORMAL|FILE_FLAG_OPEN_REPARSE_POINT,nullptr);
}
void logDispatch(const ffxDispatchDescHeader* h,ffxReturnCode_t rc) noexcept {
 if(receipt==INVALID_HANDLE_VALUE||rc!=FFX_API_RETURN_OK||!h||
    h->type!=FFX_API_DISPATCH_DESC_TYPE_UPSCALE)return;
 // Only the SDK fixture ABI is qualified. Do not dereference resource handles.
 const auto& d=*reinterpret_cast<const ffxDispatchDescUpscale*>(h);
 const auto& z=d.depth.description;const auto& m=d.motionVectors.description;
 if(!d.depth.resource||!d.motionVectors.resource||!d.commandList||
    !z.width||!z.height||!m.width||!m.height||
    z.width>16384||z.height>16384||m.width>16384||m.height>16384||
    !std::isfinite(d.motionVectorScale.x)||!std::isfinite(d.motionVectorScale.y))return;
 char line[768]{};
 int n=std::snprintf(line,sizeof(line),
  "{\"schema\":\"native-forwarder-fixture-v1\",\"source\":\"synthetic_warp\",\"depth_size\":[%u,%u],\"motion_size\":[%u,%u],\"depth_format\":%u,\"motion_format\":%u,\"depth_state\":%u,\"motion_state\":%u,\"motion_scale\":[%.9g,%.9g],\"provider_rc\":0}\n",
  z.width,z.height,m.width,m.height,z.format,m.format,d.depth.state,d.motionVectors.state,
  double(d.motionVectorScale.x),double(d.motionVectorScale.y));
 if(n<=0||n>=int(sizeof(line)))return;
 AcquireSRWLockExclusive(&receiptLock);
 if(receiptCount<64){
  DWORD written=0;
  if(WriteFile(receipt,line,DWORD(n),&written,nullptr)&&written==DWORD(n))++receiptCount;
  else receiptCount=64;
 }
 ReleaseSRWLockExclusive(&receiptLock);
}
#endif
BOOL CALLBACK initialize(PINIT_ONCE,PVOID,PVOID*) noexcept {
 HMODULE self=nullptr;
 if(!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS|GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                       reinterpret_cast<LPCWSTR>(&initialize),&self))return TRUE;
 wchar_t path[32768]{};
 DWORD n=GetModuleFileNameW(self,path,32768);
 if(!n||n>=32768)return TRUE;
 while(n&&path[n-1]!=L'\\'&&path[n-1]!=L'/')--n;
 constexpr wchar_t sibling[]=L"DeckBildNativeOriginal.dll";
 if(!n||n+sizeof(sibling)/sizeof(wchar_t)>32768)return TRUE;
 for(size_t i=0;i<sizeof(sibling)/sizeof(wchar_t);++i)path[n+i]=sibling[i];
 // Exact absolute sibling. No cwd/PATH fallback and no provider selection.
 HMODULE mod=LoadLibraryExW(path,nullptr,LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR|LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
 if(!mod||mod==self)return TRUE;
 Functions f{};
 f.create=reinterpret_cast<PfnFfxCreateContext>(GetProcAddress(mod,"ffxCreateContext"));
 f.destroy=reinterpret_cast<PfnFfxDestroyContext>(GetProcAddress(mod,"ffxDestroyContext"));
 f.configure=reinterpret_cast<PfnFfxConfigure>(GetProcAddress(mod,"ffxConfigure"));
 f.query=reinterpret_cast<PfnFfxQuery>(GetProcAddress(mod,"ffxQuery"));
 f.dispatch=reinterpret_cast<PfnFfxDispatch>(GetProcAddress(mod,"ffxDispatch"));
 if(!f.create||!f.destroy||!f.configure||!f.query||!f.dispatch){FreeLibrary(mod);return TRUE;}
 // Process lifetime pin: never unload an original provider beneath a context.
 originalModule=mod;original=f;ready=true;
#ifdef DECKBILD_NATIVE_FIXTURE_LOG
 initReceipt();
#endif
#ifdef DECKBILD_NATIVE_SESSION_LOG
 sessionReceipt.initialize(self);
#endif
 return TRUE;
}
bool available() noexcept {return InitOnceExecuteOnce(&once,initialize,nullptr,nullptr)&&ready;}
}
extern "C" {
ffxReturnCode_t ffxCreateContext(ffxContext* c,ffxCreateContextDescHeader* d,const ffxAllocationCallbacks* a){
 return available()?original.create(c,d,a):FFX_API_RETURN_ERROR;
}
ffxReturnCode_t ffxDestroyContext(ffxContext* c,const ffxAllocationCallbacks* a){
 return available()?original.destroy(c,a):FFX_API_RETURN_ERROR;
}
ffxReturnCode_t ffxConfigure(ffxContext* c,const ffxConfigureDescHeader* d){
 return available()?original.configure(c,d):FFX_API_RETURN_ERROR;
}
ffxReturnCode_t ffxQuery(ffxContext* c,ffxQueryDescHeader* d){
 return available()?original.query(c,d):FFX_API_RETURN_ERROR;
}
ffxReturnCode_t ffxDispatch(ffxContext* c,const ffxDispatchDescHeader* d){
 if(!available())return FFX_API_RETURN_ERROR;
#ifdef DECKBILD_NATIVE_SESSION_LOG
 const bool prepared=sessionReceipt.prepare(d);
#endif
 const auto rc=original.dispatch(c,d);
#ifdef DECKBILD_NATIVE_FIXTURE_LOG
 logDispatch(d,rc);
#endif
#ifdef DECKBILD_NATIVE_SESSION_LOG
 sessionReceipt.complete(prepared,rc);
#endif
 return rc;
}
}
