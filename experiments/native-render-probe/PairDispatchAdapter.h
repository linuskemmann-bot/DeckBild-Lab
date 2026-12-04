// Research-only bridge between the original FFX dispatch and paired GPU sampler.
// The true owner supplies the exact current resources, queue and proofs. This
// is not a game hook or an inference of queue/state ownership from a descriptor.
#pragma once
#include <algorithm>
#include "NativeDispatchProbe.h"
#include "PairedDepthMotionProbe.h"
namespace deckbild::native_probe {
struct PairDispatchOffer {
 PairLease lease{};
 ID3D12GraphicsCommandList* callerList=nullptr;
 unsigned grid=16;
};
inline bool submitDispatchPair(PairedDepthMotionProbe& probe,
 const ffxDispatchDescHeader* desc,const PairDispatchOffer& o) noexcept {
 DispatchInputs in{};
 if(!inputs(desc,in)||!o.callerList||in.commandList!=o.callerList||
    in.depth->resource!=o.lease.depth||in.motion->resource!=o.lease.motion||
    !o.grid||o.grid>64||o.callerList->GetType()!=D3D12_COMMAND_LIST_TYPE_DIRECT||
    !o.lease.queue||!o.lease.stateVerified||!o.lease.ownerSerialized||!o.lease.lifetimeVerified)return false;
 ComPtr<ID3D12Device> qDevice,listDevice;ComPtr<IUnknown> a,b;
 if(FAILED(o.lease.queue->GetDevice(IID_PPV_ARGS(&qDevice)))||
    FAILED(o.callerList->GetDevice(IID_PPV_ARGS(&listDevice)))||
    FAILED(qDevice.As(&a))||FAILED(listDevice.As(&b))||a.Get()!=b.Get())return false;
 // Use the official FFX dimensions and scale, not guesses from screen size.
 const auto gx=(std::min)({o.grid,in.dw,in.mw});
 const auto gy=(std::min)({o.grid,in.dh,in.mh});
 PairConfig config{in.dw,in.dh,in.mw,in.mh,gx,gy,in.sx,in.sy};
 return probe.submit(o.lease,config);
}
}
