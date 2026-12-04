// Research-only paired depth/motion sampler on one owner-serialized queue. Never attach to a game here.
// One slot; explicit owner-controlled DIRECT queue and independent command list.
// Source must already be readable, with its producer ordered before submission
// and no unsynchronized write or destruction until this private fence retires.
#pragma once
#include <windows.h>
#include <d3d12.h>
#include <wrl/client.h>
#include <array>
#include <cstdint>
#include <cstring>
#include <cmath>
namespace deckbild::native_probe {
using Microsoft::WRL::ComPtr;
struct PairLease {
 ID3D12Resource* depth=nullptr;
 ID3D12Resource* motion=nullptr;
 ID3D12CommandQueue* queue=nullptr;
 uint64_t generation=0;
 bool stateVerified=false,ownerSerialized=false,lifetimeVerified=false;
 // These flags must come from the actual resource owner, not a tag or a guess.
};
struct PairConfig {
 UINT dw=0,dh=0,mw=0,mh=0,gridX=0,gridY=0;
 float sx=0,sy=0;
};
struct PairResult {
 std::array<UINT,45> counters{};
 uint64_t generation=0;
 uint64_t durationTicks=0,timestampFrequency=0;
 bool timingValid=false;
 double milliseconds() const noexcept {
  return timingValid?1000.0*double(durationTicks)/double(timestampFrequency):0.0;
 }
};
class PairedDepthMotionProbe {
 static constexpr UINT64 CounterBytes=45*sizeof(UINT);
 static constexpr UINT64 TimestampOffset=(CounterBytes+7)&~7ull;
 static constexpr UINT64 ReadbackBytes=TimestampOffset+16;
 ComPtr<ID3D12Device> device_;
 ComPtr<ID3D12CommandQueue> queue_;
 ComPtr<ID3D12RootSignature> root_;
 ComPtr<ID3D12PipelineState> pipeline_;
 ComPtr<ID3D12CommandAllocator> allocator_;
 ComPtr<ID3D12GraphicsCommandList> list_;
 ComPtr<ID3D12DescriptorHeap> heap_;
 ComPtr<ID3D12Resource> zero_,out_,readback_,depth_,motion_;
 ComPtr<ID3D12Fence> fence_;
 ComPtr<ID3D12QueryHeap> timestamps_;
 uint64_t frequency_=0,serial_=0,generation_=0,lastGeneration_=0,allocationBytes_=0;
 bool initialized_=false,pending_=false,poisoned_=false,used_=false;
 static bool sameDevice(ID3D12Device* d,ID3D12DeviceChild* r) noexcept {
  ComPtr<ID3D12Device> owner;ComPtr<IUnknown> a,b;
  return d&&r&&SUCCEEDED(r->GetDevice(IID_PPV_ARGS(&owner)))&&
   SUCCEEDED(d->QueryInterface(IID_PPV_ARGS(&a)))&&SUCCEEDED(owner.As(&b))&&a.Get()==b.Get();
 }
 static bool depthFormat(DXGI_FORMAT f) noexcept {
  return f==DXGI_FORMAT_R32_FLOAT||f==DXGI_FORMAT_R16_FLOAT||f==DXGI_FORMAT_R16_UNORM;
 }
 static bool motionFormat(DXGI_FORMAT f) noexcept {
  return f==DXGI_FORMAT_R32G32_FLOAT||f==DXGI_FORMAT_R16G16_FLOAT||
   f==DXGI_FORMAT_R16G16_SNORM||f==DXGI_FORMAT_R8G8_SNORM;
 }
 bool texture(ID3D12Resource* resource,UINT w,UINT h,bool depth) noexcept {
  if(!sameDevice(device_.Get(),resource)||!w||!h||w>16384||h>16384)return false;
  auto desc=resource->GetDesc();
  if(desc.Dimension!=D3D12_RESOURCE_DIMENSION_TEXTURE2D||desc.Width!=w||desc.Height!=h||
     desc.DepthOrArraySize!=1||desc.MipLevels!=1||desc.SampleDesc.Count!=1||
     (desc.Flags&D3D12_RESOURCE_FLAG_DENY_SHADER_RESOURCE)||
     !(depth?depthFormat(desc.Format):motionFormat(desc.Format)))return false;
  D3D12_FEATURE_DATA_FORMAT_SUPPORT support{desc.Format};
  return SUCCEEDED(device_->CheckFeatureSupport(D3D12_FEATURE_FORMAT_SUPPORT,&support,sizeof(support)))&&
     (support.Support1&D3D12_FORMAT_SUPPORT1_TEXTURE2D)&&(support.Support1&D3D12_FORMAT_SUPPORT1_SHADER_LOAD);
 }
 static bool sameResource(ID3D12Resource* a,ID3D12Resource* b) noexcept {
  ComPtr<IUnknown> x,y;return !a||!b||FAILED(a->QueryInterface(IID_PPV_ARGS(&x)))||
      FAILED(b->QueryInterface(IID_PPV_ARGS(&y)))||x.Get()==y.Get();
 }
 static D3D12_RESOURCE_DESC buffer(UINT64 n,D3D12_RESOURCE_FLAGS flags=D3D12_RESOURCE_FLAG_NONE) noexcept {
  D3D12_RESOURCE_DESC d{};d.Dimension=D3D12_RESOURCE_DIMENSION_BUFFER;d.Width=n;d.Height=1;d.DepthOrArraySize=1;d.MipLevels=1;d.SampleDesc.Count=1;d.Layout=D3D12_TEXTURE_LAYOUT_ROW_MAJOR;d.Flags=flags;return d;
 }
 bool allocate(const D3D12_RESOURCE_DESC& d,D3D12_HEAP_TYPE kind,D3D12_RESOURCE_STATES state,ComPtr<ID3D12Resource>& r) noexcept {
  auto info=device_->GetResourceAllocationInfo(0,1,&d);
  if(!info.SizeInBytes||info.SizeInBytes>1024*1024||allocationBytes_>1024*1024-info.SizeInBytes)return false;
  D3D12_HEAP_PROPERTIES h{};h.Type=kind;h.CreationNodeMask=h.VisibleNodeMask=1;
  if(FAILED(device_->CreateCommittedResource(&h,D3D12_HEAP_FLAG_NONE,&d,state,nullptr,IID_PPV_ARGS(&r))))return false;
  allocationBytes_+=info.SizeInBytes;return true;
 }
 void transition(D3D12_RESOURCE_STATES before,D3D12_RESOURCE_STATES after) noexcept {
  D3D12_RESOURCE_BARRIER b{};b.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;b.Transition.pResource=out_.Get();b.Transition.StateBefore=before;b.Transition.StateAfter=after;b.Transition.Subresource=D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;list_->ResourceBarrier(1,&b);
 }
public:
 PairedDepthMotionProbe()=default;
 PairedDepthMotionProbe(const PairedDepthMotionProbe&)=delete;
 PairedDepthMotionProbe& operator=(const PairedDepthMotionProbe&)=delete;
 // Call outside the render thread, with reviewed compatible root signature/PSO.
 // No allocation during submit. Buffer allocation estimate excludes driver
 // allocator, descriptor, pipeline, query heap and other implementation costs.
 bool initialize(ID3D12Device* d,ID3D12CommandQueue* queue,ID3D12RootSignature* root,ID3D12PipelineState* pipeline) noexcept {
  if(device_||!d||!queue||!root||!pipeline||queue->GetDesc().Type!=D3D12_COMMAND_LIST_TYPE_DIRECT||
     !sameDevice(d,queue)||!sameDevice(d,root)||!sameDevice(d,pipeline))return false;
  device_=d;queue_=queue;root_=root;pipeline_=pipeline;
  if(FAILED(queue->GetTimestampFrequency(&frequency_))||!frequency_)return false;
  if(!allocate(buffer(CounterBytes),D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ,zero_)||
     !allocate(buffer(CounterBytes,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS),D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_COPY_DEST,out_)||
     !allocate(buffer(ReadbackBytes),D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST,readback_))return false;
  void* p=nullptr;D3D12_RANGE empty{0,0};
  if(FAILED(zero_->Map(0,&empty,&p)))return false;
  std::memset(p,0,CounterBytes);zero_->Unmap(0,nullptr);
  D3D12_DESCRIPTOR_HEAP_DESC hd{};hd.Type=D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV;hd.NumDescriptors=2;hd.Flags=D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE;
  D3D12_QUERY_HEAP_DESC qh{};qh.Type=D3D12_QUERY_HEAP_TYPE_TIMESTAMP;qh.Count=2;
  if(FAILED(device_->CreateDescriptorHeap(&hd,IID_PPV_ARGS(&heap_)))||
     FAILED(device_->CreateQueryHeap(&qh,IID_PPV_ARGS(&timestamps_)))||
     FAILED(device_->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence_)))||
     FAILED(device_->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT,IID_PPV_ARGS(&allocator_)))||
     FAILED(device_->CreateCommandList(0,D3D12_COMMAND_LIST_TYPE_DIRECT,allocator_.Get(),nullptr,IID_PPV_ARGS(&list_)))||
     FAILED(list_->Close()))return false;
  initialized_=true;return true;
 }
 uint64_t bufferAllocationEstimate()const noexcept{return allocationBytes_;}
 static constexpr UINT64 logicalBufferBytes() noexcept{return CounterBytes*2+ReadbackBytes;}
 bool pending()const noexcept{return pending_;}
 bool poisoned()const noexcept{return poisoned_;}
 // Must be called under the owner's serialization of queue submission, at a
 // verified boundary. Never transitions or writes the source, never touches
 // the host's command list, and never submits if one earlier slot is pending.
 bool submit(const PairLease& lease,const PairConfig& c) noexcept {
  if(!initialized_||pending_||poisoned_||!lease.stateVerified||!lease.ownerSerialized||!lease.lifetimeVerified||
     !lease.generation||lease.generation<=lastGeneration_||lease.queue!=queue_.Get()||
     !texture(lease.depth,c.dw,c.dh,true)||!texture(lease.motion,c.mw,c.mh,false)||
     sameResource(lease.depth,lease.motion)||!c.gridX||!c.gridY||c.gridX>64||c.gridY>64||
     c.gridX>c.dw||c.gridY>c.dh||c.gridX>c.mw||c.gridY>c.mh||
     !std::isfinite(c.sx)||!std::isfinite(c.sy)||std::abs(c.sx)>16384||std::abs(c.sy)>16384||
     c.sx==0||c.sy==0||serial_>=UINT64_MAX-1)return false;
  if(FAILED(allocator_->Reset())||FAILED(list_->Reset(allocator_.Get(),nullptr))){poisoned_=true;return false;}
  depth_=lease.depth;motion_=lease.motion;generation_=lease.generation;lastGeneration_=generation_;
  D3D12_SHADER_RESOURCE_VIEW_DESC srv{};srv.ViewDimension=D3D12_SRV_DIMENSION_TEXTURE2D;srv.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;srv.Texture2D.MipLevels=1;
  auto handle=heap_->GetCPUDescriptorHandleForHeapStart();
  srv.Format=depth_->GetDesc().Format;device_->CreateShaderResourceView(depth_.Get(),&srv,handle);
  handle.ptr+=device_->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV);
  srv.Format=motion_->GetDesc().Format;device_->CreateShaderResourceView(motion_.Get(),&srv,handle);
  if(used_)transition(D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_COPY_DEST);
  list_->CopyBufferRegion(out_.Get(),0,zero_.Get(),0,CounterBytes);
  transition(D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
  ID3D12DescriptorHeap* heaps[]={heap_.Get()};
  list_->SetDescriptorHeaps(1,heaps);list_->SetComputeRootSignature(root_.Get());list_->SetPipelineState(pipeline_.Get());
  list_->SetComputeRootDescriptorTable(0,heap_->GetGPUDescriptorHandleForHeapStart());list_->SetComputeRootUnorderedAccessView(1,out_->GetGPUVirtualAddress());
  static_assert(sizeof(PairConfig)==32);
  list_->SetComputeRoot32BitConstants(2,8,&c,0);
  list_->EndQuery(timestamps_.Get(),D3D12_QUERY_TYPE_TIMESTAMP,0);
  list_->Dispatch((c.gridX+7)/8,(c.gridY+7)/8,1);
  // Transition orders histogram writes before copies; timestamps surround
  // dispatch + its completion barrier, not total game/frame time.
  transition(D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);
  list_->EndQuery(timestamps_.Get(),D3D12_QUERY_TYPE_TIMESTAMP,1);
  list_->CopyBufferRegion(readback_.Get(),0,out_.Get(),0,CounterBytes);
  list_->ResolveQueryData(timestamps_.Get(),D3D12_QUERY_TYPE_TIMESTAMP,0,2,readback_.Get(),TimestampOffset);
  if(FAILED(list_->Close())){poisoned_=true;depth_.Reset();motion_.Reset();return false;}
  ID3D12CommandList* lists[]={list_.Get()};
  pending_=true;used_=true;++serial_;
  queue_->ExecuteCommandLists(1,lists);
  if(FAILED(queue_->Signal(fence_.Get(),serial_))){poisoned_=true;return false;}
  return true;
 }
 // Only poll from the serialized owner. Never waits. If submission or device
 // retirement cannot be proven, retain the slot until verified teardown.
 bool poll(PairResult& result) noexcept {
  if(!pending_||poisoned_)return false;
  auto completed=fence_->GetCompletedValue();
  if(completed==UINT64_MAX){poisoned_=true;return false;}
  if(completed!=serial_)return false;
  PairResult r{};void* p=nullptr;D3D12_RANGE range{0,SIZE_T(ReadbackBytes)},empty{0,0};
  if(FAILED(readback_->Map(0,&range,&p))){poisoned_=true;return false;}
  std::memcpy(r.counters.data(),p,CounterBytes);
  uint64_t times[2]{};std::memcpy(times,static_cast<char*>(p)+TimestampOffset,sizeof(times));
  readback_->Unmap(0,&empty);
  r.generation=generation_;r.timestampFrequency=frequency_;
  r.timingValid=times[1]>=times[0]&&frequency_>0;
  if(r.timingValid)r.durationTicks=times[1]-times[0];
  depth_.Reset();motion_.Reset();pending_=false;result=r;return true;
 }
 // A poisoned or abandoned submitted slot has no safe retirement proof.
 // Quarantine the bounded owned objects through process lifetime in this case.
 ~PairedDepthMotionProbe(){
  if(pending_){
   (void)device_.Detach();(void)queue_.Detach();(void)root_.Detach();(void)pipeline_.Detach();
   (void)allocator_.Detach();(void)list_.Detach();(void)heap_.Detach();(void)zero_.Detach();
   (void)out_.Detach();(void)readback_.Detach();(void)depth_.Detach();(void)motion_.Detach();
   (void)fence_.Detach();(void)timestamps_.Detach();
  }
 }
 // The owning host must not destroy an unretired slot. The private command
 // objects and source reference are retained through every pending/poisoned
 // state until the owner establishes retirement or device teardown.
};
}
