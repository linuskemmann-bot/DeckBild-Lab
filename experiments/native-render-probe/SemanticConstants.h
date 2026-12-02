// Research-only camera/temporal metadata from a verified SDK-owned call.
// No world-coordinate export, resource retention, or GPU commands.
#pragma once
#include "SemanticTagProbe.h"
#include <cmath>
namespace deckbild::semantic {
struct Scalar{float value=0;bool valid=false;};
struct Matrix{std::array<float,16> values{};bool valid=false;};
struct CameraConstants {
 uint32_t version=0;
 Scalar nearPlane,farPlane,fov,aspect,invalidMotion,separation;
 std::array<Scalar,2> jitter{},motionScale{},pinhole{};
 std::array<Matrix,5> matrices{};
 // Inverted depth, camera motion, 3D vectors, reset, ortho, dilated, jittered.
 std::array<uint8_t,7> flags{}; // 0=false, 1=true, 2=unknown
};
inline Scalar scalar(float v,float low,float high) noexcept {
 return std::isfinite(v)&&v!=sl::INVALID_FLOAT&&v>=low&&v<=high?Scalar{v,true}:Scalar{};
}
inline Matrix matrix(const sl::float4x4& in) noexcept {
 Matrix r{};
 for(unsigned i=0;i<4;++i){
  auto& v=in.row[i];float a[]={v.x,v.y,v.z,v.w};
  for(unsigned j=0;j<4;++j){
   auto f=scalar(a[j],-1e9f,1e9f);
   if(!f.valid)return {};
   r.values[i*4+j]=f.value;
  }
 }
 r.valid=true;return r;
}
inline uint8_t flag(sl::Boolean v) noexcept {
 return v==sl::eFalse?0:v==sl::eTrue?1:2;
}
inline bool constants(const sl::Constants& c,CameraConstants& r) noexcept {
 if(c.structType!=sl::Constants::s_structType||c.next||
    (c.structVersion!=sl::kStructVersion1&&c.structVersion!=sl::kStructVersion2))return false;
 r={};r.version=uint32_t(c.structVersion);
 r.nearPlane=scalar(c.cameraNear,-1e9f,1e9f);r.farPlane=scalar(c.cameraFar,-1e9f,1e9f);
 r.fov=scalar(c.cameraFOV,0,3.141593f);r.aspect=scalar(c.cameraAspectRatio,0.01f,100);
 r.invalidMotion=scalar(c.motionVectorsInvalidValue,-1e9f,1e9f);
 if(c.structVersion>=sl::kStructVersion2)r.separation=scalar(c.minRelativeLinearDepthObjectSeparation,0,1e9f);
 r.jitter={scalar(c.jitterOffset.x,-16,16),scalar(c.jitterOffset.y,-16,16)};
 r.motionScale={scalar(c.mvecScale.x,-16384,16384),scalar(c.mvecScale.y,-16384,16384)};
 r.pinhole={scalar(c.cameraPinholeOffset.x,-1e6f,1e6f),scalar(c.cameraPinholeOffset.y,-1e6f,1e6f)};
 r.matrices={matrix(c.cameraViewToClip),matrix(c.clipToCameraView),matrix(c.clipToLensClip),matrix(c.clipToPrevClip),matrix(c.prevClipToClip)};
 r.flags={flag(c.depthInverted),flag(c.cameraMotionIncluded),flag(c.motionVectors3D),flag(c.reset),
          flag(c.orthographicProjection),flag(c.motionVectorsDilated),flag(c.motionVectorsJittered)};
 return true;
}
using ConstantsSink=void(*)(const CameraConstants&,void*) noexcept;
inline sl::Result forwardConstants(PFun_slSetConstants* original,const sl::Constants& values,
 const sl::FrameToken& frame,const sl::ViewportHandle& view,ConstantsSink sink,void* context) {
 if(!original)return sl::Result::eErrorInvalidParameter;
 CameraConstants r{};
 bool available=sink&&constants(values,r);
 auto rc=original(values,frame,view);
 if(available&&rc==sl::Result::eOk)sink(r,context);
 return rc;
}
}
