// Research-only adaptive admission for a single reusable compact probe slot.
// A policy grant is NOT resource/queue/lifetime proof. Caller must obtain those
// from the actual owner and must still satisfy CompactSemanticProbe::submit.
// Times are monotonic milliseconds; costs come from the same physical device
// and actual probe. No inference from synthetic GPU timing or system VRAM %.
#pragma once
#include <cstdint>
#include <cmath>
#include <algorithm>
namespace deckbild::native_probe {
struct SamplingGrant {
 uint64_t session=0,sequence=0;
 uint32_t gridX=0,gridY=0;
};
class CompactSamplingPolicy {
 uint64_t session_=0,lastSession_=0,sequence_=0,pending_=0,lastClock_=0,next_=0;
 unsigned grid_=16,fast_=0;
 bool enabled_=false,paused_=false;
 static constexpr uint64_t baseInterval=1000;
 static constexpr double targetMs=0.25,hardMs=1.0;
 static uint64_t later(uint64_t a,uint64_t b) noexcept {
  return a>UINT64_MAX-b?UINT64_MAX:a+b;
 }
 bool clock(uint64_t now) noexcept {
  if(now<lastClock_){paused_=true;return false;}
  lastClock_=now;return true;
 }
public:
 // Serialized host calls only. A retired slot is required before a new
 // generation; a timed-out or poisoned GPU slot must not be discarded here.
 bool begin(uint64_t session,uint64_t now) noexcept {
  if(enabled_||pending_||!session||session<=lastSession_)return false;
  session_=lastSession_=session;sequence_=0;lastClock_=next_=now;
  grid_=16;fast_=0;enabled_=true;paused_=false;return true;
 }
 void stop() noexcept {enabled_=false;paused_=true;}
 bool outstanding() const noexcept {return pending_!=0;}
 unsigned grid()const noexcept{return grid_;}
 bool paused()const noexcept{return paused_;}
 // One measurement per interval, never more than one outstanding. A trusted
 // owner must attest the admission conditions on each attempt. Unknown memory
 // availability or an unretired previous slot denies admission, not zero cost.
 bool admit(uint64_t session,uint64_t now,uint32_t width,uint32_t height,
            bool ownerProof,bool budgetAvailable,bool slotReady,SamplingGrant& out) noexcept {
  out={};
  if(!enabled_||paused_||session!=session_||!clock(now)||pending_||now<next_||
     !ownerProof||!budgetAvailable||!slotReady||!width||!height||
     width>16384||height>16384||sequence_==UINT64_MAX)return false;
  pending_=++sequence_;next_=later(now,baseInterval);
  out={session_,pending_,(std::min)(grid_,width),(std::min)(grid_,height)};
  return true;
 }
 // Only after verified retirement, including an independently verified
 // rejection before submission. Unknown/nonfinite timing pauses new work.
 // A stale completion cannot retire or modify the current session.
 bool complete(const SamplingGrant& grant,uint64_t now,bool retired,
               bool measured,double ms) noexcept {
  if(grant.session!=session_||!pending_||grant.sequence!=pending_||!retired)return false;
  pending_=0;
  if(!clock(now))return true;
  if(!enabled_)return true;
  if(!measured||!std::isfinite(ms)||ms<0){paused_=true;return true;}
  if(ms>hardMs){paused_=true;fast_=0;return true;}
  if(ms>targetMs){
   grid_=(std::max)(8u,grid_/2);fast_=0;next_=later(now,4000);
  }else if(ms<=targetMs/2){
   if(++fast_>=3){grid_=(std::min)(64u,grid_*2);fast_=0;}
  }else fast_=0;
  return true;
 }
};
}
