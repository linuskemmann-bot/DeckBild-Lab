// Research-only session-bound metadata producer. No GPU commands, resource
// dereferencing, injection or game-file installation. Opt-in marker is read
// asynchronously; the render thread only copies a small descriptor snapshot.
#pragma once
#include <windows.h>
#include <cstdio>
#include <cmath>
#include <cstring>
#include <atomic>
#include <locale.h>
#include "ffx_upscale.h"
namespace deckbild::native_probe {
struct DispatchReceipt {
 unsigned dw,dh,mw,mh,df,mf,ds,ms;
 float sx,sy;
 unsigned rw,rh,ow,oh,cf,of,flags,mask;
 float jx,jy,delta,exposure,nearPlane,farPlane,fov,worldScale,sharpness;
 bool reset,sharpening;
};
class SessionReceipt {
 wchar_t folder_[32768]{};
 bool ready_=false;
 _locale_t numericLocale_=nullptr;
 std::atomic<ULONGLONG> next_{0};
 std::atomic<bool> pending_{false};
 DispatchReceipt sample_{};
 HANDLE output_=INVALID_HANDLE_VALUE;
 char active_[33]{};
 unsigned count_=0;
 static constexpr unsigned MaxSamples=64;
 // A dead host cannot leave measurement permanently armed. This is a hard
 // wall-clock cap, not a proof of host liveness. No marker renewal in v1.
 static constexpr ULONGLONG MarkerMaxAge=35ull*60ull*10000000ull;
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
  FILETIME modified{},now{};GetSystemTimeAsFileTime(&now);
  ULARGE_INTEGER a{},b{};
  bool timestamp=GetFileTime(f,nullptr,nullptr,&modified)!=0;
  a.LowPart=modified.dwLowDateTime;a.HighPart=modified.dwHighDateTime;
  b.LowPart=now.dwLowDateTime;b.HighPart=now.dwHighDateTime;
  char raw[34]{};DWORD n=0;
  bool ok=timestamp&&a.QuadPart<=b.QuadPart&&b.QuadPart-a.QuadPart<=MarkerMaxAge&&
    ReadFile(f,raw,sizeof(raw),&n,nullptr)&&n==33&&raw[32]=='\n';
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
  char line[1536]{};
 // Invalid or infinite optional parameters remain explicit null, not zero.
 auto number=[this](char (&out)[32],float v,double lo,double hi) noexcept {
  if(std::isfinite(v)&&v>=lo&&v<=hi)_snprintf_l(out,sizeof(out),"%.9g",numericLocale_,double(v));
  else std::memcpy(out,"null",5);
 };
 char jx[32],jy[32],dt[32],exposure[32],np[32],fp[32],fov[32],ws[32],sh[32];
 number(jx,s.jx,-16,16);number(jy,s.jy,-16,16);number(dt,s.delta,0,10000);
 number(exposure,s.exposure,0.000001,100000);number(np,s.nearPlane,-1e9,1e9);
 number(fp,s.farPlane,-1e9,1e9);number(fov,s.fov,0,3.141593);number(ws,s.worldScale,0,1e9);number(sh,s.sharpness,0,1);
  int n=_snprintf_l(line,sizeof(line),
    "{\"schema\":\"native-dispatch-metadata-v2\",\"run_id\":\"%s\",\"sequence\":%u,\"depth_size\":[%u,%u],\"motion_size\":[%u,%u],\"depth_format\":%u,\"motion_format\":%u,\"depth_state\":%u,\"motion_state\":%u,\"motion_scale\":[%.9g,%.9g],\"provider_rc\":0,"
    "\"temporal\":{\"render_size\":[%u,%u],\"upscale_size\":[%u,%u],\"color_format\":%u,\"output_format\":%u,\"dispatch_flags\":%u,\"optional_buffers_mask\":%u,\"jitter\":[%s,%s],\"engine_frame_ms\":%s,\"pre_exposure\":%s,\"camera_near\":%s,\"camera_far\":%s,\"vertical_fov_rad\":%s,\"viewspace_to_meters\":%s,\"sharpness\":%s,\"history_reset\":%s,\"sharpening_enabled\":%s}}\n",
    numericLocale_,run,count_+1,s.dw,s.dh,s.mw,s.mh,s.df,s.mf,s.ds,s.ms,double(s.sx),double(s.sy),
    s.rw,s.rh,s.ow,s.oh,s.cf,s.of,s.flags,s.mask,jx,jy,dt,exposure,np,fp,fov,ws,sh,s.reset?"true":"false",s.sharpening?"true":"false");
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
   if(!d.renderSize.width||!d.renderSize.height||d.renderSize.width>16384||d.renderSize.height>16384||
      d.upscaleSize.width>16384||d.upscaleSize.height>16384||
      ((d.upscaleSize.width==0)!=(d.upscaleSize.height==0)))return false;
   const unsigned mask=(d.exposure.resource?1u:0u)|(d.reactive.resource?2u:0u)|(d.transparencyAndComposition.resource?4u:0u);
   out={z.width,z.height,m.width,m.height,z.format,m.format,d.depth.state,d.motionVectors.state,d.motionVectorScale.x,d.motionVectorScale.y,
        d.renderSize.width,d.renderSize.height,d.upscaleSize.width,d.upscaleSize.height,d.color.description.format,d.output.description.format,d.flags,mask,
        d.jitterOffset.x,d.jitterOffset.y,d.frameTimeDelta,d.preExposure,d.cameraNear,d.cameraFar,d.cameraFovAngleVertical,d.viewSpaceToMetersFactor,d.sharpness,d.reset,d.enableSharpening};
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
  numericLocale_=_create_locale(LC_NUMERIC,"C");
  if(!numericLocale_)return;
  ready_=GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS|GET_MODULE_HANDLE_EX_FLAG_PIN,
                            reinterpret_cast<LPCWSTR>(&work),&pin)!=0;
 }
 // Capture borrowed descriptor data before the original provider call.
 // Ownership of the pending slot transfers to the worker only on success.
 bool prepare(const ffxDispatchDescHeader* h) noexcept {
  if(!ready_)return false;
  auto now=GetTickCount64(),next=next_.load(std::memory_order_relaxed);
  if(now<next||!next_.compare_exchange_strong(next,now+5000,std::memory_order_relaxed))return false;
  bool expected=false;
  if(!pending_.compare_exchange_strong(expected,true,std::memory_order_acq_rel))return false;
  DispatchReceipt data{};
  if(!extract(h,data)){pending_.store(false,std::memory_order_release);return false;}
  sample_=data;return true;
 }
 void complete(bool prepared,ffxReturnCode_t rc) noexcept {
  if(!prepared)return;
  if(rc!=FFX_API_RETURN_OK||!QueueUserWorkItem(work,this,WT_EXECUTEDEFAULT))
   pending_.store(false,std::memory_order_release);
 }
};
}
