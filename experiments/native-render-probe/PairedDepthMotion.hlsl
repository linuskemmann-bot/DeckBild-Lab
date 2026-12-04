// Sample a paired normalized grid in depth and motion textures. Actual input
// values, not inferred descriptors. 45 bounded counters, no source writes.
// UINT sums remain in range even at 4096 points and maximum admitted motion.
Texture2D<float> Depth : register(t0);
Texture2D<float2> Motion : register(t1);
RWStructuredBuffer<uint> Counters : register(u0);
cbuffer Config : register(b0) {
 uint dw,dh,mw,mh,gx,gy;
 float sx,sy;
};
groupshared uint Local[45];
[numthreads(8,8,1)]
void main(uint3 id:SV_DispatchThreadID,uint idx:SV_GroupIndex) {
 for(uint i=idx;i<45;i+=64)Local[i]=0;
 GroupMemoryBarrierWithGroupSync();
 if(dw>0&&dh>0&&mw>0&&mh>0&&dw<=16384&&dh<=16384&&mw<=16384&&mh<=16384&&
    gx>0&&gy>0&&gx<=64&&gy<=64&&id.x<gx&&id.y<gy){
  uint2 zpos=uint2(((2*id.x+1)*dw)/(2*gx),((2*id.y+1)*dh)/(2*gy));
  uint2 mpos=uint2(((2*id.x+1)*mw)/(2*gx),((2*id.y+1)*mh)/(2*gy));
  float z=Depth.Load(int3(zpos,0));
  float2 v=Motion.Load(int3(mpos,0))*float2(sx,sy);
  float mag=length(v);
  bool validZ=isfinite(z)&&z>=0&&z<=1;
  bool validM=all(isfinite(v))&&isfinite(mag)&&mag<=16384;
  InterlockedAdd(Local[0],1);
  if(validZ){
   uint q=(uint)floor(z*65535.0+0.5);
   InterlockedAdd(Local[1],1);InterlockedAdd(Local[4],q);
   InterlockedMax(Local[6],q);InterlockedMax(Local[7],65535-q);
   InterlockedAdd(Local[9+min(15u,(uint)floor(z*16))],1);
  }
  if(validM){
   uint q=(uint)floor(mag*32+0.5);
   uint x=(uint)floor(abs(v.x)*32+0.5),y=(uint)floor(abs(v.y)*32+0.5);
   InterlockedAdd(Local[2],1);InterlockedAdd(Local[5],q);InterlockedMax(Local[8],q);
   InterlockedAdd(Local[25+min(15u,(uint)floor(log2(1+mag)))],1);
   InterlockedAdd(Local[v.x>=0?41:42],x);InterlockedAdd(Local[v.y>=0?43:44],y);
  }
  if(validZ&&validM)InterlockedAdd(Local[3],1);
 }
 GroupMemoryBarrierWithGroupSync();
 for(uint j=idx;j<45;j+=64)if(Local[j]){
  if(j==6||j==7||j==8)InterlockedMax(Counters[j],Local[j]);
  else InterlockedAdd(Counters[j],Local[j]);
 }
}
