// Research-only host adapter for the public Streamline API.
// No hook, SDK replacement, resource dereference, GPU work or game deployment.
#pragma once
#include <array>
#include <cstdint>
#include <cstring>
#include <cassert>
#include <string>
#include <sl.h>
#include <sl_core_api.h>
namespace deckbild::semantic {
constexpr uint32_t MaxTag=sl::kBufferTypeUpliftControlMask;
static_assert(MaxTag==72,"requalify role mapping");
struct Record {
 uint32_t role=0,life=0,w=0,h=0,format=0,state=0;
 uint32_t top=0,left=0,extentW=0,extentH=0;
 bool hasNative=false;
 bool removed=false;
};
struct Batch {
 std::array<Record,128> rows{};
 uint32_t count=0,rejected=0;
 bool commandBufferPresent=false;
};
inline bool dimensions(uint32_t w,uint32_t h) noexcept {
 return (w==0&&h==0)||(w>0&&h>0&&w<=16384&&h<=16384);
}
inline bool extract(const sl::ResourceTag& tag,Record& out) noexcept {
 if(tag.structType!=sl::ResourceTag::s_structType||tag.structVersion!=sl::kStructVersion1||
    tag.next||tag.type>MaxTag||unsigned(tag.lifecycle)>unsigned(sl::eValidUntilEvaluate))return false;
 Record r{};r.role=tag.type;r.life=tag.lifecycle;
 r.top=tag.extent.top;r.left=tag.extent.left;r.extentW=tag.extent.width;r.extentH=tag.extent.height;
 if(!dimensions(r.extentW,r.extentH)||r.top>16384||r.left>16384||
    r.top+r.extentH>16384||r.left+r.extentW>16384||
    (!r.extentW&&(r.top||r.left)))return false;
 if(!tag.resource){r.removed=true;out=r;return true;}
 const auto& d=*tag.resource;
 if(d.structType!=sl::Resource::s_structType||d.structVersion!=sl::kStructVersion1||
    d.next||d.type!=sl::ResourceType::eTex2d||!dimensions(d.width,d.height))return false;
 r.w=d.width;r.h=d.height;r.format=d.nativeFormat;r.state=d.state;r.hasNative=d.native!=nullptr;
 if(!r.hasNative)return false;
 if(r.w&&r.extentW&&(r.left+r.extentW>r.w||r.top+r.extentH>r.h))return false;
 out=r;return true;
}
inline Batch inspect(const sl::ResourceTag* tags,uint32_t n,sl::CommandBuffer* cmd) noexcept {
 Batch b{};b.commandBufferPresent=cmd!=nullptr;
 if(!tags||n>b.rows.size()){b.rejected=n;return b;}
 for(uint32_t i=0;i<n;++i){
  Record r{};
  if(extract(tags[i],r))b.rows[b.count++]=r;else ++b.rejected;
 }
 return b;
}
using Sink=void(*)(const Batch&,void*) noexcept;
// The caller is a verified, explicit host with SDK-valid borrowed arguments.
// A failed original call does not constitute a successful engine tag. No
// pointer, viewport identifier or raw resource data survives this function.
inline sl::Result forward(PFun_slSetTagForFrame* original,const sl::FrameToken& frame,
 const sl::ViewportHandle& view,const sl::ResourceTag* tags,uint32_t n,
 sl::CommandBuffer* cmd,Sink sink,void* context) {
 if(!original)return sl::Result::eErrorInvalidParameter;
 Batch b{};
 if(sink)b=inspect(tags,n,cmd);
 auto rc=original(frame,view,tags,n,cmd);
 if(rc==sl::Result::eOk&&sink)sink(b,context);
 return rc;
}
}
