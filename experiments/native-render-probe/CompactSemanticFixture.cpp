// Isolated WARP qualification of the reusable compact GPU pass.
// All inputs, queues and lifetime proofs originate here, not from Witcher.
#define wmain depth_motion_fixture_main
#include "WarpFixture.cpp"
#undef wmain
#include "CompactSemanticProbe.h"
#include "AdaptiveSemanticSession.h"
#include <iostream>
#include <algorithm>
using namespace deckbild::native_probe;
struct Pipeline {
 ComPtr<ID3D12RootSignature> root;ComPtr<ID3D12PipelineState> pso;
 Pipeline(ID3D12Device* d,const wchar_t* shader){
  D3D12_DESCRIPTOR_RANGE range{};range.RangeType=D3D12_DESCRIPTOR_RANGE_TYPE_SRV;range.NumDescriptors=1;
  D3D12_ROOT_PARAMETER p[3]{};
  p[0].ParameterType=D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;p[0].DescriptorTable.NumDescriptorRanges=1;p[0].DescriptorTable.pDescriptorRanges=&range;
  p[1].ParameterType=D3D12_ROOT_PARAMETER_TYPE_UAV;
  p[2].ParameterType=D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS;p[2].Constants.Num32BitValues=8;
  D3D12_ROOT_SIGNATURE_DESC rd{};rd.NumParameters=3;rd.pParameters=p;
  ComPtr<ID3DBlob> sig,err;
  check(D3D12SerializeRootSignature(&rd,D3D_ROOT_SIGNATURE_VERSION_1,&sig,&err));check(d->CreateRootSignature(0,sig->GetBufferPointer(),sig->GetBufferSize(),IID_PPV_ARGS(&root)));
  ComPtr<ID3DBlob> cs;auto hr=D3DCompileFromFile(shader,nullptr,D3D_COMPILE_STANDARD_FILE_INCLUDE,"main","cs_5_1",D3DCOMPILE_ENABLE_STRICTNESS,0,&cs,&err);
  if(FAILED(hr)&&err)std::fputs(static_cast<const char*>(err->GetBufferPointer()),stderr);check(hr);
  D3D12_COMPUTE_PIPELINE_STATE_DESC ps{};ps.pRootSignature=root.Get();ps.CS={cs->GetBufferPointer(),cs->GetBufferSize()};check(d->CreateComputePipelineState(&ps,IID_PPV_ARGS(&pso)));
 }
};
static std::array<UINT,69> expected(const std::vector<float>& values,const SemanticConfig& c,UINT stride){
 std::array<UINT,69> v{};
 for(UINT y=0;y<c.gridY;++y)for(UINT x=0;x<c.gridX;++x){
  UINT px=((2*x+1)*c.width)/(2*c.gridX),py=((2*y+1)*c.height)/(2*c.gridY);
  ++v[0];
  for(UINT k=0;k<c.channels;++k){
   float a=values[(size_t(py)*c.width+px)*stride+k];if(!std::isfinite(a))continue;
   float b=0;
   if(c.encoding==0){if(a<0||a>1)continue;b=a*16;}
   if(c.encoding==1){if(a< -1||a>1)continue;b=(a+1)*8;}
   if(c.encoding==2){if(a<0||a>65504)continue;b=std::log2(1+a);}
   ++v[1+k];++v[5+k*16+(std::min)(15u,UINT(std::floor(b)))];
  }
 }
 return v;
}
int wmain(int argc,wchar_t**argv){
 try {
  require(argc==2);ComPtr<IDXGIFactory4> factory;check(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));ComPtr<IDXGIAdapter> warp;check(factory->EnumWarpAdapter(IID_PPV_ARGS(&warp)));ComPtr<ID3D12Device> d;check(D3D12CreateDevice(warp.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&d)));
  Pipeline pipeline(d.Get(),argv[1]);
  D3D12_COMMAND_QUEUE_DESC qd{};qd.Type=D3D12_COMMAND_LIST_TYPE_DIRECT;ComPtr<ID3D12CommandQueue> queue,wrong;check(d->CreateCommandQueue(&qd,IID_PPV_ARGS(&queue)));check(d->CreateCommandQueue(&qd,IID_PPV_ARGS(&wrong)));
  ComPtr<ID3D12CommandAllocator> a;check(d->CreateCommandAllocator(qd.Type,IID_PPV_ARGS(&a)));
  ComPtr<ID3D12GraphicsCommandList> l;check(d->CreateCommandList(0,qd.Type,a.Get(),nullptr,IID_PPV_ARGS(&l)));
  constexpr UINT w=257,h=129;std::vector<float> color(size_t(w)*h*4),motion(size_t(w)*h*2);
  for(UINT y=0;y<h;++y)for(UINT x=0;x<w;++x){
   size_t i=size_t(y)*w+x;
   color[4*i]=float(x%5)*.25f;color[4*i+1]=float(y%5)*.25f;
   color[4*i+2]=float((x+y)%5)*.25f;color[4*i+3]=((x+y)%3)?1.f:-1.f;
   motion[2*i]=float(int(x%5)-2)*.5f;motion[2*i+1]=float(int(y%5)-2)*.5f;
  }
  auto tex=texture(d.Get(),l.Get(),w,h,DXGI_FORMAT_R32G32B32A32_FLOAT,color,4);
  auto vectors=texture(d.Get(),l.Get(),w,h,DXGI_FORMAT_R32G32_FLOAT,motion,2);
  check(l->Close());ID3D12CommandList* lists[]={l.Get()};queue->ExecuteCommandLists(1,lists);
  // One reusable slot. Same queue ensures prior uploads precede shader reads.
  CompactSemanticProbe p;require(p.initialize(d.Get(),queue.Get(),pipeline.root.Get(),pipeline.pso.Get()));
  const auto allocated=p.bufferAllocationEstimate();require(allocated>0&&allocated<=1024*1024);
  SemanticLease lease{tex.gpu.Get(),queue.Get(),1,true,true,true};
  SemanticConfig c{w,h,64,64,4,0};SemanticResult result{};
  auto invalid=lease;invalid.stateVerified=false;require(!p.submit(invalid,c));
  invalid=lease;invalid.queue=wrong.Get();require(!p.submit(invalid,c));
  auto bad=c;bad.gridX=65;require(!p.submit(lease,bad));
  require(!p.poll(result));
  for(UINT i=0;i<8;++i){
   const bool vector=i%2!=0;
   lease.source=vector?vectors.gpu.Get():tex.gpu.Get();lease.generation=i+1;
   c={w,h,i%3==0?64u:31u,i%3==0?64u:19u,vector?2u:4u,vector?1u:0u};
   require(p.submit(lease,c));require(!p.submit(lease,c));
   const auto start=GetTickCount64();
   while(!p.poll(result)){
    require(!p.poisoned()&&GetTickCount64()-start<15000);Sleep(1);
   }
   require(result.generation==lease.generation&&result.counters==expected(vector?motion:color,c,vector?2:4));
   require(result.timingValid&&std::isfinite(result.milliseconds())&&result.milliseconds()>=0);
   require(!p.pending()&&!p.poisoned()&&p.bufferAllocationEstimate()==allocated);
   require(!p.submit(lease,c)&&!p.poll(result));
   std::cout<<"COMPACT_SAMPLE {\"schema\":\"compact-semantic-fixture-v1\",\"source\":\"synthetic_warp\",\"generation\":"<<result.generation
    <<",\"grid\":["<<c.gridX<<","<<c.gridY<<"],\"channels\":"<<c.channels<<",\"encoding\":"<<c.encoding
    <<",\"duration_ticks\":"<<result.durationTicks<<",\"timestamp_frequency\":"<<result.timestampFrequency
    <<",\"logical_buffer_bytes\":"<<p.logicalBufferBytes()<<",\"allocation_estimate_bytes\":"<<allocated<<",\"full_texture_copy_bytes\":0,\"counters\":[";
   for(size_t j=0;j<result.counters.size();++j){if(j)std::cout<<",";std::cout<<result.counters[j];}
   std::cout<<"]}\n";
  }
  // Exercise the adaptive session against an actual private GPU slot, not a
  // simulated completion. Virtual monotonic scheduling, real fence/timestamps.
  CompactSemanticProbe adaptive;require(adaptive.initialize(d.Get(),queue.Get(),pipeline.root.Get(),pipeline.pso.Get()));
  AdaptiveSemanticSession session(adaptive);
  SemanticOffer offer{};offer.lease={tex.gpu.Get(),queue.Get(),0,true,true,true};
  offer.role=7;offer.semanticIndex=0;offer.width=w;offer.height=h;offer.channels=4;offer.encoding=0;
  offer.semanticsVerified=true;offer.budgetAvailable=true;
  SemanticMeasurement measured{};
  auto drain=[&](uint64_t t,bool publish){
   const auto start=GetTickCount64();bool got=false;
   while(session.outstanding()){
    got=session.poll(t,measured)||got;
    require(!adaptive.poisoned()&&GetTickCount64()-start<15000);
    if(session.outstanding())Sleep(1);
   }
   require(got==publish);
  };
  require(session.begin(1,0));
  offer.semanticsVerified=false;require(!session.offer(1,0,offer));offer.semanticsVerified=true;
  offer.budgetAvailable=false;require(!session.offer(1,0,offer));offer.budgetAvailable=true;
  require(session.offer(1,0,offer));require(!session.offer(1,0,offer));
  drain(1,true);
  require(measured.session==1&&measured.sequence==1&&measured.role==7&&measured.semanticIndex==0);
  require(measured.config.gridX==16&&measured.config.gridY==16);
  require(measured.result.counters==expected(color,measured.config,4));
  require(measured.allocationEstimate==adaptive.bufferAllocationEstimate());
  session.stop();
  require(session.begin(2,2000));
  require(session.offer(2,2000,offer));
  session.stop();require(!session.begin(3,2001));
  drain(2001,false);
  require(session.begin(3,3000));
  require(!session.offer(2,3000,offer));
  offer.lease.source=vectors.gpu.Get();offer.role=1;offer.semanticIndex=1;offer.channels=2;offer.encoding=1;
  require(session.offer(3,3000,offer));drain(3001,true);
  require(measured.session==3&&measured.sequence==3&&measured.role==1&&measured.semanticIndex==1);
  require(measured.result.counters==expected(motion,measured.config,2));
  session.stop();require(!session.outstanding());
  std::puts("PASS: adaptive GPU session, verified semantic admission, stopped in-flight work drained without publication, next session isolated");
  // Source readback exists only for synthetic parity verification. No readback
  // of source texture is performed by CompactSemanticProbe.
  check(a->Reset());check(l->Reset(a.Get(),nullptr));
  auto desc=tex.gpu->GetDesc();D3D12_PLACED_SUBRESOURCE_FOOTPRINT fp{};UINT rows=0;UINT64 rowBytes=0,bytes=0;d->GetCopyableFootprints(&desc,0,1,0,&fp,&rows,&rowBytes,&bytes);
  auto rb=allocate(d.Get(),buffer(bytes),D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
  transition(l.Get(),tex.gpu.Get(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_SOURCE);
  D3D12_TEXTURE_COPY_LOCATION src{},dst{};src.pResource=tex.gpu.Get();src.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;dst.pResource=rb.Get();dst.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;dst.PlacedFootprint=fp;
  l->CopyTextureRegion(&dst,0,0,0,&src,nullptr);
  transition(l.Get(),tex.gpu.Get(),D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
  check(l->Close());queue->ExecuteCommandLists(1,lists);
  ComPtr<ID3D12Fence> fence;check(d->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence)));check(queue->Signal(fence.Get(),1));
  HANDLE event=CreateEventW(nullptr,FALSE,FALSE,nullptr);require(event!=nullptr);
  auto hr=fence->SetEventOnCompletion(1,event);DWORD wait=FAILED(hr)?WAIT_FAILED:WaitForSingleObject(event,15000);CloseHandle(event);check(hr);require(wait==WAIT_OBJECT_0&&fence->GetCompletedValue()==1);
  void* data=nullptr;D3D12_RANGE r{0,SIZE_T(bytes)},empty{0,0};check(rb->Map(0,&r,&data));
  require(rows==h&&rowBytes==w*4*sizeof(float));
  for(UINT y=0;y<h;++y)require(!std::memcmp(static_cast<char*>(data)+fp.Offset+size_t(y)*fp.Footprint.RowPitch,color.data()+size_t(y)*w*4,size_t(rowBytes)));
  rb->Unmap(0,&empty);
  std::puts("PASS: eight reusable sparse statistics passes, odd grids and typed channels; source bytes unchanged; exact fence retirement; timestamps available; WARP only");
  return 0;
 }catch(const std::exception& e){std::fprintf(stderr,"%s\n",e.what());return 1;}
}
