// Minimal isolated Windows probe. No model, no game, no writes to game files.
// Dynamic DLL loading keeps the hello stage independent of D3D12.
#include <windows.h>
#include <dxgi1_4.h>
#include <d3d12.h>
#include <cstdio>
#include <cstring>
#include <cwchar>
#include <string>
#include <ffx_api.h>
#include <ffx_upscale.h>
#include <ffx_api_loader.h>
#include <vulkan/vulkan_core.h>
// Explicit Windows application path, no shell. Capture the actual executable's
// output and process exit independently of Proton's stdout/steam.exe.
static std::wstring quote(const wchar_t* s){
 std::wstring out=L"\"";unsigned n=0;
 for(;*s;s++){
   if(*s==L'\\'){++n;continue;}
   if(*s==L'"'){out.append(n*2+1,L'\\');out+=L'"';}
   else{out.append(n,L'\\');out+=*s;}n=0;
 }
 out.append(n*2,L'\\');out+=L'"';return out;
}
static int execute(int argc,wchar_t**argv){
 if(argc<4)return 20;
 SECURITY_ATTRIBUTES sa{sizeof(sa),nullptr,TRUE};
 HANDLE output=CreateFileW(argv[2],GENERIC_WRITE,FILE_SHARE_READ,&sa,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
 if(output==INVALID_HANDLE_VALUE)return 21;
 HANDLE input=CreateFileW(L"NUL",GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE,&sa,OPEN_EXISTING,0,nullptr);
 if(input==INVALID_HANDLE_VALUE){CloseHandle(output);return 22;}
 STARTUPINFOW si{};si.cb=sizeof(si);si.dwFlags=STARTF_USESTDHANDLES;si.hStdOutput=output;si.hStdError=output;si.hStdInput=input;
 PROCESS_INFORMATION pi{};
 std::wstring cmd;
 for(int i=3;i<argc;i++){if(i>3)cmd+=L' ';cmd+=quote(argv[i]);}
 std::wstring application=argv[3];auto slash=application.find_last_of(L"\\\\/");
 if(slash==std::wstring::npos){CloseHandle(input);CloseHandle(output);return 27;}
 std::wstring cwd=application.substr(0,slash);
 bool ok=CreateProcessW(argv[3],cmd.data(),nullptr,nullptr,TRUE,CREATE_NO_WINDOW,nullptr,cwd.c_str(),&si,&pi);
 DWORD err=ok?0:GetLastError(),written=0;
 if(!ok){char marker[96];int n=snprintf(marker,sizeof(marker),"probe_child_create_error=%lu\n",err);WriteFile(output,marker,n,&written,nullptr);}
 CloseHandle(input);
 if(!ok){CloseHandle(output);return 23;}
 DWORD wait=WaitForSingleObject(pi.hProcess,300000),rc=24;
 if(wait==WAIT_OBJECT_0)GetExitCodeProcess(pi.hProcess,&rc);
 else {TerminateProcess(pi.hProcess,24);WaitForSingleObject(pi.hProcess,5000);}
 char marker[96];int n=snprintf(marker,sizeof(marker),"probe_child_exit=%lu\n",rc);WriteFile(output,marker,n,&written,nullptr);FlushFileBuffers(output);
 CloseHandle(pi.hThread);CloseHandle(pi.hProcess);CloseHandle(output);
 return rc==0?0:25;
}
// Read-only enumeration of Vulkan from inside the same Windows process.
static void probe_vulkan(){
 HMODULE lib=LoadLibraryW(L"vulkan-1.dll");printf("probe_vk_loaded=%d\n",!!lib);if(!lib)return;
 auto get=reinterpret_cast<PFN_vkGetInstanceProcAddr>(GetProcAddress(lib,"vkGetInstanceProcAddr"));
 if(!get){FreeLibrary(lib);return;}
 auto create=reinterpret_cast<PFN_vkCreateInstance>(get(nullptr,"vkCreateInstance"));
 if(!create){FreeLibrary(lib);return;}
 VkApplicationInfo app{};app.sType=VK_STRUCTURE_TYPE_APPLICATION_INFO;app.apiVersion=VK_API_VERSION_1_0;
 VkInstanceCreateInfo ci{};ci.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO;ci.pApplicationInfo=&app;
 VkInstance instance=VK_NULL_HANDLE;VkResult result=create(&ci,nullptr,&instance);
 printf("probe_vk_instance_rc=%u\n",static_cast<unsigned>(result));
 if(result!=VK_SUCCESS||!instance){FreeLibrary(lib);return;}
 auto enumerate=reinterpret_cast<PFN_vkEnumeratePhysicalDevices>(get(instance,"vkEnumeratePhysicalDevices"));
 auto props=reinterpret_cast<PFN_vkGetPhysicalDeviceProperties>(get(instance,"vkGetPhysicalDeviceProperties"));
 auto destroy=reinterpret_cast<PFN_vkDestroyInstance>(get(instance,"vkDestroyInstance"));
 if(enumerate&&props){
   uint32_t count=0;result=enumerate(instance,&count,nullptr);printf("probe_vk_enum_rc=%u\n",static_cast<unsigned>(result));
   if(result==VK_SUCCESS&&count>0&&count<=32){
     VkPhysicalDevice devices[32]{};result=enumerate(instance,&count,devices);
     printf("probe_vk_enum_rc=%u\n",static_cast<unsigned>(result));printf("probe_vk_devices=%u\n",count);
     if(result==VK_SUCCESS)for(uint32_t i=0;i<count;i++){
       VkPhysicalDeviceProperties p{};props(devices[i],&p);
       if(p.vendorID==0x1002&&p.deviceType!=VK_PHYSICAL_DEVICE_TYPE_CPU&&p.deviceID<=65535){
         printf("probe_vk_amd=1 probe_vk_device=%u\n",p.deviceID);break;
       }
     }
   }
 }
 if(destroy)destroy(instance,nullptr);FreeLibrary(lib);
}
int wmain(int argc,wchar_t**argv){
 if(argc>=2&&!wcscmp(argv[1],L"exec"))return execute(argc,argv);
 // Fresh path created by caller; file is written even when Wine redirects stdout.
 wchar_t receipt[4096];DWORD len=GetEnvironmentVariableW(L"DECKBILD_PROBE_RECEIPT",receipt,4096);
 if(len&&len<4096){FILE* file=nullptr;if(_wfreopen_s(&file,receipt,L"wb",stdout)!=0||!file)return 26;}

 setvbuf(stdout,nullptr,_IONBF,0);
 puts("probe_entered=1");
 if(argc<2)return 2;
 if(!wcscmp(argv[1],L"hello")){puts("probe_hello=1");return 0;}
 bool fsr=!wcscmp(argv[1],L"fsr");
 if(!fsr&&wcscmp(argv[1],L"d3d12"))return 2;
 probe_vulkan();
 HMODULE dxgi=LoadLibraryW(L"dxgi.dll"),d3d=LoadLibraryW(L"d3d12.dll");
 printf("probe_dxgi_loaded=%d probe_d3d12_loaded=%d\n",!!dxgi,!!d3d);
 if(!dxgi||!d3d)return 3;
 auto factory=reinterpret_cast<decltype(&CreateDXGIFactory1)>(GetProcAddress(dxgi,"CreateDXGIFactory1"));
 auto device=reinterpret_cast<decltype(&D3D12CreateDevice)>(GetProcAddress(d3d,"D3D12CreateDevice"));
 if(!factory||!device)return 4;
 IDXGIFactory1*f=nullptr;HRESULT h=factory(__uuidof(IDXGIFactory1),reinterpret_cast<void**>(&f));
 printf("probe_factory_hr=%lu\n",(unsigned long)h);
 if(FAILED(h)){
   // Diagnostic alternatives only; the original full fixture still requires factory1.
   auto factory2=reinterpret_cast<decltype(&CreateDXGIFactory2)>(GetProcAddress(dxgi,"CreateDXGIFactory2"));
   if(factory2){IDXGIFactory1* alt=nullptr;HRESULT hr=factory2(0,__uuidof(IDXGIFactory1),reinterpret_cast<void**>(&alt));printf("probe_factory2_hr=%lu\n",(unsigned long)hr);if(alt)alt->Release();}
   ID3D12Device* fallback=nullptr;HRESULT hr=device(nullptr,D3D_FEATURE_LEVEL_11_0,__uuidof(ID3D12Device),reinterpret_cast<void**>(&fallback));
   printf("probe_default_device_hr=%lu\n",(unsigned long)hr);if(fallback)fallback->Release();
   return 5;
 }
 ID3D12Device*d=nullptr;
 for(UINT i=0;i<32;i++){
   IDXGIAdapter1*a=nullptr;h=f->EnumAdapters1(i,&a);if(FAILED(h))break;
   DXGI_ADAPTER_DESC1 desc{};h=a->GetDesc1(&desc);
   if(SUCCEEDED(h)&&desc.VendorId==0x1002&&!(desc.Flags&DXGI_ADAPTER_FLAG_SOFTWARE)){
     printf("probe_adapter_vendor=%u probe_adapter_device=%u\n",desc.VendorId,desc.DeviceId);
     h=device(a,D3D_FEATURE_LEVEL_11_0,__uuidof(ID3D12Device),reinterpret_cast<void**>(&d));
     printf("probe_device_hr=%lu\n",(unsigned long)h);
   }
   a->Release();if(d)break;
 }
 f->Release();if(!d)return 6;
 puts("probe_d3d12=1");
 if(!fsr){d->Release();return 0;}
 if(argc!=3)return 2;
 if(!SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS)){printf("probe_loader_error=%lu\n",GetLastError());return 7;}
 // Absolute pinned SDK path. Loader directory is used for dependent DLLs.
 std::wstring path=argv[2];auto slash=path.find_last_of(L"\\/");
 if(slash==std::wstring::npos)return 7;
 auto cookie=AddDllDirectory(path.substr(0,slash).c_str());
 if(!cookie){printf("probe_loader_error=%lu\n",GetLastError());return 7;}
 HMODULE mod=LoadLibraryExW(argv[2],nullptr,LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR|LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
 printf("probe_sdk_loaded=%d\n",!!mod);
 if(!mod){printf("probe_loader_error=%lu\n",GetLastError());return 8;}
 ffxFunctions fn{};ffxLoadFunctions(&fn,mod);if(!fn.Query)return 9;
 uint64_t count=0;ffxQueryDescGetVersions q{};q.header.type=FFX_API_QUERY_DESC_TYPE_GET_VERSIONS;
 q.createDescType=FFX_API_CREATE_CONTEXT_DESC_TYPE_UPSCALE;q.device=d;q.outputCount=&count;
 auto rc=fn.Query(nullptr,&q.header);printf("probe_query_rc=%u\n",(unsigned)rc);
 if(rc!=FFX_API_RETURN_OK||!count||count>64)return 10;
 uint64_t ids[64]{};const char*names[64]{};auto capacity=count;q.versionIds=ids;q.versionNames=names;
 rc=fn.Query(nullptr,&q.header);printf("probe_query_rc=%u\n",(unsigned)rc);
 if(rc!=FFX_API_RETURN_OK||count>capacity)return 11;
 bool found=false;for(uint64_t i=0;i<count;i++)if(names[i]&&!strcmp(names[i],"3.1.6")&&ids[i]==17700776140660019206ULL)found=true;
 printf("probe_fsr316=%d\n",found);
 d->Release();FreeLibrary(mod);RemoveDllDirectory(cookie);return found?0:12;
}
