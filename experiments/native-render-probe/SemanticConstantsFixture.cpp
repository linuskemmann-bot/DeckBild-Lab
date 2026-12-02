// Isolated public SDK camera metadata and exact forwarding fixture.
#include <iostream>
#include <cstdlib>
#include "SemanticConstants.h"
using namespace deckbild::semantic;
struct Frame final:sl::FrameToken{operator uint32_t()const override{return 12;}};
static CameraConstants saved{};static unsigned calls=0,samples=0;
static const sl::Constants* expected=nullptr;
static sl::Result status=sl::Result::eOk;
static void check(bool b){if(!b)std::abort();}
static sl::Result original(const sl::Constants& c,const sl::FrameToken&,const sl::ViewportHandle&){
 ++calls;check(&c==expected);return status;
}
static void sink(const CameraConstants& v,void*)noexcept{++samples;saved=v;}
static void number(const Scalar& s){if(s.valid)std::cout<<s.value;else std::cout<<"null";}
static void pair(const std::array<Scalar,2>& s){std::cout<<"[";number(s[0]);std::cout<<",";number(s[1]);std::cout<<"]";}
static void matrixValue(const Matrix& m){
 if(!m.valid){std::cout<<"null";return;}
 std::cout<<"[";for(unsigned i=0;i<16;++i){if(i)std::cout<<",";std::cout<<m.values[i];}std::cout<<"]";
}
int main(){
 Frame frame;sl::ViewportHandle view(0u);sl::Constants c{};
 for(unsigned i=0;i<4;++i){
  sl::float4 row(0,0,0,0);if(i==0)row.x=1;else if(i==1)row.y=1;else if(i==2)row.z=1;else row.w=1;
  c.cameraViewToClip.setRow(i,row);c.clipToCameraView.setRow(i,row);c.clipToPrevClip.setRow(i,row);c.prevClipToClip.setRow(i,row);
 }
 c.cameraNear=.125f;c.cameraFar=1000;c.cameraFOV=1;c.cameraAspectRatio=1.6f;
 c.jitterOffset=sl::float2(.25f,-.5f);c.mvecScale=sl::float2(1.f/960,1.f/600);
 c.depthInverted=sl::eTrue;c.cameraMotionIncluded=sl::eTrue;c.reset=sl::eFalse;
 expected=&c;
 check(forwardConstants(original,c,frame,view,sink,nullptr)==sl::Result::eOk);
 check(calls==1&&samples==1&&saved.version==2&&saved.nearPlane.valid&&saved.nearPlane.value==.125f);
 check(saved.flags[0]==1&&saved.flags[3]==0&&saved.flags[2]==2);
 check(saved.matrices[0].valid&&!saved.matrices[2].valid&&saved.matrices[3].values[15]==1);
 std::cout<<"SEMANTIC_CONSTANTS {\"schema\":\"semantic-constants-v1\",\"source\":\"synthetic_sdk_fixture\",\"version\":"<<saved.version<<",\"near\":";
 number(saved.nearPlane);std::cout<<",\"far\":";number(saved.farPlane);std::cout<<",\"fov\":";number(saved.fov);std::cout<<",\"aspect\":";number(saved.aspect);
 std::cout<<",\"invalid_motion\":";number(saved.invalidMotion);std::cout<<",\"depth_separation\":";number(saved.separation);
 std::cout<<",\"jitter\":";pair(saved.jitter);std::cout<<",\"motion_scale\":";pair(saved.motionScale);std::cout<<",\"pinhole\":";pair(saved.pinhole);
 std::cout<<",\"matrices\":[";for(unsigned i=0;i<5;++i){if(i)std::cout<<",";matrixValue(saved.matrices[i]);}
 std::cout<<"],\"flags\":[";for(unsigned i=0;i<7;++i){if(i)std::cout<<",";std::cout<<unsigned(saved.flags[i]);}std::cout<<"]}\n";
 c.structVersion=1;check(forwardConstants(original,c,frame,view,sink,nullptr)==sl::Result::eOk&&!saved.separation.valid);
 c.structVersion=99;check(forwardConstants(original,c,frame,view,sink,nullptr)==sl::Result::eOk&&samples==2);
 c.structVersion=2;status=sl::Result::eErrorInvalidParameter;
 check(forwardConstants(original,c,frame,view,sink,nullptr)==status&&calls==4&&samples==2);
 std::puts("PASS: camera matrices, temporal conventions, versioned constants and missing values; mock provider only");
}
