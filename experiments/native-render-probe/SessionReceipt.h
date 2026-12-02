// Research-only session-bound metadata producer. No GPU commands, resource
// dereferencing, injection or game-file installation. Opt-in marker is read
// asynchronously; the render thread only copies a small descriptor snapshot.
#pragma once
#include <windows.h>
#include <cstdio>
#include <cmath>
#include <cstring>
#include <atomic>
#include "ffx_upscale.h"
namespace deckbild::native_probe {
struct DispatchReceipt {
 unsigned dw,dh,mw,mh,df,mf,ds,ms;
 float sx,sy;
};
class SessionReceipt {
 wchar_t folder_[32768]{};
 bool ready_=false;
 std::atomic<ULONGLONG> next_{0};
 std::atomic<bool> pending_{false};
 DispatchReceipt sample_{};
 HANDLE output_=INVALID_HANDLE_VALUE;
 char active_[33]{};
 unsigned count_=0;
 static constexpr unsigned MaxSamples=64;
 static bool hex(char c) noexcept{return (c>='0'&&c<='9')||(c>='a'&&c<='f');}
 bool path(wchar_t* out,const wchar_t* name) noexcept {
  size_t n=wcslen(folder_),m=wcslen(name);
  if(n+m>=32768)return false;
  std::memcpy(out,folder_,n*sizeof(wchar_t));std::memcpy(out+n,name,(m+1)*sizeof(wchar_t));return true;
 }
 static bool regular(HANDLE f) noexcept {
  BY_HANDLE_FILE_INFORMATION i{};
  return f!=INVALID_HANDLE_VALUE&&GetFileType(f)==FILE_TYPE_DISK&&GetFileInformationByHandle(f,&i)&&
    !(i.dwFileAttributes&(FILE_ATTRIBUTE_REPARSE_POINT|FILE_ATTRIBUTE_DIRECTORY));
 }
 bool marker(char (&run)[33]) noexcept {
  wchar_t p[32768]{};if(!path(p,L".deckbild-native-session"))return false;
  HANDLE f=CreateFileW(p,GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,nullptr,
                      OPEN_EXISTING,FILE_FLAG_OPEN_REPARSE_POINT,nullptr);
  if(!regular(f)){if(f!=INVALID_HANDLE_VALUE)CloseHandle(f);return false;}
  char raw[34]{};DWORD n=0;
  bool ok=ReadFile(f,raw,sizeof(raw),&n,nullptr)&&n==33&&raw[32]=='\n';
  CloseHandle(f);
  if(!ok)return false;
  for(unsigned i=0;i<32;++i)if(!hex(raw[i]))return false;
  std::memcpy(run,raw,32);run[32]=0;return true;
 }
 void closeOutput() noexcept {
  if(output_!=INVALID_HANDLE_VALUE)CloseHandle(output_);
  output_=INVALID_HANDLE_VALUE;active_[0]=0;count_=0;
 }
 void write() noexcept {
  char run[33]{};
  if(!marker(run)){closeOutput();return;}
  if(std::strcmp(active_,run)!=0){
   closeOutput();
   wchar_t name[80]{};
   constexpr wchar_t prefix[]=L".deckbild-native-";
   constexpr size_t offset=sizeof(prefix)/sizeof(wchar_t)-1;
   std::memcpy(name,prefix,offset*sizeof(wchar_t));
   for(unsigned i=0;i<32;++i)name[offset+i]=wchar_t(run[i]);
   constexpr wchar_t suffix[]=L".jsonl";
   std::memcpy(name+offset+32,suffix,sizeof(suffix));
   wchar_t p[32768]{};if(!path(p,name))return;
   output_=CreateFileW(p,GENERIC_WRITE,FILE_SHARE_READ|FILE_SHARE_DELETE,nullptr,
                       CREATE_NEW,FILE_ATTRIBUTE_NORMAL|FILE_FLAG_OPEN_REPARSE_POINT,nullptr);
   if(!regular(output_)){closeOutput();return;}
   std::memcpy(active_,run,sizeof(active_));
   // First observation only arms this run; the next sample is necessarily later.
   return;
  }
  if(output_==INVALID_HANDLE_VALUE||count_>=MaxSamples)return;
  // Do not write after a stop or a new run replaced the marker.
  char current[33]{};if(!marker(current)||std::strcmp(current,run)!=0){closeOutput();return;}
  const auto s=sample_;
  char line[768]{};
  int n=std::snprintf(line,sizeof(line),
    "{\"schema\":\"native-dispatch-metadata-v1\",\"run_id\":\"%s\",\"sequence\":%u,\"depth_size\":[%u,%u],\"motion_size\":[%u,%u],\"depth_format\":%u,\"motion_format\":%u,\"depth_state\":%u,\"motion_state\":%u,\"motion_scale\":[%.9g,%.9g],\"provider_rc\":0}\n",
    run,count_+1,s.dw,s.dh,s.mw,s.mh,s.df,s.mf,s.ds,s.ms,double(s.sx),double(s.sy));
  DWORD written=0;
  if(n>0&&n<int(sizeof(line))&&WriteFile(output_,line,DWORD(n),&written,nullptr)&&written==DWORD(n)){
   ++count_;FlushFileBuffers(output_);
  }else closeOutput();
 }
 static DWORD WINAPI work(void* p) noexcept {
  auto* self=static_cast<SessionReceipt*>(p);self->write();
  self->pending_.store(false,std::memory_order_release);return 0;
 }
 static bool extract(const ffxDispatchDescHeader* h,DispatchReceipt& out) noexcept {
  // A descriptor may use extensions. This is metadata only; reject unknown
  // chained layouts and never dereference the actual GPU resource pointers.
  __try {
   if(!h||h->type!=FFX_API_DISPATCH_DESC_TYPE_UPSCALE||h->pNext)return false;
   const auto& d=*reinterpret_cast<const ffxDispatchDescUpscale*>(h);
   auto z=d.depth.description,m=d.motionVectors.description;
   if(!d.commandList||!d.depth.resource||!d.motionVectors.resource||
      z.type!=FFX_API_RESOURCE_TYPE_TEXTURE2D||m.type!=FFX_API_RESOURCE_TYPE_TEXTURE2D||
      !z.width||!z.height||!m.width||!m.height||z.width>16384||z.height>16384||m.width>16384||m.height>16384||
      !std::isfinite(d.motionVectorScale.x)||!std::isfinite(d.motionVectorScale.y)||
      std::abs(d.motionVectorScale.x)>16384||std::abs(d.motionVectorScale.y)>16384)return false;
   out={z.width,z.height,m.width,m.height,z.format,m.format,d.depth.state,d.motionVectors.state,d.motionVectorScale.x,d.motionVectorScale.y};
   return true;
  } __except(EXCEPTION_EXECUTE_HANDLER){return false;}
 }
public:
 void initialize(HMODULE self) noexcept {
  DWORD n=GetModuleFileNameW(self,folder_,32768);
  if(!n||n>=32768)return;
  while(n&&folder_[n-1]!=L'\\'&&folder_[n-1]!=L'/')--n;
  if(!n)return;
  folder_[n]=0;
  HMODULE pin=nullptr;
  // A queued callback must never outlive its module.
  ready_=GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS|GET_MODULE_HANDLE_EX_FLAG_PIN,
                            reinterpret_cast<LPCWSTR>(&work),&pin)!=0;
 }
 void observe(const ffxDispatchDescHeader* h,ffxReturnCode_t rc) noexcept {
  if(!ready_||rc!=FFX_API_RETURN_OK)return;
  auto now=GetTickCount64(),next=next_.load(std::memory_order_relaxed);
  if(now<next||!next_.compare_exchange_strong(next,now+5000,std::memory_order_relaxed))return;
  DispatchReceipt data{};if(!extract(h,data))return;
  bool expected=false;
  if(!pending_.compare_exchange_strong(expected,true,std::memory_order_acq_rel))return;
  sample_=data;
  if(!QueueUserWorkItem(work,this,WT_EXECUTEDEFAULT))pending_.store(false,std::memory_order_release);
 }
};
}
