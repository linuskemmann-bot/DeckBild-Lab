"""Instrument the hardware-qualified precompiled fixture without changing shaders."""
import sys
from pathlib import Path
src,dst=map(Path,sys.argv[1:]);s=src.read_text(encoding="utf-8")
def rep(a,b):
    global s
    if s.count(a)!=1:raise ValueError("anchor: "+a[:100])
    s=s.replace(a,b)
rep(' std::vector<Res> keep;', ''' std::vector<Res> keep;
 ComPtr<ID3D12QueryHeap> timingHeap;Res timingRead;UINT64 timingFrequency=0;
 void enableTiming(){
   D3D12_QUERY_HEAP_DESC desc{};desc.Type=D3D12_QUERY_HEAP_TYPE_TIMESTAMP;desc.Count=4;
   check(d->CreateQueryHeap(&desc,IID_PPV_ARGS(&timingHeap)));
   timingRead=buffer(4*sizeof(UINT64),D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
   check(q->GetTimestampFrequency(&timingFrequency));req(timingFrequency>0,"timestamp frequency");
 }
 void mark(UINT n){if(timingHeap)l->EndQuery(timingHeap.Get(),D3D12_QUERY_TYPE_TIMESTAMP,n);}
 void resolveTiming(){if(timingHeap)l->ResolveQueryData(timingHeap.Get(),D3D12_QUERY_TYPE_TIMESTAMP,0,4,timingRead.Get(),0);}
 void reportTiming(UINT frame){
   if(!timingHeap)return;
   void* ptr=nullptr;D3D12_RANGE read{0,4*sizeof(UINT64)};check(timingRead->Map(0,&read,&ptr));
   UINT64 t[4];std::memcpy(t,ptr,sizeof(t));D3D12_RANGE no{0,0};timingRead->Unmap(0,&no);
   req(t[0]<=t[1]&&t[1]<=t[2]&&t[2]<=t[3]&&t[2]>t[0],"invalid GPU timestamps");
   std::cout<<"gpu_timing_frame="<<frame<<" frequency="<<timingFrequency<<" model_ticks="<<t[1]-t[0]<<" fsr_ticks="<<t[2]-t[1]<<" readback_ticks="<<t[3]-t[2]<<" total_ticks="<<t[3]-t[0]<<"\\n";
 }''')
# Cache PSOs across frames. Same shader name, root ABI, and chosen profile;
# cached objects retained for fixture lifetime, immutable after creation.
rep(' struct Pipe{ComPtr<ID3D12RootSignature> root;ComPtr<ID3D12PipelineState> ps;};',''' struct Pipe{ComPtr<ID3D12RootSignature> root;ComPtr<ID3D12PipelineState> ps;};
 struct CacheEntry{std::wstring name;UINT srvs,uavs,constants;Pipe pipe;};
 std::vector<CacheEntry> pipeCache;''')
rep('  const auto code=compiled(name);','''  if(timingHeap)for(const auto& item:pipeCache)
    if(item.name==name&&item.srvs==srvs&&item.uavs==uavs&&item.constants==constants)return item.pipe;
  const auto code=compiled(name);''')
rep('    if(SUCCEEDED(hr))return out;','    if(SUCCEEDED(hr)){if(timingHeap)pipeCache.push_back({name,srvs,uavs,constants,out});return out;}')
rep('check(hr);return out;\n }\n void bind','check(hr);if(timingHeap)pipeCache.push_back({name,srvs,uavs,constants,out});return out;\n }\n void bind')
rep(' req(W>=4&&H>=4&&W<=128&&H<=128,"fixture bounds");',''' char flag[8]={};bool timed=GetEnvironmentVariableA("DECKBILD_FSR_TIMING",flag,8)==1&&flag[0]=='1';
 req(W>=4&&H>=4&&((W<=128&&H<=128)||(timed&&((W==320&&H==200)||(W==640&&H==400)||(W==560&&H==540)||(W==800&&H==450)))),"fixture bounds");
 req(!timed||(direct&&(sameList||directBypass)&&frames==6&&W%2==0&&H%2==0),"timing route");''')
rep(' stage("create_device");Fixture t;',' stage("create_device");Fixture t;if(timed)t.enableTiming();')
# Same queue only. Start timing after texture uploads and before pack.
rep(' stage("pack_dispatch");t.bind(pack,0,5);',' stage("pack_dispatch");t.mark(0);t.bind(pack,0,5);')
rep('   stage("fsr_dispatch");const auto rc=provider->fn.Dispatch(&ctx,&d.header);','   t.mark(0);t.mark(1);stage("fsr_dispatch");const auto rc=provider->fn.Dispatch(&ctx,&d.header);')
rep('req(rc==FFX_API_RETURN_OK,"bypass FSR dispatch failed");','req(rc==FFX_API_RETURN_OK,"bypass FSR dispatch failed");t.mark(2);')
rep('   stage("submit_wait");t.finish();stage("readback");','   t.mark(3);t.resolveTiming();stage("submit_wait");t.finish();t.reportTiming(frame);stage("readback");')
rep('     stage("fsr_dispatch");const auto rc=provider->fn.Dispatch(&ctx,&candidate.header);','     t.mark(1);stage("fsr_dispatch");const auto rc=provider->fn.Dispatch(&ctx,&candidate.header);')
rep('   }else\n#endif\n   {t.bind(upscale','     t.mark(2);\n   }else\n#endif\n   {t.bind(upscale')
rep('     stage("submit_wait");hr=t.submit();','     t.mark(3);t.resolveTiming();stage("submit_wait");hr=t.submit();')
rep('     check(hr);t.wait();\n     req(hostSlot.Retire()','     check(hr);t.wait();t.reportTiming(frame);\n     req(hostSlot.Retire()')
rep(' req(provider->fn.DestroyContext(&ctx,nullptr)==FFX_API_RETURN_OK',' req(provider->fn.DestroyContext(&ctx,nullptr)==FFX_API_RETURN_OK') if False else None
rep(' std::cout<<"sequence_contexts=1 completed_frames="',' if(timed)std::cout<<"gpu_timing_cache_entries="<<t.pipeCache.size()<<"\\n";\n std::cout<<"sequence_contexts=1 completed_frames="')
dst.write_text(s,encoding="utf-8")
