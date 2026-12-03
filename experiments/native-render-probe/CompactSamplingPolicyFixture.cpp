// Deterministic owner-policy fixture. No physical GPU qualification.
#include "CompactSamplingPolicy.h"
#include <cassert>
#include <limits>
#include <iostream>
using namespace deckbild::native_probe;
int main(){
 CompactSamplingPolicy p; SamplingGrant a{},b{};
 assert(!p.admit(1,0,1280,800,true,true,true,a));
 assert(p.begin(1,0));
 assert(!p.admit(1,0,1280,800,false,true,true,a));
 assert(!p.admit(1,0,1280,800,true,false,true,a));
 assert(!p.admit(1,0,1280,800,true,true,false,a));
 for(unsigned i=0;i<3;++i){
  auto t=uint64_t(i)*1000;
  assert(p.admit(1,t,1280,800,true,true,true,a));
  assert(a.gridX==16&&a.gridY==16);
  assert(!p.admit(1,t+1000,1280,800,true,true,true,b));
  assert(!p.complete(a,t,false,true,.1));
  assert(p.complete(a,t+1,true,true,.1));
 }
 assert(p.grid()==32);
 assert(!p.admit(1,2999,1280,800,true,true,true,a));
 assert(p.admit(1,3000,10,20,true,true,true,a)&&a.gridX==10&&a.gridY==20);
 assert(p.complete(a,3001,true,true,.5)&&p.grid()==16);
 assert(!p.admit(1,7000,1280,800,true,true,true,b));
 assert(p.admit(1,7001,1280,800,true,true,true,b));
 assert(!p.complete(a,7002,true,true,.1));
 assert(p.complete(b,7002,true,true,1.1)&&p.paused());
 assert(!p.admit(1,10000,1280,800,true,true,true,b));
 p.stop();assert(!p.begin(1,10000));assert(p.begin(2,10000));
 assert(p.admit(2,10000,1280,800,true,true,true,a));
 assert(a.sequence==6);
 p.stop();assert(!p.begin(3,11000));
 assert(!p.complete(a,11000,false,true,.1));
 assert(p.complete(a,11000,true,true,.1));
 assert(p.begin(3,11000));
 assert(p.admit(3,11000,1280,800,true,true,true,b));
 assert(!p.complete(a,11001,true,true,.1));
 assert(p.complete(b,11001,true,true,std::numeric_limits<double>::quiet_NaN()));
 assert(p.paused());
 p.stop();assert(p.begin(4,12000));
 assert(!p.admit(4,11999,1280,800,true,true,true,a)&&p.paused());
 p.stop();assert(p.begin(5,13000));
 assert(p.admit(5,13000,1280,800,true,true,true,a));
 assert(p.complete(a,13001,true,false,0)&&p.paused());
 std::cout<<"PASS: owner/budget/slot admission, adaptive grids, timing backoff, monotonic generation, retirement, stale completion and fail-closed timing\n";
}
