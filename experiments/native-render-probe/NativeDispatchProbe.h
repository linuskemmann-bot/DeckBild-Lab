// Research only: official SDK dispatch ABI. Not a game DLL or installer.
// Call this from an explicitly integrated host that owns the command-list state.
// No hook, DLL replacement, or game-process discovery is implemented here.
#pragma once
#include "ffx_upscale.h"
#include <cmath>
#include <cstdint>
namespace deckbild::native_probe {
struct DispatchInputs {
 const FfxApiResource* depth;
 const FfxApiResource* motion;
 void* commandList;
 uint32_t dw,dh,mw,mh;
 float sx,sy;
};
inline bool readable(const FfxApiResource& r) noexcept {
 const auto& d=r.description;
 return r.resource && d.type==FFX_API_RESOURCE_TYPE_TEXTURE2D &&
   d.width>=1 && d.width<=16384 && d.height>=1 && d.height<=16384 &&
   d.depth==1 && d.mipCount==1 && d.flags==FFX_API_RESOURCE_FLAGS_NONE &&
   (r.state==FFX_API_RESOURCE_STATE_COMPUTE_READ ||
    r.state==FFX_API_RESOURCE_STATE_PIXEL_COMPUTE_READ);
}
inline bool inputs(const ffxDispatchDescHeader* h,DispatchInputs& out) noexcept {
 // Only official, exact upscaling descriptor. Unknown extensions remain untouched.
 if(!h || h->type!=FFX_API_DISPATCH_DESC_TYPE_UPSCALE || h->pNext)return false;
 const auto& d=*reinterpret_cast<const ffxDispatchDescUpscale*>(h);
 if(!d.commandList || !readable(d.depth) || !readable(d.motionVectors) ||
    d.depth.resource==d.motionVectors.resource || !d.color.resource || !d.output.resource ||
    d.output.resource==d.depth.resource || d.output.resource==d.motionVectors.resource ||
    !std::isfinite(d.motionVectorScale.x) || !std::isfinite(d.motionVectorScale.y) ||
    std::abs(d.motionVectorScale.x)>16384 || std::abs(d.motionVectorScale.y)>16384)return false;
 out={&d.depth,&d.motionVectors,d.commandList,d.depth.description.width,d.depth.description.height,
      d.motionVectors.description.width,d.motionVectors.description.height,d.motionVectorScale.x,d.motionVectorScale.y};
 return true;
}
// An integrated host may give a synchronous observer a borrowed descriptor.
// It must independently prove resource state, queue, ownership, lifetime, and
// bindings or decline. The pointers must never escape the callback lifetime.
// This adapter does not treat the descriptor alone as permission to submit GPU work.
using Observer=void(*)(const DispatchInputs&,void*) noexcept;
inline ffxReturnCode_t forward(PfnFfxDispatch original,ffxContext* context,
 const ffxDispatchDescHeader* desc,Observer observe,void* opaque) noexcept {
 // No callback if disabled or incompatible. Forward original descriptor and
 // context, exactly once; never rewrite fields, select providers, or retry.
 if(!original)return FFX_API_RETURN_ERROR;
 DispatchInputs data{};
 if(observe && inputs(desc,data))observe(data,opaque);
 return original(context,desc);
}
}
