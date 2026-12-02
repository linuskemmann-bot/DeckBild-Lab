// Research-only interval coverage collector for verified Streamline host calls.
// No allocation, disk I/O, GPU resource dereference or blocking on render threads.
#pragma once
#include "SemanticTagProbe.h"
#include <atomic>
#include <limits>
namespace deckbild::semantic {
struct RoleCoverage {
 uint32_t present=0,removed=0;
 Record last{};
 bool hasLast=false;
};
struct Interval {
 std::array<RoleCoverage,MaxTag+1> roles{};
 uint32_t successfulCalls=0,rejectedTags=0,droppedCalls=0;
};
class Coverage {
 std::atomic_flag lock_=ATOMIC_FLAG_INIT;
 std::atomic<uint32_t> dropped_{0};
 Interval pending_{};
 static void add(uint32_t& v,uint32_t n=1) noexcept {
  v=(n>std::numeric_limits<uint32_t>::max()-v)?std::numeric_limits<uint32_t>::max():v+n;
 }
 void drop() noexcept {
  auto n=dropped_.load(std::memory_order_relaxed);
  while(n!=std::numeric_limits<uint32_t>::max()&&!dropped_.compare_exchange_weak(n,n+1,std::memory_order_relaxed)){}
 }
public:
 // The batch already contains only copied metadata from a successful call.
 void ingest(const Batch& b) noexcept {
  if(lock_.test_and_set(std::memory_order_acquire)){drop();return;}
  add(pending_.successfulCalls);add(pending_.rejectedTags,b.rejected);
  if(b.count<=b.rows.size()){
   for(uint32_t i=0;i<b.count;++i){
    const auto& r=b.rows[i];
    if(r.role>MaxTag){add(pending_.rejectedTags);continue;}
    auto& t=pending_.roles[r.role];
    if(r.removed)add(t.removed);
    else if(r.hasNative){add(t.present);t.last=r;t.hasLast=true;}
    else add(pending_.rejectedTags);
   }
  }else add(pending_.rejectedTags,b.count);
  lock_.clear(std::memory_order_release);
 }
 // Background worker only. Failed acquisition is an explicit retry, never
 // block a renderer or treat pending data as zero.
 bool take(Interval& out) noexcept {
  if(lock_.test_and_set(std::memory_order_acquire))return false;
  out=pending_;pending_={};
  out.droppedCalls=dropped_.exchange(0,std::memory_order_relaxed);
  lock_.clear(std::memory_order_release);
  return true;
 }
 static void sink(const Batch& b,void* context) noexcept {
  if(context)static_cast<Coverage*>(context)->ingest(b);
 }
};
}
