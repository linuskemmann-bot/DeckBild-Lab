// Research-only adapter joining the adaptive policy to the actual compact GPU
// probe. All calls are serialized by the resource owner. No game installation,
// state inference, source transitions or source-image readback.
#pragma once
#include "CompactSamplingPolicy.h"
#include "CompactSemanticProbe.h"
namespace deckbild::native_probe {
struct SemanticOffer {
 SemanticLease lease{};
 uint32_t role=0,semanticIndex=0;
 uint32_t width=0,height=0,channels=0,encoding=0;
 bool semanticsVerified=false,budgetAvailable=false;
};
struct SemanticMeasurement {
 uint64_t session=0,sequence=0,offsetMs=0;
 uint32_t role=0,semanticIndex=0;
 SemanticConfig config{};
 SemanticResult result{};
 uint64_t allocationEstimate=0;
};
class AdaptiveSemanticSession {
 CompactSemanticProbe& probe_;
 CompactSamplingPolicy policy_;
 SamplingGrant pending_{};
 SemanticMeasurement measurement_{};
 uint64_t session_=0,start_=0;
 unsigned accepted_=0;
 bool collecting_=false;
 static constexpr unsigned maxSamples=64;
 static constexpr uint64_t maxOffset=3600000;
public:
 explicit AdaptiveSemanticSession(CompactSemanticProbe& p) noexcept:probe_(p){}
 AdaptiveSemanticSession(const AdaptiveSemanticSession&)=delete;
 AdaptiveSemanticSession& operator=(const AdaptiveSemanticSession&)=delete;
 bool begin(uint64_t session,uint64_t now) noexcept {
  if(collecting_||pending_.sequence||probe_.pending()||probe_.poisoned()||!policy_.begin(session,now))return false;
  session_=session;start_=now;accepted_=0;collecting_=true;return true;
 }
 void stop() noexcept {collecting_=false;policy_.stop();}
 bool outstanding()const noexcept{return pending_.sequence!=0||probe_.pending();}
 bool paused()const noexcept{return policy_.paused()||probe_.poisoned();}
 bool offer(uint64_t session,uint64_t now,const SemanticOffer& o) noexcept {
  if(!collecting_||session!=session_||now<start_||now-start_>maxOffset||accepted_>=maxSamples||
    o.role>72||o.semanticIndex>=64||!o.semanticsVerified||!o.channels||o.channels>4||o.encoding>2)return false;
  SamplingGrant grant{};
  bool owner=o.lease.stateVerified&&o.lease.ownerSerialized&&o.lease.lifetimeVerified&&o.lease.source&&o.lease.queue;
  if(!policy_.admit(session,now,o.width,o.height,owner,o.budgetAvailable,!probe_.pending()&&!probe_.poisoned(),grant))return false;
  auto lease=o.lease;lease.generation=grant.sequence;
  SemanticConfig config{o.width,o.height,grant.gridX,grant.gridY,o.channels,o.encoding};
  pending_=grant;
  measurement_={session,grant.sequence,now-start_,o.role,o.semanticIndex,config,{},probe_.bufferAllocationEstimate()};
  if(!probe_.submit(lease,config)){
   // A failed signal can leave actual submitted work outstanding. Never
   // retire such a grant or reuse the slot based solely on a false return.
   if(!probe_.pending()){
    policy_.complete(grant,now,true,false,0);pending_={};
   }
   stop();return false;
  }
  ++accepted_;return true;
 }
 // Poll on the serialized owner; no synchronous wait. A stopped session
 // drains its pending fence but publishes no sample after its stop boundary.
 bool poll(uint64_t now,SemanticMeasurement& out) noexcept {
  out={};
  if(!pending_.sequence)return false;
  SemanticResult r{};
  if(!probe_.poll(r)){
   if(probe_.poisoned())stop();
   return false;
  }
  auto grant=pending_;pending_={};
  bool correct=r.generation==grant.sequence;
  bool timing=correct&&r.timingValid&&r.timestampFrequency>0;
  const uint32_t samples=measurement_.config.gridX*measurement_.config.gridY;
  bool countersValid=r.counters[0]==samples;
  for(unsigned c=0;c<4;++c){
   uint64_t sum=0;
   for(unsigned b=0;b<16;++b)sum+=r.counters[5+c*16+b];
   countersValid=countersValid&&sum==r.counters[1+c]&&sum<=samples&&
      (c<measurement_.config.channels||sum==0);
  }
  bool publish=collecting_&&correct&&countersValid&&now>=start_&&
      now-start_>=measurement_.offsetMs&&now-start_<=maxOffset;
  policy_.complete(grant,now,true,timing,timing?r.milliseconds():0);
  if(!correct||!countersValid){stop();return false;}
  if(!publish)return false;
  measurement_.result=r;
  out=measurement_;return true;
 }
 // The owning host retains both this object and the underlying probe until
 // outstanding() is false or independently verified device teardown.
};
}
