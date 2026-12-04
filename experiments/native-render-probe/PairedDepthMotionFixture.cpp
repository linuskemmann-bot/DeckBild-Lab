// Real D3D12/WARP paired sampling with owned textures and an explicit fence.
#define wmain old_fixture_main
#include "WarpFixture.cpp"
#undef wmain
#include "PairedDepthMotionProbe.h"
#include <iostream>
#include <limits>
using namespace deckbild::native_probe;
int wmain(int argc,wchar_t**argv){
 try {
  require(argc==2);ComPtr<IDXGIFactory4> factory;check(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));
  ComPtr<IDXGIAdapter> warp;check(factory->EnumWarpAdapter(IID_PPV_ARGS(&warp)));
  ComPtr<ID3D12Device> d;check(D3D12CreateDevice(warp.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&d)));
  Probe pipeline(d.Get(),argv[1]);
  D3D12_COMMAND_QUEUE_DESC qd{};qd.Type=D3D12_COMMAND_LIST_TYPE_DIRECT;
  ComPtr<ID3D12CommandQueue> q,wrong;check(d->CreateCommandQueue(&qd,IID_PPV_ARGS(&q)));check(d->CreateCommandQueue(&qd,IID_PPV_ARGS(&wrong)));
  ComPtr<ID3D12CommandAllocator> a;check(d->CreateCommandAllocator(qd.Type,IID_PPV_ARGS(&a)));
  ComPtr<ID3D12GraphicsCommandList> l;check(d->CreateCommandList(0,qd.Type,a.Get(),nullptr,IID_PPV_ARGS(&l)));
  // Distinct odd extents and actual signed motion scale; constant and invalid
  // fields are chosen to make exact quantization/histogram assertions possible.
  constexpr UINT dw=97,dh=65,mw=53,mh=33;
  std::vector<float> z(dw*dh,.25f),v(mw*mh*2);
  for(size_t i=0;i<v.size();i+=2){v[i]=1.5f;v[i+1]=2.f;}
  std::vector<float> badz(dw*dh,-1.f),badv(mw*mh*2,20000.f);
  auto dep=texture(d.Get(),l.Get(),dw,dh,DXGI_FORMAT_R32_FLOAT,z,1);
  auto mot=texture(d.Get(),l.Get(),mw,mh,DXGI_FORMAT_R32G32_FLOAT,v,2);
  auto invalidDepth=texture(d.Get(),l.Get(),dw,dh,DXGI_FORMAT_R32_FLOAT,badz,1);
  auto invalidMotion=texture(d.Get(),l.Get(),mw,mh,DXGI_FORMAT_R32G32_FLOAT,badv,2);
  check(l->Close());ID3D12CommandList* lists[]={l.Get()};q->ExecuteCommandLists(1,lists);
  PairedDepthMotionProbe p;require(p.initialize(d.Get(),q.Get(),pipeline.root.Get(),pipeline.pipeline.Get()));
  PairConfig c{dw,dh,mw,mh,16,16,2,-2};
  PairLease lease{dep.gpu.Get(),mot.gpu.Get(),q.Get(),1,true,true,true};
  auto bad=lease;bad.stateVerified=false;require(!p.submit(bad,c));
  bad=lease;bad.queue=wrong.Get();require(!p.submit(bad,c));
  bad=lease;bad.motion=dep.gpu.Get();require(!p.submit(bad,c));
  auto badc=c;badc.sx=std::numeric_limits<float>::quiet_NaN();require(!p.submit(lease,badc));
  require(p.bufferAllocationEstimate()>0&&p.bufferAllocationEstimate()<=1024*1024);
  auto run=[&](UINT64 gen,bool invalid){
   lease.generation=gen;lease.depth=invalid?invalidDepth.gpu.Get():dep.gpu.Get();
   lease.motion=invalid?invalidMotion.gpu.Get():mot.gpu.Get();
   require(p.submit(lease,c));require(!p.submit(lease,c));PairResult r{};
   auto start=GetTickCount64();while(!p.poll(r)){require(!p.poisoned()&&GetTickCount64()-start<15000);Sleep(1);}
   require(r.generation==gen&&r.timingValid&&r.timestampFrequency>0);
   std::array<UINT,45> expected{};expected[0]=256;
   if(!invalid){
    expected[1]=expected[2]=expected[3]=256;expected[4]=256*16384;expected[5]=256*160;
    expected[6]=16384;expected[7]=65535-16384;expected[8]=160;
    expected[9+4]=256;expected[25+2]=256;
    expected[41]=256*96;expected[44]=256*128;
   }
   require(r.counters==expected);require(!p.pending()&&!p.submit(lease,c));
   std::cout<<"PAIRED_GPU {\"schema\":\"paired-depth-motion-gpu-v1\",\"source\":\"synthetic_warp\",\"generation\":"<<gen
     <<",\"grid\":[16,16],\"depth_size\":[97,65],\"motion_size\":[53,33],\"motion_scale\":[2,-2],\"ticks\":"<<r.durationTicks<<",\"frequency\":"<<r.timestampFrequency
     <<",\"logical_bytes\":"<<p.logicalBufferBytes()<<",\"allocated_bytes\":"<<p.bufferAllocationEstimate()<<",\"counters\":[";
   for(size_t i=0;i<r.counters.size();++i){if(i)std::cout<<",";std::cout<<r.counters[i];}std::cout<<"]}\n";
  };
  run(1,false);run(2,true);run(3,false);
  std::puts("PASS: actual paired depth and signed pixel-motion statistics, invalid-value rejection, fence completion and reusable slot");
  return 0;
 }catch(const std::exception& e){std::fprintf(stderr,"%s\n",e.what());return 1;}
}
