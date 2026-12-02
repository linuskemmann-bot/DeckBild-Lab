"""Deterministic, fail-closed patch of the pinned original D3D12 fixture."""
import sys
from pathlib import Path
src=Path(sys.argv[1]);dst=Path(sys.argv[2]);s=src.read_text(encoding="utf-8")
def replace(old,new):
    global s
    if s.count(old)!=1:raise ValueError("unexpected source anchor: "+old[:100])
    s=s.replace(old,new)
replace('#include <string>','#include <string>\n#include <cwchar>\n#include "deckbild-precompiled.h"')
# Add explicit operation and source-line diagnostics. All text is static C++ source.
replace('void check(HRESULT h){if(FAILED(h))throw std::runtime_error("D3D12 HRESULT "+std::to_string(unsigned(h)));}', '''void checked(HRESULT h,const char* expression,int line){
 if(FAILED(h)){
   std::cerr<<"fixture_fail_line="<<line<<" expression="<<expression<<"\\n";
   throw std::runtime_error("D3D12 HRESULT "+std::to_string(unsigned(h)));
 }
}
#define check(h) checked((h),#h,__LINE__)
static void stage(const char* name){std::cout<<"fixture_stage="<<name<<"\\n";}
struct CompiledShader{const char* name;D3D12_SHADER_BYTECODE sm51,sm50;};
static CompiledShader compiled(const wchar_t* name){
 #define ENTRY(file,id) if(!wcscmp(name,L##file))return {#id,{deckbild_##id##51,sizeof(deckbild_##id##51)},{deckbild_##id##50,sizeof(deckbild_##id##50)}}
 ENTRY("runway-scene-pool.hlsl",pack);
 ENTRY("runway-cnn.hlsl",cnn);
 ENTRY("runway-linear-texture.hlsl",compose);
 ENTRY("runway-texture-read.hlsl",read);
 #undef ENTRY
 throw std::runtime_error("unapproved shader");
}''')
start=s.index('  D3D12_ROOT_SIGNATURE_DESC rd{};rd.NumParameters=3;')
end=s.index('\n }\n void bind',start)
s=s[:start]+'''  const auto code=compiled(name);std::cout<<"fixture_shader="<<code.name<<"\\n";
  stage("serialize_root");
  D3D12_ROOT_SIGNATURE_DESC rd{};rd.NumParameters=3;rd.pParameters=p;ComPtr<ID3DBlob> sig,err;
  check(D3D12SerializeRootSignature(&rd,D3D_ROOT_SIGNATURE_VERSION_1,&sig,&err));Pipe out;
  stage("create_root");check(d->CreateRootSignature(0,sig->GetBufferPointer(),sig->GetBufferSize(),IID_PPV_ARGS(&out.root)));
  D3D12_COMPUTE_PIPELINE_STATE_DESC ps{};ps.pRootSignature=out.root.Get();
  char forced[8]={};DWORD n=GetEnvironmentVariableA("DECKBILD_SHADER_PROFILE",forced,8);
  const bool force50=n==4&&!strcmp(forced,"sm50");
  const bool force51=n==4&&!strcmp(forced,"sm51");
  stage("create_pso");
  HRESULT hr=E_FAIL;
  if(!force50){
    ps.CS=code.sm51;hr=d->CreateComputePipelineState(&ps,IID_PPV_ARGS(&out.ps));
    std::cout<<"fixture_pso_profile=sm51 hr="<<unsigned(hr)<<"\\n";
    if(SUCCEEDED(hr))return out;
    // Do not retry after device loss. Only retry shader-pipeline rejection.
    if(force51||FAILED(d->GetDeviceRemovedReason()))check(hr);
  }
  ps.CS=code.sm50;hr=d->CreateComputePipelineState(&ps,IID_PPV_ARGS(&out.ps));
  std::cout<<"fixture_pso_profile=sm50 hr="<<unsigned(hr)<<"\\n";check(hr);return out;'''+s[end:]
replace('int main(int argc,char** argv){try{','int main(int argc,char** argv){std::cout.setf(std::ios::unitbuf);std::cerr.setf(std::ios::unitbuf);try{\n std::cout<<"fixture_revision=precompiled-dxbc-v1\\n";')
replace(' Fixture t;',' stage("create_device");Fixture t;')
replace(' ctx=provider->create(t.d.Get(),W,H);',' stage("create_context");ctx=provider->create(t.d.Get(),W,H);')
replace(' if(frame){',' std::cout<<"fixture_frame_begin="<<frame<<"\\n";\n stage("reset_list");if(frame){')
replace(' auto color=t.tex(W,H,DXGI_FORMAT_R32G32B32A32_FLOAT',' stage("upload_color");auto color=t.tex(W,H,DXGI_FORMAT_R32G32B32A32_FLOAT')
replace(' auto depth=t.tex(W,H,DXGI_FORMAT_R32_FLOAT',' stage("upload_depth");auto depth=t.tex(W,H,DXGI_FORMAT_R32_FLOAT')
replace(' auto motion=t.tex(W,H,DXGI_FORMAT_R32G32_FLOAT',' stage("upload_motion");auto motion=t.tex(W,H,DXGI_FORMAT_R32G32_FLOAT')
replace('   auto target=t.resource(desc,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);','   stage("bypass_resources");auto target=t.resource(desc,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);')
replace('   req(provider->fn.Dispatch(&ctx,&d.header)==FFX_API_RETURN_OK,"bypass FSR dispatch failed");','   stage("fsr_dispatch");const auto rc=provider->fn.Dispatch(&ctx,&d.header);std::cout<<"direct_fsr_dispatch_rc="<<rc<<"\\n";req(rc==FFX_API_RETURN_OK,"bypass FSR dispatch failed");')
replace('   t.finish();t.save(rb,out+"-bypass.f32");t.debugCheck();','   stage("submit_wait");t.finish();stage("readback");t.save(rb,out+"-bypass.f32");t.debugCheck();')
replace(' const bool gpuHistory=frames>1&&frame>0;',' stage("history");const bool gpuHistory=frames>1&&frame>0;')
replace(' req(accept(current,previous,ev,flags,params),"valid FFX descriptor denied");',' stage("descriptor_validation");req(accept(current,previous,ev,flags,params),"valid FFX descriptor denied");')
replace(' auto packed=t.buffer(',' stage("model_resources");auto packed=t.buffer(')
replace(' t.bind(pack,0,5);',' stage("pack_dispatch");t.bind(pack,0,5);')
replace(' t.bind(cnn,6,8);auto dispatch=',' stage("cnn_dispatch");t.bind(cnn,6,8);auto dispatch=')
replace('   D3D12_FEATURE_DATA_FORMAT_SUPPORT support','   stage("texture_format");D3D12_FEATURE_DATA_FORMAT_SUPPORT support')
replace('     queuedTexture=texture;','     stage("output_resources");queuedTexture=texture;')
replace('     ComposeConstants c{W,H,lp*Ch,direct&&!directOn?0u:1u,params.exposure};','     stage("compose_dispatch");ComposeConstants c{W,H,lp*Ch,direct&&!directOn?0u:1u,params.exposure};')
replace('     const auto rc=provider->fn.Dispatch(&ctx,&candidate.header);','     stage("fsr_dispatch");const auto rc=provider->fn.Dispatch(&ctx,&candidate.header);')
replace('     hr=t.submit();\n     req(hostSlot.Submitted','     stage("submit_wait");hr=t.submit();\n     req(hostSlot.Submitted')
replace('   hr=t.submit();req(lease.ConsumerSubmitted','   stage("submit_wait");hr=t.submit();req(lease.ConsumerSubmitted')
replace('   t.save(queuedRead,out+"-queued-upscale.f32");','   stage("readback");t.save(queuedRead,out+"-queued-upscale.f32");')
replace(' req(provider->fn.DestroyContext(&ctx,nullptr)==FFX_API_RETURN_OK,"context destroy failed");',' stage("destroy_context");req(provider->fn.DestroyContext(&ctx,nullptr)==FFX_API_RETURN_OK,"context destroy failed");')
if 'D3DCompileFromFile(' in s:raise ValueError("runtime shader compilation remains")
dst.write_text(s,encoding="utf-8")
