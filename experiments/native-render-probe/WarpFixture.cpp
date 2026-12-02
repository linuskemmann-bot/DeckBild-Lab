// Standalone synthetic D3D12/WARP fixture. Never attaches to or modifies a game.
// The dispatch recorder uses only private bindings and caller-owned test inputs.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <d3d12.h>
#include <dxgi1_4.h>
#include <d3dcompiler.h>
#include <wrl/client.h>
#include <array>
#include <vector>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cmath>
#include <stdexcept>
#include "NativeDispatchProbe.h"
using Microsoft::WRL::ComPtr;
static void check(HRESULT h){if(FAILED(h))throw std::runtime_error("D3D12 call failed");}
static void require(bool b){if(!b)throw std::runtime_error("probe invariant failed");}
static D3D12_HEAP_PROPERTIES heap(D3D12_HEAP_TYPE type){
 D3D12_HEAP_PROPERTIES h{};h.Type=type;h.CreationNodeMask=h.VisibleNodeMask=1;return h;
}
static D3D12_RESOURCE_DESC buffer(UINT64 size,D3D12_RESOURCE_FLAGS flags=D3D12_RESOURCE_FLAG_NONE){
 D3D12_RESOURCE_DESC r{};r.Dimension=D3D12_RESOURCE_DIMENSION_BUFFER;r.Width=size;r.Height=1;r.DepthOrArraySize=1;r.MipLevels=1;r.SampleDesc.Count=1;r.Layout=D3D12_TEXTURE_LAYOUT_ROW_MAJOR;r.Flags=flags;return r;
}
static ComPtr<ID3D12Resource> allocate(ID3D12Device* d,D3D12_RESOURCE_DESC desc,D3D12_HEAP_TYPE type,D3D12_RESOURCE_STATES state){
 auto h=heap(type);ComPtr<ID3D12Resource> p;check(d->CreateCommittedResource(&h,D3D12_HEAP_FLAG_NONE,&desc,state,nullptr,IID_PPV_ARGS(&p)));return p;
}
static void transition(ID3D12GraphicsCommandList* l,ID3D12Resource* r,D3D12_RESOURCE_STATES before,D3D12_RESOURCE_STATES after){
 D3D12_RESOURCE_BARRIER b{};b.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;b.Transition.pResource=r;b.Transition.StateBefore=before;b.Transition.StateAfter=after;b.Transition.Subresource=D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;l->ResourceBarrier(1,&b);
}
struct Input {ComPtr<ID3D12Resource> gpu,upload;};
static Input texture(ID3D12Device* d,ID3D12GraphicsCommandList* l,UINT w,UINT h,DXGI_FORMAT format,const std::vector<float>& values,UINT channels){
 require(w>0&&h>0&&values.size()==size_t(w)*h*channels);
 D3D12_RESOURCE_DESC desc{};desc.Dimension=D3D12_RESOURCE_DIMENSION_TEXTURE2D;desc.Width=w;desc.Height=h;desc.DepthOrArraySize=1;desc.MipLevels=1;desc.Format=format;desc.SampleDesc.Count=1;
 Input t;t.gpu=allocate(d,desc,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_COPY_DEST);
 D3D12_PLACED_SUBRESOURCE_FOOTPRINT fp{};UINT rows=0;UINT64 rowBytes=0,bytes=0;d->GetCopyableFootprints(&desc,0,1,0,&fp,&rows,&rowBytes,&bytes);
 require(rows==h&&rowBytes==UINT64(w)*channels*sizeof(float));
 t.upload=allocate(d,buffer(bytes),D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
 void* ptr=nullptr;D3D12_RANGE empty{0,0};check(t.upload->Map(0,&empty,&ptr));
 for(UINT y=0;y<h;++y)std::memcpy(static_cast<char*>(ptr)+fp.Offset+size_t(y)*fp.Footprint.RowPitch,values.data()+size_t(y)*w*channels,size_t(rowBytes));
 t.upload->Unmap(0,nullptr);
 D3D12_TEXTURE_COPY_LOCATION src{},dst{};src.pResource=t.upload.Get();src.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;src.PlacedFootprint=fp;dst.pResource=t.gpu.Get();dst.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;dst.SubresourceIndex=0;
 l->CopyTextureRegion(&dst,0,0,0,&src,nullptr);
 transition(l,t.gpu.Get(),D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);return t;
}
struct Config {UINT dw,dh,mw,mh,gx,gy;float sx,sy;};
static_assert(sizeof(Config)==32);
struct Probe {
 ComPtr<ID3D12RootSignature> root;ComPtr<ID3D12PipelineState> pipeline;
 explicit Probe(ID3D12Device* d,const wchar_t* shader){
  D3D12_DESCRIPTOR_RANGE range{};range.RangeType=D3D12_DESCRIPTOR_RANGE_TYPE_SRV;range.NumDescriptors=2;
  D3D12_ROOT_PARAMETER p[3]{};
  p[0].ParameterType=D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;p[0].DescriptorTable.NumDescriptorRanges=1;p[0].DescriptorTable.pDescriptorRanges=&range;
  p[1].ParameterType=D3D12_ROOT_PARAMETER_TYPE_UAV;p[1].Descriptor.ShaderRegister=0;
  p[2].ParameterType=D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS;p[2].Constants.ShaderRegister=0;p[2].Constants.Num32BitValues=8;
  D3D12_ROOT_SIGNATURE_DESC rd{};rd.NumParameters=3;rd.pParameters=p;
  ComPtr<ID3DBlob> sig,err;check(D3D12SerializeRootSignature(&rd,D3D_ROOT_SIGNATURE_VERSION_1,&sig,&err));check(d->CreateRootSignature(0,sig->GetBufferPointer(),sig->GetBufferSize(),IID_PPV_ARGS(&root)));
  ComPtr<ID3DBlob> cs;auto hr=D3DCompileFromFile(shader,nullptr,D3D_COMPILE_STANDARD_FILE_INCLUDE,"main","cs_5_1",D3DCOMPILE_ENABLE_STRICTNESS,0,&cs,&err);
  if(FAILED(hr)&&err)std::fputs(static_cast<const char*>(err->GetBufferPointer()),stderr);check(hr);
  D3D12_COMPUTE_PIPELINE_STATE_DESC ps{};ps.pRootSignature=root.Get();ps.CS={cs->GetBufferPointer(),cs->GetBufferSize()};check(d->CreateComputePipelineState(&ps,IID_PPV_ARGS(&pipeline)));
 }
 // Fixture-only recorder: both inputs already read-compatible, output exclusively
 // owned by this probe, list is private. No game state transition or restoration.
 ComPtr<ID3D12DescriptorHeap> record(ID3D12Device* d,ID3D12GraphicsCommandList* l,ID3D12Resource* depth,ID3D12Resource* motion,ID3D12Resource* out,const Config& c){
  auto dd=depth->GetDesc(),md=motion->GetDesc(),od=out->GetDesc();
  require(dd.Dimension==D3D12_RESOURCE_DIMENSION_TEXTURE2D&&md.Dimension==dd.Dimension&&dd.Format==DXGI_FORMAT_R32_FLOAT&&md.Format==DXGI_FORMAT_R32G32_FLOAT&&dd.SampleDesc.Count==1&&md.SampleDesc.Count==1&&dd.DepthOrArraySize==1&&md.DepthOrArraySize==1);
  require(dd.Width==c.dw&&dd.Height==c.dh&&md.Width==c.mw&&md.Height==c.mh&&c.dw&&c.dh&&c.mw&&c.mh&&c.gx&&c.gy&&c.gx<=64&&c.gy<=64&&std::isfinite(c.sx)&&std::isfinite(c.sy));
  require(od.Dimension==D3D12_RESOURCE_DIMENSION_BUFFER&&od.Width>=35*sizeof(UINT)&&(od.Flags&D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS));
  D3D12_DESCRIPTOR_HEAP_DESC hd{};hd.Type=D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV;hd.NumDescriptors=2;hd.Flags=D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE;
  ComPtr<ID3D12DescriptorHeap> descriptors;check(d->CreateDescriptorHeap(&hd,IID_PPV_ARGS(&descriptors)));
  auto h=descriptors->GetCPUDescriptorHandleForHeapStart();D3D12_SHADER_RESOURCE_VIEW_DESC srv{};srv.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;srv.ViewDimension=D3D12_SRV_DIMENSION_TEXTURE2D;srv.Texture2D.MipLevels=1;
  srv.Format=dd.Format;d->CreateShaderResourceView(depth,&srv,h);h.ptr+=d->GetDescriptorHandleIncrementSize(hd.Type);srv.Format=md.Format;d->CreateShaderResourceView(motion,&srv,h);
  ID3D12DescriptorHeap* heaps[]={descriptors.Get()};l->SetDescriptorHeaps(1,heaps);l->SetComputeRootSignature(root.Get());l->SetPipelineState(pipeline.Get());l->SetComputeRootDescriptorTable(0,descriptors->GetGPUDescriptorHandleForHeapStart());l->SetComputeRootUnorderedAccessView(1,out->GetGPUVirtualAddress());l->SetComputeRoot32BitConstants(2,8,&c,0);l->Dispatch((c.gx+7)/8,(c.gy+7)/8,1);
  return descriptors;
 }
};
// This controlled fixture owns the list and resources. A real game adapter must
// establish the equivalent proofs independently before using this recorder.
struct HostLease {
 ID3D12Device* device; ID3D12GraphicsCommandList* list; Probe* probe;
 ID3D12Resource* depth; ID3D12Resource* motion; ID3D12Resource* output;
 Config config; ComPtr<ID3D12DescriptorHeap> descriptors;
 unsigned observations=0,originalCalls=0; bool failed=false;
 const ffxDispatchDescHeader* expected=nullptr;
};
static void observe(const deckbild::native_probe::DispatchInputs& in,void* opaque) noexcept {
 auto& h=*static_cast<HostLease*>(opaque);
 if(in.commandList!=h.list || in.depth->resource!=h.depth || in.motion->resource!=h.motion ||
    in.dw!=h.config.dw || in.dh!=h.config.dh || in.mw!=h.config.mw || in.mh!=h.config.mh ||
    in.sx!=h.config.sx || in.sy!=h.config.sy){h.failed=true;return;}
 try{
  h.descriptors=h.probe->record(h.device,h.list,h.depth,h.motion,h.output,h.config);++h.observations;
 }catch(...){h.failed=true;}
}
static ffxReturnCode_t original(ffxContext* context,const ffxDispatchDescHeader* desc) {
 auto& h=*static_cast<HostLease*>(*context);
 if(desc!=h.expected)h.failed=true;
 ++h.originalCalls;return FFX_API_RETURN_OK;
}
static FfxApiResource ffx_resource(ID3D12Resource* resource,UINT w,UINT h,UINT format){
 FfxApiResource r{};r.resource=resource;r.description.type=FFX_API_RESOURCE_TYPE_TEXTURE2D;
 r.description.format=format;r.description.width=w;r.description.height=h;r.description.depth=1;
 r.description.mipCount=1;r.description.flags=FFX_API_RESOURCE_FLAGS_NONE;r.state=FFX_API_RESOURCE_STATE_COMPUTE_READ;
 return r;
}
static std::array<UINT,35> run(ID3D12Device* d,Probe& probe,float depthValue,float mx,float my,Config c){
 D3D12_COMMAND_QUEUE_DESC qd{};qd.Type=D3D12_COMMAND_LIST_TYPE_DIRECT;ComPtr<ID3D12CommandQueue> q;check(d->CreateCommandQueue(&qd,IID_PPV_ARGS(&q)));
 ComPtr<ID3D12CommandAllocator> a;check(d->CreateCommandAllocator(qd.Type,IID_PPV_ARGS(&a)));ComPtr<ID3D12GraphicsCommandList> l;check(d->CreateCommandList(0,qd.Type,a.Get(),nullptr,IID_PPV_ARGS(&l)));
 std::vector<float> depths(size_t(c.dw)*c.dh,depthValue),motions(size_t(c.mw)*c.mh*2);
 for(size_t i=0;i<motions.size();i+=2){motions[i]=mx;motions[i+1]=my;}
 auto depth=texture(d,l.Get(),c.dw,c.dh,DXGI_FORMAT_R32_FLOAT,depths,1);auto motion=texture(d,l.Get(),c.mw,c.mh,DXGI_FORMAT_R32G32_FLOAT,motions,2);
 constexpr UINT bytes=35*sizeof(UINT);
 auto zero=allocate(d,buffer(bytes),D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);auto out=allocate(d,buffer(bytes,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS),D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_COPY_DEST);auto readback=allocate(d,buffer(bytes),D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
 void* ptr=nullptr;D3D12_RANGE empty{0,0};check(zero->Map(0,&empty,&ptr));std::memset(ptr,0,bytes);zero->Unmap(0,nullptr);l->CopyBufferRegion(out.Get(),0,zero.Get(),0,bytes);transition(l.Get(),out.Get(),D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
 HostLease lease{d,l.Get(),&probe,depth.gpu.Get(),motion.gpu.Get(),out.Get(),c};
 ffxDispatchDescUpscale dispatch{};dispatch.header.type=FFX_API_DISPATCH_DESC_TYPE_UPSCALE;
 dispatch.commandList=l.Get();
 dispatch.depth=ffx_resource(depth.gpu.Get(),c.dw,c.dh,FFX_API_SURFACE_FORMAT_R32_FLOAT);
 dispatch.motionVectors=ffx_resource(motion.gpu.Get(),c.mw,c.mh,FFX_API_SURFACE_FORMAT_R32G32_FLOAT);
 // Non-null distinct color/output handles suffice for the mock original; these
 // are not submitted to a real FSR provider by the fixture.
 dispatch.color.resource=zero.Get();dispatch.output.resource=out.Get();
 dispatch.motionVectorScale.x=c.sx;dispatch.motionVectorScale.y=c.sy;
 lease.expected=&dispatch.header;ffxContext context=&lease;
 std::array<unsigned char,sizeof(dispatch)> before{};std::memcpy(before.data(),&dispatch,sizeof(dispatch));
 require(deckbild::native_probe::forward(original,&context,&dispatch.header,observe,&lease)==FFX_API_RETURN_OK);
 require(!lease.failed&&lease.observations==1&&lease.originalCalls==1);
 require(std::memcmp(before.data(),&dispatch,sizeof(dispatch))==0);
 // Unknown extension must still reach original, but never schedule another probe.
 ffxApiHeader ext{};dispatch.header.pNext=&ext;
 require(deckbild::native_probe::forward(original,&context,&dispatch.header,observe,&lease)==FFX_API_RETURN_OK);
 require(!lease.failed&&lease.observations==1&&lease.originalCalls==2);
 dispatch.header.pNext=nullptr;
 // Unsafe declared state must be rejected without affecting the original.
 dispatch.depth.state=FFX_API_RESOURCE_STATE_UNORDERED_ACCESS;
 require(deckbild::native_probe::forward(original,&context,&dispatch.header,observe,&lease)==FFX_API_RETURN_OK);
 require(!lease.failed&&lease.observations==1&&lease.originalCalls==3);
 transition(l.Get(),out.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);l->CopyBufferRegion(readback.Get(),0,out.Get(),0,bytes);check(l->Close());
 ID3D12CommandList* lists[]={l.Get()};q->ExecuteCommandLists(1,lists);ComPtr<ID3D12Fence> fence;check(d->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence)));check(q->Signal(fence.Get(),1));
 HANDLE event=CreateEventW(nullptr,FALSE,FALSE,nullptr);require(event!=nullptr);
 auto hr=fence->SetEventOnCompletion(1,event);DWORD wait=FAILED(hr)?WAIT_FAILED:WaitForSingleObject(event,15000);CloseHandle(event);check(hr);require(wait==WAIT_OBJECT_0&&fence->GetCompletedValue()==1);
 std::array<UINT,35> result{};D3D12_RANGE range{0,bytes};check(readback->Map(0,&range,&ptr));std::memcpy(result.data(),ptr,bytes);readback->Unmap(0,&empty);return result;
}
int wmain(int argc,wchar_t**argv){
 try {
  require(argc==2);ComPtr<IDXGIFactory4> factory;check(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));ComPtr<IDXGIAdapter> warp;check(factory->EnumWarpAdapter(IID_PPV_ARGS(&warp)));ComPtr<ID3D12Device> device;check(D3D12CreateDevice(warp.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&device)));Probe probe(device.Get(),argv[1]);
  auto v=run(device.Get(),probe,.25f,3,4,{8,8,4,4,8,8,1,1});
  std::array<UINT,35> expected{};expected[0]=expected[1]=expected[2]=64;expected[3+4]=64;expected[19+2]=64;require(v==expected);
  v=run(device.Get(),probe,-1,20000,0,{4,4,8,8,7,5,1,1});expected={};expected[0]=35;require(v==expected);
  v=run(device.Get(),probe,1,1.5f,2,{3,5,7,9,64,64,2,2});expected={};expected[0]=expected[1]=expected[2]=4096;expected[3+15]=4096;expected[19+2]=4096;require(v==expected);
  std::puts("WARP synthetic probe: 3/3 official ABI dispatch + depth/motion histogram fixtures passed; no physical GPU or game qualification");return 0;
 }catch(const std::exception& e){std::fprintf(stderr,"%s\n",e.what());return 1;}
}
