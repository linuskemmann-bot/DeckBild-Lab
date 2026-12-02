// Research-only host accumulator. A verified SDK host supplies the session
// generation before each call and observes after the original succeeds.
// No allocations, blocking lock, file I/O, GPU access or raw pointers retained.
#pragma once
#include "SemanticCoverage.h"
#include "SemanticConstants.h"
#include <atomic>
#include <limits>
namespace deckbild::semantic {
struct SessionInterval {
 Interval tags{};
 CameraConstants camera{};
 uint32_t cameraSamples=0;
};
class SessionAccumulator {
 std::atomic_flag lock_=ATOMIC_FLAG_INIT;
 std::atomic<uint64_t> active_{0};
 SessionInterval pending_{};
 uint64_t last_=0;
 static void add(uint32_t& v,uint32_t n=1) noexcept {
  v=n>std::numeric_limits<uint32_t>::max()-v?std::numeric_limits<uint32_t>::max():v+n;
 }
 void unlock() noexcept{lock_.clear(std::memory_order_release);}
public:
 // The owner serializes start/take/stop. A busy return is retried by the
 // background worker, never by the render thread.
 uint64_t current()const noexcept{return active_.load(std::memory_order_acquire);}
 bool begin(uint64_t generation) noexcept {
  if(!generation||lock_.test_and_set(std::memory_order_acquire))return false;
  if(current()||generation<=last_){unlock();return false;}
  pending_={};last_=generation;active_.store(generation,std::memory_order_release);
  unlock();return true;
 }
 bool take(uint64_t generation,SessionInterval& out,bool stop=false) noexcept {
  if(!generation||lock_.test_and_set(std::memory_order_acquire))return false;
  if(current()!=generation){unlock();return false;}
  if(stop)active_.store(0,std::memory_order_release);
  out=pending_;pending_={};unlock();return true;
 }
 void ingest(uint64_t generation,const Batch& b) noexcept {
  if(!generation||current()!=generation||lock_.test_and_set(std::memory_order_acquire))return;
  if(current()!=generation){unlock();return;}
  auto& v=pending_.tags;
  add(v.successfulCalls);add(v.rejectedTags,b.rejected);
  if(b.count<=b.rows.size()){
   for(uint32_t i=0;i<b.count;++i){
    const auto& r=b.rows[i];
    if(r.role>MaxTag){add(v.rejectedTags);continue;}
    auto& t=v.roles[r.role];
    if(r.removed)add(t.removed);
    else if(r.hasNative){add(t.present);t.last=r;t.hasLast=true;}
    else add(v.rejectedTags);
   }
  }else add(v.rejectedTags,b.count);
  unlock();
 }
 void ingest(uint64_t generation,const CameraConstants& c) noexcept {
  if(!generation||current()!=generation||lock_.test_and_set(std::memory_order_acquire))return;
  if(current()==generation){pending_.camera=c;add(pending_.cameraSamples);}
  unlock();
 }
 // Capturing the generation at call entry prevents a delayed return from
 // a prior session entering the next measurement.
 sl::Result tag(PFun_slSetTagForFrame* original,const sl::FrameToken& frame,
  const sl::ViewportHandle& view,const sl::ResourceTag* tags,uint32_t n,sl::CommandBuffer* cmd) {
  if(!original)return sl::Result::eErrorInvalidParameter;
  const auto generation=current();
  if(!generation)return original(frame,view,tags,n,cmd);
  Batch b=inspect(tags,n,cmd);
  auto rc=original(frame,view,tags,n,cmd);
  if(rc==sl::Result::eOk&&generation)ingest(generation,b);
  return rc;
 }
 sl::Result camera(PFun_slSetConstants* original,const sl::Constants& values,
  const sl::FrameToken& frame,const sl::ViewportHandle& view) {
  if(!original)return sl::Result::eErrorInvalidParameter;
  auto generation=current();
  if(!generation)return original(values,frame,view);
  CameraConstants c{};
  bool available=constants(values,c);
  auto rc=original(values,frame,view);
  if(available&&rc==sl::Result::eOk)ingest(generation,c);
  return rc;
 }
};
}
