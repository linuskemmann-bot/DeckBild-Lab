// Research-only snapshot recorder: explicit host ownership required.
// Never changes root signatures, descriptor heaps, pipelines, or draw state.
#pragma once
#include <d3d12.h>
#include <wrl/client.h>
#include "NativeDispatchProbe.h"
namespace deckbild::native_probe {
using Microsoft::WRL::ComPtr;
struct CopyLease {
 ID3D12Device* device=nullptr;
 ID3D12GraphicsCommandList* list=nullptr;
 ID3D12Resource* depth=nullptr;
 ID3D12Resource* motion=nullptr;
 // These must originate from the host's actual state/lifetime tracker,
 // not just the provider's declared descriptor or guessed texture roles.
 bool stateVerified=false;
 bool listOwned=false;
 bool lifetimeVerified=false;
 bool submissionTracked=false;
};
inline D3D12_RESOURCE_STATES state(uint32_t s) noexcept {
 return s==FFX_API_RESOURCE_STATE_COMPUTE_READ?D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE:
 s==FFX_API_RESOURCE_STATE_PIXEL_COMPUTE_READ?
 static_cast<D3D12_RESOURCE_STATES>(D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE|D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE):
 D3D12_RESOURCE_STATE_COMMON;
}
inline void barrier(ID3D12GraphicsCommandList* l,ID3D12Resource* r,D3D12_RESOURCE_STATES a,D3D12_RESOURCE_STATES b) noexcept {
 D3D12_RESOURCE_BARRIER v{};v.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;v.Transition.pResource=r;v.Transition.StateBefore=a;v.Transition.StateAfter=b;v.Transition.Subresource=D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;l->ResourceBarrier(1,&v);
}
struct Snapshot {
 ComPtr<ID3D12Resource> depth,motion;
 // Retain original resources until owner proves GPU retirement. No raw readback.
 ComPtr<ID3D12Resource> sourceDepth,sourceMotion;
 bool recorded=false;
 bool retired=false;
 static bool sameDevice(ID3D12Device* d,ID3D12DeviceChild* r) noexcept {
  ComPtr<ID3D12Device> owner;ComPtr<IUnknown> a,b;
  return d&&r&&SUCCEEDED(r->GetDevice(IID_PPV_ARGS(&owner)))&&
   SUCCEEDED(d->QueryInterface(IID_PPV_ARGS(&a)))&&SUCCEEDED(owner.As(&b))&&a.Get()==b.Get();
 }
 static bool compatible(const FfxApiResource& api,const D3D12_RESOURCE_DESC& d,DXGI_FORMAT format,uint32_t sdk) noexcept {
  return api.description.format==sdk&&d.Dimension==D3D12_RESOURCE_DIMENSION_TEXTURE2D&&d.Format==format&&
   d.Width==api.description.width&&d.Height==api.description.height&&d.DepthOrArraySize==1&&d.MipLevels==1&&
   d.SampleDesc.Count==1&&d.Layout==D3D12_TEXTURE_LAYOUT_UNKNOWN&&d.Flags==D3D12_RESOURCE_FLAG_NONE&&
   d.Width<=4096&&d.Height<=4096;
 }
 static bool make(ID3D12Device* device,D3D12_RESOURCE_DESC desc,ComPtr<ID3D12Resource>& result) noexcept {
  D3D12_HEAP_PROPERTIES h{};h.Type=D3D12_HEAP_TYPE_DEFAULT;h.CreationNodeMask=h.VisibleNodeMask=1;
  return SUCCEEDED(device->CreateCommittedResource(&h,D3D12_HEAP_FLAG_NONE,&desc,D3D12_RESOURCE_STATE_COPY_DEST,nullptr,IID_PPV_ARGS(&result)));
 }
 bool capture(const DispatchInputs& in,const CopyLease& lease) noexcept {
  if(recorded||!lease.stateVerified||!lease.listOwned||!lease.lifetimeVerified||!lease.submissionTracked||
   !lease.device||!lease.list||!lease.depth||!lease.motion||!in.depth||!in.motion||
   in.commandList!=lease.list||in.depth->resource!=lease.depth||in.motion->resource!=lease.motion||
   lease.depth==lease.motion||lease.list->GetType()!=D3D12_COMMAND_LIST_TYPE_DIRECT||
   !sameDevice(lease.device,lease.depth)||!sameDevice(lease.device,lease.motion)||!sameDevice(lease.device,lease.list))return false;
  auto ds=state(in.depth->state),ms=state(in.motion->state);
  auto dd=lease.depth->GetDesc(),md=lease.motion->GetDesc();
  if(ds==D3D12_RESOURCE_STATE_COMMON||ms==D3D12_RESOURCE_STATE_COMMON||
   !compatible(*in.depth,dd,DXGI_FORMAT_R32_FLOAT,FFX_API_SURFACE_FORMAT_R32_FLOAT)||
   !compatible(*in.motion,md,DXGI_FORMAT_R32G32_FLOAT,FFX_API_SURFACE_FORMAT_R32G32_FLOAT))return false;
  // Bound allocation and do all fallible work before recording any commands.
  if(dd.Width*dd.Height*4+md.Width*md.Height*8>24ull*1024*1024)return false;
  ComPtr<ID3D12Resource> a,b;
  if(!make(lease.device,dd,a)||!make(lease.device,md,b))return false;
  sourceDepth=lease.depth;sourceMotion=lease.motion;depth=a;motion=b;
  barrier(lease.list,sourceDepth.Get(),ds,D3D12_RESOURCE_STATE_COPY_SOURCE);
  lease.list->CopyResource(depth.Get(),sourceDepth.Get());
  barrier(lease.list,sourceDepth.Get(),D3D12_RESOURCE_STATE_COPY_SOURCE,ds);
  barrier(lease.list,sourceMotion.Get(),ms,D3D12_RESOURCE_STATE_COPY_SOURCE);
  lease.list->CopyResource(motion.Get(),sourceMotion.Get());
  barrier(lease.list,sourceMotion.Get(),D3D12_RESOURCE_STATE_COPY_SOURCE,ms);
  barrier(lease.list,depth.Get(),D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
  barrier(lease.list,motion.Get(),D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
  recorded=true;return true;
 }
 // Only valid with fence/value bound by the owner to this exact submission.
 bool retire(ID3D12Fence* ownerFence,UINT64 submittedValue) noexcept {
  if(!recorded||!ownerFence||submittedValue==0)return false;
  auto done=ownerFence->GetCompletedValue();
  if(done==UINT64_MAX||done<submittedValue)return false;
  retired=true;sourceDepth.Reset();sourceMotion.Reset();return true;
 }
};
}
