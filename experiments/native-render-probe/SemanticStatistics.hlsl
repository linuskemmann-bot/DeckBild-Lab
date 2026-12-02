// Generic bounded channel histogram. Only for explicit host-owned textures
// with verified semantics and encoding. Never infer material meaning from format.
// Counters: [sample count, per-channel valid counts x4, per-channel bins x16x4].
Texture2D<float4> Input : register(t0);
RWStructuredBuffer<uint> Counters : register(u0);
cbuffer Config : register(b0) {
 uint width,height,gridX,gridY;
 uint channels,encoding,unused0,unused1;
};
// 0: UNORM; 1: signed unit; 2: non-negative HDR, log2(1+x) bins.
bool binValue(float v,out uint bin){
 bin=0;
 if(!isfinite(v))return false;
 float x=0;
 if(encoding==0){if(v<0||v>1)return false;x=v*16;}
 else if(encoding==1){if(v< -1||v>1)return false;x=(v+1)*8;}
 else if(encoding==2){if(v<0||v>65504)return false;x=log2(1+v);}
 else return false;
 bin=min(15u,(uint)floor(x));return true;
}
[numthreads(8,8,1)]
void main(uint3 id:SV_DispatchThreadID) {
 if(width==0||height==0||width>16384||height>16384||gridX==0||gridY==0||
    gridX>64||gridY>64||channels==0||channels>4||id.x>=gridX||id.y>=gridY)return;
 uint2 pos=uint2(((2*id.x+1)*width)/(2*gridX),((2*id.y+1)*height)/(2*gridY));
 pos=min(pos,uint2(width-1,height-1));
 float4 v=Input.Load(int3(pos,0));InterlockedAdd(Counters[0],1);
 [unroll]for(uint c=0;c<4;++c)if(c<channels){
  uint b;
  if(binValue(v[c],b)){InterlockedAdd(Counters[1+c],1);InterlockedAdd(Counters[5+c*16+b],1);}
 }
}
