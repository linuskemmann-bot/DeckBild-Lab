// Isolated session transport fixture, not a game or actual native capture.
#include <iostream>
#include <cstdlib>
#include "SemanticIntervalJson.h"
using namespace deckbild::semantic;
struct Frame final:sl::FrameToken{operator uint32_t()const override{return 12;}};
static SessionAccumulator accumulator;
static bool switchSession=false;
static unsigned calls=0;
static void check(bool b){if(!b)std::abort();}
static sl::Result original(const sl::FrameToken&,const sl::ViewportHandle&,const sl::ResourceTag*,uint32_t,sl::CommandBuffer*){
 ++calls;
 if(switchSession){
  SessionInterval old{};check(accumulator.take(1,old,true));check(accumulator.begin(2));switchSession=false;
 }
 return sl::Result::eOk;
}
static sl::Result originalCamera(const sl::Constants&,const sl::FrameToken&,const sl::ViewportHandle&){return sl::Result::eOk;}
int main(){
 Frame frame;sl::ViewportHandle view(0u);
 sl::Resource r(sl::ResourceType::eTex2d,reinterpret_cast<void*>(1),64);
 r.width=960;r.height=600;r.nativeFormat=10;
 sl::ResourceTag tag(&r,0,sl::eValidUntilPresent);
 check(accumulator.tag(original,frame,view,&tag,1,nullptr)==sl::Result::eOk&&calls==1&&!accumulator.current());
 check(accumulator.begin(1)&&!accumulator.begin(1));
 for(unsigned i=0;i<73;++i){
  tag.type=i;check(accumulator.tag(original,frame,view,&tag,1,nullptr)==sl::Result::eOk);
 }
 sl::ResourceTag removed(nullptr,7,sl::eValidUntilPresent);
 check(accumulator.tag(original,frame,view,&removed,1,nullptr)==sl::Result::eOk);
 sl::Constants c{};c.cameraFOV=1;c.jitterOffset=sl::float2(.25f,-.5f);
 check(accumulator.camera(originalCamera,c,frame,view)==sl::Result::eOk);
 check(accumulator.camera(originalCamera,c,frame,view)==sl::Result::eOk);
 SessionInterval interval{};check(accumulator.take(1,interval));
 check(interval.tags.successfulCalls==74&&interval.cameraSamples==2);
 for(unsigned i=0;i<73;++i)check(interval.tags.roles[i].present==1);
 check(interval.tags.roles[7].removed==1);
 std::cout<<"SEMANTIC_INTERVAL "<<intervalJson(interval,true)<<"\n";
 switchSession=true;check(accumulator.tag(original,frame,view,&tag,1,nullptr)==sl::Result::eOk);
 check(accumulator.current()==2&&accumulator.take(2,interval,true));
 check(interval.tags.successfulCalls==0&&interval.cameraSamples==0);
 check(!accumulator.begin(1)&&!accumulator.begin(2)&&accumulator.begin(3));
 check(accumulator.take(3,interval,true));
 std::puts("PASS: session generation, 73 roles across separate calls, camera count, no delayed return contamination");
}
