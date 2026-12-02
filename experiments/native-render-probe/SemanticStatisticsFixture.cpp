// GPU semantic histogram fixture, using only private synthetic D3D12 resources.
#define wmain depth_motion_fixture_main
#include "WarpFixture.cpp"
#undef wmain
#include <iostream>
#include <limits>
struct SemanticProbe {
 ComPtr<ID3D12RootSignature> root;ComPtr<ID3D12PipelineState> pipeline;
 explicit SemanticProbe(ID3D12Device* d,const wchar_t* shader){
  D3D12_DESCRIPTOR_RANGE range{};range.RangeType=D3D12_DESCRIPTOR_RANGE_TYPE_SRV;range.NumDescriptors=1;
  D3D12_ROOT_PARAMETER p[3]{};
  p[0].ParameterType=D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;p[0].DescriptorTable.NumDescriptorRanges=1;p[0].DescriptorTable.pDescriptorRanges=&range;
  p[1].ParameterType=D3D12_ROOT_PARAMETER_TYPE_UAV;
  p[2].ParameterType=D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS;p[2].Constants.Num32BitValues=8;
  D3D12_ROOT_SIGNATURE_DESC rd{};rd.NumParameters=3;rd.pParameters=p;
  ComPtr<ID3DBlob> sig,err;check(D3D12SerializeRootSignature(&rd,D3D_ROOT_SIGNATURE_VERSION_1,&sig,&err));check(d->CreateRootSignature(0,sig->GetBufferPointer(),sig->GetBufferSize(),IID_PPV_ARGS(&root)));
  ComPtr<ID3DBlob> cs;auto hr=D3DCompileFromFile(shader,nullptr,D3D_COMPILE_STANDARD_FILE_INCLUDE,"main","cs_5_1",D3DCOMPILE_ENABLE_STRICTNESS,0,&cs,&err);
  if(FAILED(hr)&&err)std::fputs(static_cast<const char*>(err->GetBufferPointer()),stderr);check(hr);
  D3D12_COMPUTE_PIPELINE_STATE_DESC ps{};ps.pRootSignature=root.Get();ps.CS={cs->GetBufferPointer(),cs->GetBufferSize()};check(d->CreateComputePipelineState(&ps,IID_PPV_ARGS(&pipeline)));
 }
};
static std::array<UINT,69> runSemantic(ID3D12Device* d,SemanticProbe& p,const std::array<float,4>& value,UINT channels,UINT encoding){
 constexpr UINT w=16,h=16,g=64,bytes=69*sizeof(UINT);
 D3D12_COMMAND_QUEUE_DESC qd{};qd.Type=D3D12_COMMAND_LIST_TYPE_DIRECT;ComPtr<ID3D12CommandQueue> q;check(d->CreateCommandQueue(&qd,IID_PPV_ARGS(&q)));
 ComPtr<ID3D12CommandAllocator> a;check(d->CreateCommandAllocator(qd.Type,IID_PPV_ARGS(&a)));
 ComPtr<ID3D12GraphicsCommandList> l;check(d->CreateCommandList(0,qd.Type,a.Get(),nullptr,IID_PPV_ARGS(&l)));
 std::vector<float> values;for(UINT i=0;i<w*h;++i)values.insert(values.end(),value.begin(),value.end());
 auto tex=texture(d,l.Get(),w,h,DXGI_FORMAT_R32G32B32A32_FLOAT,values,4);
 auto zero=allocate(d,buffer(bytes),D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
 auto out=allocate(d,buffer(bytes,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS),D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_COPY_DEST);
 auto rb=allocate(d,buffer(bytes),D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
 void* data=nullptr;D3D12_RANGE empty{0,0};check(zero->Map(0,&empty,&data));std::memset(data,0,bytes);zero->Unmap(0,nullptr);
 l->CopyBufferRegion(out.Get(),0,zero.Get(),0,bytes);transition(l.Get(),out.Get(),D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
 D3D12_DESCRIPTOR_HEAP_DESC hd{};hd.Type=D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV;hd.NumDescriptors=1;hd.Flags=D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE;
 ComPtr<ID3D12DescriptorHeap> descriptors;check(d->CreateDescriptorHeap(&hd,IID_PPV_ARGS(&descriptors)));
 D3D12_SHADER_RESOURCE_VIEW_DESC srv{};srv.Format=DXGI_FORMAT_R32G32B32A32_FLOAT;srv.ViewDimension=D3D12_SRV_DIMENSION_TEXTURE2D;srv.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;srv.Texture2D.MipLevels=1;
 d->CreateShaderResourceView(tex.gpu.Get(),&srv,descriptors->GetCPUDescriptorHandleForHeapStart());
 ID3D12DescriptorHeap* heaps[]={descriptors.Get()};l->SetDescriptorHeaps(1,heaps);l->SetComputeRootSignature(p.root.Get());l->SetPipelineState(p.pipeline.Get());l->SetComputeRootDescriptorTable(0,descriptors->GetGPUDescriptorHandleForHeapStart());l->SetComputeRootUnorderedAccessView(1,out->GetGPUVirtualAddress());
 UINT constants[8]={w,h,g,g,channels,encoding,0,0};l->SetComputeRoot32BitConstants(2,8,constants,0);l->Dispatch(g/8,g/8,1);
 transition(l.Get(),out.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);l->CopyBufferRegion(rb.Get(),0,out.Get(),0,bytes);check(l->Close());
 ID3D12CommandList* lists[]={l.Get()};q->ExecuteCommandLists(1,lists);ComPtr<ID3D12Fence> fence;check(d->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence)));check(q->Signal(fence.Get(),1));
 HANDLE event=CreateEventW(nullptr,FALSE,FALSE,nullptr);require(event!=nullptr);auto hr=fence->SetEventOnCompletion(1,event);DWORD wait=FAILED(hr)?WAIT_FAILED:WaitForSingleObject(event,15000);CloseHandle(event);check(hr);require(wait==WAIT_OBJECT_0&&fence->GetCompletedValue()==1);
 std::array<UINT,69> result{};D3D12_RANGE range{0,bytes};check(rb->Map(0,&range,&data));std::memcpy(result.data(),data,bytes);rb->Unmap(0,&empty);return result;
}
int wmain(int argc,wchar_t**argv){
 try {
  require(argc==2);ComPtr<IDXGIFactory4> factory;check(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));ComPtr<IDXGIAdapter> warp;check(factory->EnumWarpAdapter(IID_PPV_ARGS(&warp)));ComPtr<ID3D12Device> device;check(D3D12CreateDevice(warp.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&device)));SemanticProbe p(device.Get(),argv[1]);
  struct Case {unsigned role,channels,encoding;std::array<float,4> values;std::array<int,4> bins;};
  float nan=std::numeric_limits<float>::quiet_NaN(),inf=std::numeric_limits<float>::infinity();
  const Case cases[]={
   {7,3,0,{.25f,.5f,1,0},{4,8,15,-1}}, // albedo
   {5,3,1,{-1,0,1,0},{0,8,15,-1}}, // decoded signed normals
   {6,1,0,{.75f,0,0,0},{12,-1,-1,-1}}, // roughness
   {14,4,0,{.125f,.5f,.875f,.25f},{2,8,14,4}}, // encoded normal/roughness
   {12,3,2,{0,7,15,0},{0,3,4,-1}}, // emissive HDR
   {36,1,0,{.5f,0,0,0},{8,-1,-1,-1}}, // reactive
   {7,4,0,{nan,inf,-1,2},{-1,-1,-1,-1}}, // reject invalid
  };
  for(auto& c:cases){
   auto actual=runSemantic(device.Get(),p,c.values,c.channels,c.encoding);std::array<UINT,69> expected{};expected[0]=4096;
   for(unsigned i=0;i<c.channels;++i)if(c.bins[i]>=0){expected[1+i]=4096;expected[5+i*16+c.bins[i]]=4096;}
   require(actual==expected);
   std::cout<<"SEMANTIC_GPU {\"schema\":\"semantic-channel-histogram-v1\",\"source\":\"synthetic_warp\",\"role\":"<<c.role<<",\"channels\":"<<c.channels<<",\"encoding\":"<<c.encoding<<",\"size\":[16,16],\"grid\":[64,64],\"counters\":[";
   for(size_t i=0;i<actual.size();++i){if(i)std::cout<<",";std::cout<<actual[i];}std::cout<<"]}\n";
  }
  std::puts("PASS: seven material/lighting GPU channel histograms match independent expected counters; isolated WARP only");
  return 0;
 }catch(const std::exception& e){std::fprintf(stderr,"%s\n",e.what());return 1;}
}
