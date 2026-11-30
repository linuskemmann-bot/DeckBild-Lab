// Experimental opt-in telemetry helper for OptiScaler v0.9.5.
// SPDX-License-Identifier: GPL-3.0-or-later
// No GPU calls, resource contents, handles, allocation tracking or shader changes.
#pragma once
#include <windows.h>
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwchar>
#include <ctime>
#include <cmath>

namespace DeckBildProbe {
inline std::atomic<unsigned long long> last{0}, sequence{0};

inline bool Destination(wchar_t (&dest)[1024]) {
    wchar_t path[900]={};
    wchar_t file[1024]={};
    DWORD len=GetModuleFileNameW(nullptr,file,1024);
    if(!len||len>=1024)return false;
    auto slash=wcsrchr(file,L'\\');if(!slash)return false;
    if(wcscpy_s(slash+1,1024-(slash+1-file),L"DeckBildOptiScaler.bridge")!=0)return false;
    HANDLE f=CreateFileW(file,GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,
                        FILE_ATTRIBUTE_NORMAL,nullptr);
    if(f==INVALID_HANDLE_VALUE)return false;
    char bytes[4097];DWORD n=0;
    BOOL ok=ReadFile(f,bytes,sizeof(bytes),&n,nullptr);CloseHandle(f);
    if(!ok||n<2||n>4096||memchr(bytes,0,n))return false;
    int chars=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,bytes,(int)n,path,899);
    if(chars<2||path[0]!=L'/')return false;
    path[chars]=0;
    for(const wchar_t* p=path;*p;++p)
        if(*p<32||wcschr(L"\\:*?\"<>|",*p))return false;
    if(wcsstr(path,L"/../")||wcsstr(path,L"/./"))return false;
    const auto name=wcsrchr(path,L'/');
    if(!name||wcscmp(name,L"/render-bridge.json"))return false;
    if(swprintf_s(dest,L"Z:%ls",path)<0)return false;
    for(auto p=dest;*p;++p)if(*p==L'/')*p=L'\\';
    return true;
}
inline void Observe(unsigned rw,unsigned rh,unsigned ow,unsigned oh,
                    bool color,bool depth,bool motion,bool exposure,bool reactive) noexcept {
    // At most one observation every five seconds, only after a successful upscale.
    const auto now=GetTickCount64();
    auto old=last.load();
    if(now-old<5000||!last.compare_exchange_strong(old,now))return;
    const auto seq=++sequence;
    if(!rw||!rh||!ow||!oh||rw>16384||rh>16384||ow>16384||oh>16384)return;
    char app[32]={};DWORD n=GetEnvironmentVariableA("SteamAppId",app,32);
    if(!n||n>=32||strcmp(app,"292030"))return; // first prototype restricted to Witcher 3
    wchar_t target[1024]={};if(!Destination(target))return;
    char data[1024];
    const int size=snprintf(data,sizeof(data),
        "{\"schema\":1,\"app_id\":292030,\"unix\":%lld,\"frame_id\":%llu,"
        "\"producer\":\"fsr_dispatch\",\"api\":\"d3d12\",\"frame_kind\":\"unknown\","
        "\"render_width\":%u,\"render_height\":%u,\"upscale_width\":%u,\"upscale_height\":%u,"
        "\"buffers\":{\"color\":%s,\"depth\":%s,\"motion\":%s,\"exposure\":%s,\"reactive\":%s}}",
        (long long)time(nullptr),seq,rw,rh,ow,oh,
        color?"true":"false",depth?"true":"false",motion?"true":"false",
        exposure?"true":"false",reactive?"true":"false");
    if(size<=0||size>=sizeof(data))return;
    wchar_t tmp[1100]={};if(swprintf_s(tmp,L"%ls.%lu.%llu.tmp",target,GetCurrentProcessId(),seq)<0)return;
    HANDLE f=CreateFileW(tmp,GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
    if(f==INVALID_HANDLE_VALUE)return;
    DWORD wrote=0;BOOL ok=WriteFile(f,data,(DWORD)size,&wrote,nullptr);CloseHandle(f);
    if(ok&&wrote==(DWORD)size)MoveFileExW(tmp,target,MOVEFILE_REPLACE_EXISTING);
    DeleteFileW(tmp);
}
}
