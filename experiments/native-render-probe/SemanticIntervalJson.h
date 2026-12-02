// Background-only serializer for a frozen semantic interval. No game pointers,
// identifiers, world coordinates, or texture data are included.
#pragma once
#include "SemanticSessionAccumulator.h"
#include <sstream>
#include <iomanip>
#include <locale>
#include <limits>
#include <string>
namespace deckbild::semantic {
inline void value(std::ostream& o,const Scalar& v){
 if(v.valid)o<<v.value;else o<<"null";
}
inline void pair(std::ostream& o,const std::array<Scalar,2>& v){
 o<<"[";value(o,v[0]);o<<",";value(o,v[1]);o<<"]";
}
inline void cameraJson(std::ostream& o,const CameraConstants& c,const char* source){
 o<<"{\"schema\":\"semantic-constants-v1\",\"source\":\""<<source<<"\",\"version\":"<<c.version<<",\"near\":";
 value(o,c.nearPlane);o<<",\"far\":";value(o,c.farPlane);o<<",\"fov\":";value(o,c.fov);o<<",\"aspect\":";value(o,c.aspect);
 o<<",\"invalid_motion\":";value(o,c.invalidMotion);o<<",\"depth_separation\":";value(o,c.separation);
 o<<",\"jitter\":";pair(o,c.jitter);o<<",\"motion_scale\":";pair(o,c.motionScale);o<<",\"pinhole\":";pair(o,c.pinhole);
 o<<",\"matrices\":[";
 for(unsigned i=0;i<5;++i){
  if(i)o<<",";auto& m=c.matrices[i];if(!m.valid){o<<"null";continue;}
  o<<"[";for(unsigned j=0;j<16;++j){if(j)o<<",";o<<m.values[j];}o<<"]";
 }
 o<<"],\"flags\":[";
 for(unsigned i=0;i<7;++i){if(i)o<<",";o<<unsigned(c.flags[i]);}o<<"]}";
}
inline void recordJson(std::ostream& o,const Record& r){
 o<<"{\"role\":"<<r.role<<",\"lifecycle\":"<<r.life<<",\"size\":["<<r.w<<","<<r.h<<"],\"format\":"<<r.format<<",\"state\":"<<r.state
  <<",\"extent\":["<<r.top<<","<<r.left<<","<<r.extentW<<","<<r.extentH<<"],\"present\":"<<(r.hasNative?"true":"false")
  <<",\"removed\":"<<(r.removed?"true":"false")<<"}";
}
inline std::string intervalJson(const SessionInterval& s,bool fixture=false){
 const char* source=fixture?"synthetic_sdk_fixture":"native_streamline";
 std::ostringstream o;o.imbue(std::locale::classic());o<<std::setprecision(std::numeric_limits<float>::max_digits10);
 o<<"{\"schema\":\"semantic-tag-interval-v1\",\"source\":\""<<source<<"\",\"successful_calls\":"<<s.tags.successfulCalls
  <<",\"rejected_tags\":"<<s.tags.rejectedTags<<",\"contention_drops\":null,\"camera_samples\":"<<s.cameraSamples<<",\"camera\":";
 if(s.cameraSamples)cameraJson(o,s.camera,source);else o<<"null";
 o<<",\"roles\":[";bool first=true;
 for(unsigned i=0;i<s.tags.roles.size();++i){
  auto& r=s.tags.roles[i];if(!r.present&&!r.removed)continue;
  if(!first)o<<",";first=false;
  o<<"{\"role\":"<<i<<",\"present_tags\":"<<r.present<<",\"removed_tags\":"<<r.removed<<",\"last\":";
  if(r.hasLast)recordJson(o,r.last);else o<<"null";o<<"}";
 }
 o<<"]}";return o.str();
}
}
