// Research reference only. Not installed or dispatched by either plugin.
// Host must supply explicitly verified float depth and XY motion SRVs;
// use a separate output buffer, never bind game inputs as writable.
Texture2D<float> depthTex : register(t0);
Texture2D<float2> motionTex : register(t1);
RWStructuredBuffer<uint> counters : register(u0);
// The host zeroes counters in its own resource before dispatch.
// 0 sampled; 1 finite normalized depth; 2 finite motion;
// 3..18 depth bins; 19..34 motion magnitude bins (pixel units).
cbuffer Config : register(b0) {
 uint2 depthSize; uint2 motionSize;
 uint2 gridSize; float2 motionToPixels;
};
[numthreads(8,8,1)]
void main(uint3 id : SV_DispatchThreadID) {
 if (any(id.xy >= gridSize) || any(gridSize == 0) ||
     any(depthSize == 0) || any(motionSize == 0) ||
     any(gridSize > 64)) return;
 float2 uv = (float2(id.xy) + 0.5) / float2(gridSize);
 uint2 dp = min(uint2(uv * float2(depthSize)), depthSize - 1);
 uint2 mp = min(uint2(uv * float2(motionSize)), motionSize - 1);
 float d = depthTex.Load(int3(dp,0));
 float2 m = motionTex.Load(int3(mp,0)) * motionToPixels;
 InterlockedAdd(counters[0],1);
 if (isfinite(d) && d >= 0.0 && d <= 1.0) {
   InterlockedAdd(counters[1],1);
   uint bin = min(15u, uint(d * 16.0));
   InterlockedAdd(counters[3+bin],1);
 }
 if (all(isfinite(m)) && all(abs(m) <= 16384.0)) {
   float lengthPx = length(m);
   InterlockedAdd(counters[2],1);
   uint bin = min(15u, uint(log2(1.0+lengthPx)));
   InterlockedAdd(counters[19+bin],1);
 }
}
