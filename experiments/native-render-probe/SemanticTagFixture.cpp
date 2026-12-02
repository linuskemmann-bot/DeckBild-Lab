// Public ABI integration fixture. This is a mock provider, not a game test.
#include <iostream>
#include <cstdlib>
#include "SemanticTagProbe.h"
#include "SemanticCoverage.h"
using namespace deckbild::semantic;
struct Frame final:sl::FrameToken{operator uint32_t()const override{return 17;}};
static const sl::ResourceTag* expected=nullptr;
static sl::CommandBuffer* expectedCommand=nullptr;
static uint32_t expectedCount=0,calls=0,sinks=0;
static sl::Result result=sl::Result::eOk;
static Batch captured;
static void check(bool b){if(!b)std::abort();}
static sl::Result original(const sl::FrameToken&,const sl::ViewportHandle&,
 const sl::ResourceTag* tags,uint32_t n,sl::CommandBuffer* cmd){
 ++calls;check(tags==expected&&n==expectedCount&&cmd==expectedCommand);return result;
}
static void sink(const Batch& b,void*)noexcept{++sinks;captured=b;}
int main(){
 Frame frame;sl::ViewportHandle viewport(0u);
 sl::Resource tex(sl::ResourceType::eTex2d,reinterpret_cast<void*>(1),64);
 tex.width=960;tex.height=600;tex.nativeFormat=10;
 sl::ResourceTag tags[73];
 for(uint32_t i=0;i<73;++i)tags[i]=sl::ResourceTag(&tex,i,sl::eValidUntilPresent);
 expected=tags;expectedCount=73;expectedCommand=reinterpret_cast<sl::CommandBuffer*>(2);
 check(forward(original,frame,viewport,tags,73,expectedCommand,sink,nullptr)==sl::Result::eOk);
 check(calls==1&&sinks==1&&captured.count==73&&!captured.rejected);
 for(uint32_t i=0;i<73;++i)check(captured.rows[i].role==i&&captured.rows[i].hasNative&&captured.rows[i].w==960);
 std::cout<<"SEMANTIC_RECEIPT {\"schema\":\"semantic-tag-batch-v1\",\"source\":\"synthetic_sdk_fixture\",\"command_buffer_present\":true,\"rejected\":0,\"rows\":[";
 for(uint32_t i=0;i<captured.count;++i){
  auto& r=captured.rows[i];if(i)std::cout<<",";
  std::cout<<"{\"role\":"<<r.role<<",\"lifecycle\":"<<r.life<<",\"size\":["<<r.w<<","<<r.h<<"],\"format\":"<<r.format<<",\"state\":"<<r.state<<",\"extent\":["<<r.top<<","<<r.left<<","<<r.extentW<<","<<r.extentH<<"],\"present\":"<<(r.hasNative?"true":"false")<<",\"removed\":"<<(r.removed?"true":"false")<<"}";
 }
 std::cout<<"]}\n";
 // Removal is explicit, never a valid texture; malformed or unknown roles
 // and chained extensions are rejected, but original still gets every tag.
 tags[0].resource=nullptr;tags[1].type=999;
 tags[2].structVersion=99;tags[3].extent={0,0,961,600};
 tags[4].next=&tags[5];
 check(forward(original,frame,viewport,tags,73,expectedCommand,sink,nullptr)==sl::Result::eOk);
 check(calls==2&&sinks==2&&captured.count==69&&captured.rejected==4&&captured.rows[0].removed);
 result=sl::Result::eErrorInvalidParameter;
 check(forward(original,frame,viewport,tags,73,expectedCommand,sink,nullptr)==result&&calls==3&&sinks==2);
 expectedCount=129;result=sl::Result::eOk;
 check(forward(original,frame,viewport,tags,129,expectedCommand,sink,nullptr)==result&&captured.count==0&&captured.rejected==129);
 // A D3D resource may omit dimensions. We preserve absence, never infer them.
 tex.width=tex.height=0;Record r{};
 check(extract(tags[6],r)&&r.w==0&&r.h==0);
 Coverage coverage;
 // Different passes emit different roles; collecting one arbitrary call per
 // interval would miss most resources. Accumulate all accepted roles.
 for(uint32_t i=0;i<73;++i){
  auto tag=sl::ResourceTag(&tex,i,sl::eValidUntilPresent);
  coverage.ingest(inspect(&tag,1,expectedCommand));
 }
 auto gone=sl::ResourceTag(nullptr,7,sl::eValidUntilPresent);
 coverage.ingest(inspect(&gone,1,expectedCommand));
 Interval interval{};check(coverage.take(interval));check(interval.successfulCalls==74);
 for(uint32_t i=0;i<73;++i)check(interval.roles[i].present==1&&interval.roles[i].hasLast);
 check(interval.roles[7].removed==1);
 check(coverage.take(interval)&&interval.successfulCalls==0&&interval.roles[7].present==0);
 std::puts("PASS: 73 public tag roles, exact pass-through, malformed tags rejected, failure and removal distinguished");
 std::puts("PASS: multi-pass semantic coverage across 74 separate calls with interval reset");
}
