// Real official FSR provider on synthetic owned resources (WARP). No game hook.
#define wmain synthetic_fixture_main
#include "WarpFixture.cpp"
#undef wmain
#include <iostream>
#include <fstream>
#include <string>
#include <filesystem>
#include <memory>
#include <regex>
#include <ffx_api_loader.h>
#include <dx12/ffx_api_dx12.h>
#include "PrivateSnapshot.h"
#include "PairedDepthMotionProbe.h"
#include "PairDispatchAdapter.h"
#include "ProviderPairSnapshot.h"
static void req(bool v,const char* s){if(!v)throw std::runtime_error(s);}
#include "runway-fsr-provider.h"
using deckbild::native_probe::Snapshot;
using deckbild::native_probe::CopyLease;
struct QueueWork {
 ComPtr<ID3D12CommandQueue> q;
 ComPtr<ID3D12CommandAllocator> a;
 ComPtr<ID3D12GraphicsCommandList> l;
 ComPtr<ID3D12Fence> fence;
 UINT64 submitted=0;
 explicit QueueWork(ID3D12Device* d){
  D3D12_COMMAND_QUEUE_DESC qd{};qd.Type=D3D12_COMMAND_LIST_TYPE_DIRECT;
  check(d->CreateCommandQueue(&qd,IID_PPV_ARGS(&q)));
  check(d->CreateCommandAllocator(qd.Type,IID_PPV_ARGS(&a)));
  check(d->CreateCommandList(0,qd.Type,a.Get(),nullptr,IID_PPV_ARGS(&l)));
  check(d->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence)));
 }
 void finish(Snapshot* snapshot=nullptr){
  check(l->Close());ID3D12CommandList* lists[]={l.Get()};q->ExecuteCommandLists(1,lists);
  if(snapshot){
   require(!snapshot->sealAfterExecute(q.Get(),l.Get(),2,true));
   require(!snapshot->sealAfterExecute(q.Get(),l.Get(),1,false));
   require(snapshot->sealAfterExecute(q.Get(),l.Get(),1,true));
   require(!snapshot->sealAfterExecute(q.Get(),l.Get(),1,true));
  }
  check(q->Signal(fence.Get(),++submitted));
  HANDLE e=CreateEventW(nullptr,FALSE,FALSE,nullptr);require(e!=nullptr);
  auto hr=fence->SetEventOnCompletion(submitted,e);DWORD wait=FAILED(hr)?WAIT_FAILED:WaitForSingleObject(e,30000);
  CloseHandle(e);check(hr);require(wait==WAIT_OBJECT_0&&fence->GetCompletedValue()==submitted);
 }
};
struct CaptureContext {Snapshot* snapshot;CopyLease lease;bool ok=false;};
static void capture(const deckbild::native_probe::DispatchInputs& in,void* opaque) noexcept {
 auto& c=*static_cast<CaptureContext*>(opaque);c.ok=c.snapshot->capture(in,c.lease);
}
static std::array<UINT,35> reduceSnapshot(ID3D12Device* d,Probe& probe,Snapshot& s){
 require(s.retired);QueueWork work(d);
 constexpr UINT bytes=35*sizeof(UINT);
 auto zero=allocate(d,buffer(bytes),D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
 auto out=allocate(d,buffer(bytes,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS),D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_COPY_DEST);
 auto rb=allocate(d,buffer(bytes),D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
 void* p=nullptr;D3D12_RANGE empty{0,0};check(zero->Map(0,&empty,&p));std::memset(p,0,bytes);zero->Unmap(0,nullptr);
 work.l->CopyBufferRegion(out.Get(),0,zero.Get(),0,bytes);
 transition(work.l.Get(),out.Get(),D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
 auto dd=s.depth->GetDesc(),md=s.motion->GetDesc();Config c{UINT(dd.Width),dd.Height,UINT(md.Width),md.Height,64,64,1,1};
 auto descriptors=probe.record(d,work.l.Get(),s.depth.Get(),s.motion.Get(),out.Get(),c);
 transition(work.l.Get(),out.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);
 work.l->CopyBufferRegion(rb.Get(),0,out.Get(),0,bytes);work.finish();
 std::array<UINT,35> values{};D3D12_RANGE range{0,bytes};check(rb->Map(0,&range,&p));std::memcpy(values.data(),p,bytes);rb->Unmap(0,&empty);return values;
}
static bool selectVersion(Provider& provider,ID3D12Device* device,std::string& wanted){
 uint64_t count=0;ffxQueryDescGetVersions q{};q.header.type=FFX_API_QUERY_DESC_TYPE_GET_VERSIONS;
 q.createDescType=FFX_API_CREATE_CONTEXT_DESC_TYPE_UPSCALE;q.device=device;q.outputCount=&count;
 if(provider.fn.Query(nullptr,&q.header)!=FFX_API_RETURN_OK||!count||count>64)return false;
 const auto capacity=count;std::vector<uint64_t> ids(count);std::vector<const char*> names(count);
 q.versionIds=ids.data();q.versionNames=names.data();
 if(provider.fn.Query(nullptr,&q.header)!=FFX_API_RETURN_OK||count>capacity)return false;
 if(wanted=="auto"){
  // Only the 3.1 family shares the fixture contract. Never assume a newer ABI.
  const std::regex compatible("3\\.1\\.(0|[1-9][0-9]{0,2})");
  int best=-1;std::string chosen;
  for(size_t i=0;i<count;++i)if(ids[i]&&names[i]){
   std::string n(names[i]);
   if(!std::regex_match(n,compatible))continue;
   int patch=std::stoi(n.substr(4));
   if(patch>best){best=patch;chosen=n;}
  }
  if(best<0)return false;
  wanted=chosen;
 }
 for(size_t i=0;i<count;++i)if(ids[i]&&names[i]&&wanted==names[i]){
  provider.version=ids[i];provider.name=wanted;return true;
 }
 return false;
}
// Exact reported Witcher motion format: binary16 x/y, not R32G32_FLOAT.
// This test texture is synthetic, and the fixture is the explicit list owner.
static Input halfMotion(ID3D12Device* d,ID3D12GraphicsCommandList* l,UINT w,UINT h){
 D3D12_RESOURCE_DESC desc{};desc.Dimension=D3D12_RESOURCE_DIMENSION_TEXTURE2D;desc.Width=w;desc.Height=h;
 desc.DepthOrArraySize=1;desc.MipLevels=1;desc.Format=DXGI_FORMAT_R16G16_FLOAT;desc.SampleDesc.Count=1;
 Input t;t.gpu=allocate(d,desc,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_COPY_DEST);
 D3D12_PLACED_SUBRESOURCE_FOOTPRINT fp{};UINT rows=0;UINT64 rowBytes=0,bytes=0;
 d->GetCopyableFootprints(&desc,0,1,0,&fp,&rows,&rowBytes,&bytes);require(rows==h&&rowBytes==UINT64(w)*4);
 t.upload=allocate(d,buffer(bytes),D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
 void* data=nullptr;D3D12_RANGE empty{0,0};check(t.upload->Map(0,&empty,&data));
 for(UINT y=0;y<h;++y)for(UINT x=0;x<w;++x){
  const uint16_t pair[]={0x1c00,0xa000}; // +1/256, -1/128 exactly
  std::memcpy(static_cast<char*>(data)+fp.Offset+size_t(y)*fp.Footprint.RowPitch+size_t(x)*4,pair,4);
 }
 t.upload->Unmap(0,nullptr);
 D3D12_TEXTURE_COPY_LOCATION src{},dst{};src.pResource=t.upload.Get();src.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;src.PlacedFootprint=fp;
 dst.pResource=t.gpu.Get();dst.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;
 l->CopyTextureRegion(&dst,0,0,0,&src,nullptr);
 transition(l,t.gpu.Get(),D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);return t;
}
static std::vector<unsigned char> runProvider(ID3D12Device* device,Provider& provider,Probe* probe,bool measured,std::array<UINT,45>* receipt){
 constexpr UINT W=853,H=533,OW=1280,OH=800;
 QueueWork work(device);
 std::vector<float> depths(W*H,.25f),motions(W*H*2),colors(W*H*4);
 for(UINT y=0;y<H;++y)for(UINT x=0;x<W;++x){
  const auto i=y*W+x;motions[i*2]=3;motions[i*2+1]=4;
  colors[i*4]=float(x)/W;colors[i*4+1]=float(y)/H;colors[i*4+2]=.25f;colors[i*4+3]=1;
 }
 auto depth=texture(device,work.l.Get(),W,H,DXGI_FORMAT_R32_FLOAT,depths,1);
 auto motion=halfMotion(device,work.l.Get(),W,H);
 auto color=texture(device,work.l.Get(),W,H,DXGI_FORMAT_R32G32B32A32_FLOAT,colors,4);
 auto desc=color.gpu->GetDesc();desc.Width=OW;desc.Height=OH;desc.Flags=D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;
 auto target=allocate(device,desc,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
 D3D12_PLACED_SUBRESOURCE_FOOTPRINT fp{};UINT rows=0;UINT64 rowBytes=0,bytes=0;device->GetCopyableFootprints(&desc,0,1,0,&fp,&rows,&rowBytes,&bytes);
 require(rows==OH&&rowBytes==OW*16);
 auto rb=allocate(device,buffer(bytes),D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
 auto context=provider.create(device,W,H);
 ffxDispatchDescUpscale d{};d.header.type=FFX_API_DISPATCH_DESC_TYPE_UPSCALE;d.commandList=work.l.Get();
 d.color=ffxApiGetResourceDX12(color.gpu.Get());d.depth=ffxApiGetResourceDX12(depth.gpu.Get());d.motionVectors=ffxApiGetResourceDX12(motion.gpu.Get());
 d.output=ffxApiGetResourceDX12(target.Get(),FFX_API_RESOURCE_STATE_UNORDERED_ACCESS);
 d.renderSize={W,H};d.upscaleSize={OW,OH};d.motionVectorScale={853,533};d.jitterOffset={0,0};d.frameTimeDelta=16.667f;d.preExposure=1;d.reset=true;
 d.cameraNear=.2f;d.cameraFar=6500;d.cameraFovAngleVertical=1.16936946f;d.viewSpaceToMetersFactor=0;
 // The true owner owns the upload transitions, source identities, recording
 // and exact single queue submission. Record a private snapshot on that SAME
 // command list before the original provider; don't touch pipeline/root bindings.
 deckbild::native_probe::ProviderPairSnapshot snapshot;
 if(measured){
  deckbild::native_probe::DispatchInputs in{};
  require(deckbild::native_probe::inputs(&d.header,in));
  require(in.depth->description.format==FFX_API_SURFACE_FORMAT_R32_FLOAT&&in.motion->description.format==FFX_API_SURFACE_FORMAT_R16G16_FLOAT);
  CopyLease lease{device,work.l.Get(),depth.gpu.Get(),motion.gpu.Get(),true,true,true,true,work.q.Get(),1};
  auto bad=lease;bad.stateVerified=false;require(!snapshot.capture(in,bad));
  bad=lease;bad.lifetimeVerified=false;require(!snapshot.capture(in,bad));
  std::array<unsigned char,sizeof(d)> before{};std::memcpy(before.data(),&d,sizeof(d));
  require(snapshot.capture(in,lease));require(!snapshot.capture(in,lease));
  require(!snapshot.poll()&&std::memcmp(before.data(),&d,sizeof(d))==0);
 }
 require(provider.fn.Dispatch(&context,&d.header)==FFX_API_RETURN_OK);
 transition(work.l.Get(),target.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);
 D3D12_TEXTURE_COPY_LOCATION src{},dst{};src.pResource=target.Get();src.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;dst.pResource=rb.Get();dst.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;dst.PlacedFootprint=fp;
 work.l->CopyTextureRegion(&dst,0,0,0,&src,nullptr);
 check(work.l->Close());ID3D12CommandList* batch[]={work.l.Get()};work.q->ExecuteCommandLists(1,batch);
 if(measured){require(!snapshot.sealAfterExecute(work.q.Get(),work.l.Get(),2,true));require(snapshot.sealAfterExecute(work.q.Get(),work.l.Get(),1,true));}
 check(work.q->Signal(work.fence.Get(),1));
 HANDLE event=CreateEventW(nullptr,FALSE,FALSE,nullptr);require(event!=nullptr);
 auto hr=work.fence->SetEventOnCompletion(1,event);DWORD wait=FAILED(hr)?WAIT_FAILED:WaitForSingleObject(event,30000);CloseHandle(event);check(hr);require(wait==WAIT_OBJECT_0);
 require(provider.fn.DestroyContext(&context,nullptr)==FFX_API_RETURN_OK);
 if(measured){
  require(snapshot.poll()&&snapshot.retired);
  require(probe!=nullptr);deckbild::native_probe::PairedDepthMotionProbe pair;
  require(pair.initialize(device,work.q.Get(),probe->root.Get(),probe->pipeline.Get()));
  deckbild::native_probe::PairLease lease{snapshot.depth.Get(),snapshot.motion.Get(),work.q.Get(),1,true,true,true};
  deckbild::native_probe::PairConfig config{W,H,W,H,16,16,853,533};
  require(pair.submit(lease,config));deckbild::native_probe::PairResult actual{};
  auto start=GetTickCount64();while(!pair.poll(actual)){require(!pair.poisoned()&&GetTickCount64()-start<30000);Sleep(1);}
  std::array<UINT,45> expected{};expected[0]=expected[1]=expected[2]=expected[3]=256;
  const float x=853.f/256.f,y=-533.f/128.f,m=std::sqrt(x*x+y*y);
  const UINT mq=UINT(std::floor(m*32+.5f)),xq=UINT(std::floor(x*32+.5f)),yq=UINT(std::floor(-y*32+.5f));
  expected[4]=256*16384;expected[5]=256*mq;expected[6]=16384;expected[7]=65535-16384;
  expected[8]=mq;expected[9+4]=256;expected[25+UINT(std::floor(std::log2(1+m)))]=256;
  expected[41]=256*xq;expected[44]=256*yq;
  require(actual.counters==expected&&actual.timingValid&&receipt!=nullptr);*receipt=actual.counters;
 }
 std::vector<unsigned char> result(size_t(OH)*rowBytes);void* p=nullptr;D3D12_RANGE range{0,SIZE_T(bytes)},empty{0,0};check(rb->Map(0,&range,&p));
 for(UINT y=0;y<OH;++y)std::memcpy(result.data()+size_t(y)*rowBytes,static_cast<unsigned char*>(p)+fp.Offset+size_t(y)*fp.Footprint.RowPitch,size_t(rowBytes));
 rb->Unmap(0,&empty);return result;
}
int wmain(int argc,wchar_t**argv){
 try{
  std::cout<<"provider_stage=launch"<<std::endl;
  require(argc==3||argc==4);
  auto dll=std::filesystem::absolute(argv[2]);require(SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS)!=0);
  auto cookie=AddDllDirectory(dll.parent_path().c_str());require(cookie!=nullptr);
  std::cout<<"provider_stage=adapter"<<std::endl;
  ComPtr<IDXGIFactory4> factory;check(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));
  ComPtr<ID3D12Device> device;
  if(GetEnvironmentVariableW(L"DECKBILD_PHYSICAL_D3D12",nullptr,0)){
   for(UINT i=0;;++i){
    ComPtr<IDXGIAdapter1> adapter;
    if(factory->EnumAdapters1(i,&adapter)==DXGI_ERROR_NOT_FOUND)break;
    DXGI_ADAPTER_DESC1 desc{};check(adapter->GetDesc1(&desc));
    if((desc.Flags&DXGI_ADAPTER_FLAG_SOFTWARE)||desc.VendorId!=0x1002||desc.DeviceId!=5173)continue;
    if(SUCCEEDED(D3D12CreateDevice(adapter.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&device))))break;
   }
   req(device!=nullptr,"physical D3D12 adapter unavailable");
  }else{
   ComPtr<IDXGIAdapter> warp;check(factory->EnumWarpAdapter(IID_PPV_ARGS(&warp)));
   check(D3D12CreateDevice(warp.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&device)));
  }
  const bool metadata=GetEnvironmentVariableW(L"DECKBILD_METADATA_ONLY",nullptr,0)!=0;
  std::unique_ptr<Probe> probe;
  if(!metadata){std::cout<<"provider_stage=shader"<<std::endl;probe=std::make_unique<Probe>(device.Get(),argv[1]);}
  std::cout<<"provider_stage=loader"<<std::endl;
  Provider provider(dll.c_str());
  char selected[32]{};DWORD selectedLength=GetEnvironmentVariableA("DECKBILD_PROVIDER_VERSION",selected,sizeof(selected));
  req(selectedLength<sizeof(selected),"provider version too long");
  const std::vector<std::string> versions=selectedLength?std::vector<std::string>{selected}:std::vector<std::string>{"3.1.6","2.3.4"};
  for(auto version:versions){
   std::cout<<"provider_stage=query"<<std::endl;
   req(selectVersion(provider,device.Get(),version),"compatible provider version unavailable");
   std::cout<<"provider_selected="<<version<<std::endl;
   std::cout<<"provider_stage=dispatch"<<std::endl;
   std::array<UINT,45> receipt{};
   auto baseline=runProvider(device.Get(),provider,probe.get(),false,nullptr);
   if(GetEnvironmentVariableW(L"DECKBILD_SESSION_FIXTURE",nullptr,0))Sleep(5300);
   auto observed=runProvider(device.Get(),provider,probe.get(),!metadata,&receipt);
   if(GetEnvironmentVariableW(L"DECKBILD_SESSION_FIXTURE",nullptr,0))Sleep(5300);
   std::cout<<"provider_stage=compare"<<std::endl;
   require(baseline==observed);check(device->GetDeviceRemovedReason());
   std::cout<<"provider_stage=output"<<std::endl;
   if(argc==4){
    auto path=std::filesystem::path(argv[3]);path+=L"-";
    path+=std::filesystem::path(version);path+=L".bin";
    std::ofstream output(path,std::ios::binary|std::ios::trunc);
    output.write(reinterpret_cast<const char*>(baseline.data()),std::streamsize(baseline.size()));
    require(bool(output));
   }
   if(metadata){std::cout<<"provider_stage=complete"<<std::endl;continue;}
   std::cout<<"WITCHER_FORMAT_GPU {\"schema\":\"witcher-format-provider-fixture-v1\",\"source\":\"synthetic_warp\",\"provider\":\""<<version<<"\",\"depth_size\":[853,533],\"motion_size\":[853,533],\"grid\":[16,16],\"motion_scale\":[853,533],\"counters\":[";
   for(size_t i=0;i<receipt.size();++i){if(i)std::cout<<",";std::cout<<receipt[i];}
   std::cout<<"]}\n";
   std::cout<<"PASS: official FSR "<<version<<" with observed Witcher resource formats and same-list snapshot, exact output parity; isolated WARP only\n";
  }
  return 0;
 }catch(const std::exception& e){std::fprintf(stderr,"%s\n",e.what());return 1;}
}
