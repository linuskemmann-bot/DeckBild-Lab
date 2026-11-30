// Optional semantic probe. Disabled by default; do not activate for normal play.
texture2D DeckBildLabDepth : DEPTH;
texture2D DeckBildLabColor : COLOR;
sampler2D DeckBildLabDepthSampler { Texture=DeckBildLabDepth; };
sampler2D DeckBildLabColorSampler { Texture=DeckBildLabColor; };
void VS(uint id:SV_VertexID,out float4 pos:SV_Position,out float2 uv:TEXCOORD0){uv=float2((id<<1)&2,id&2);pos=float4(uv*float2(2,-2)+float2(-1,1),0,1);}
float4 PS(float4 p:SV_Position,float2 uv:TEXCOORD0):SV_Target {return tex2D(DeckBildLabColorSampler,uv);}
// This diagnostic texture is only sampled if explicitly enabled; never auto-enable.
float4 DepthPreview(float4 p:SV_Position,float2 uv:TEXCOORD0):SV_Target {float z=tex2D(DeckBildLabDepthSampler,uv).r;return float4(z,z,z,1);}
technique DeckBildLabDepthPreview < enabled=false; > {pass {VertexShader=VS;PixelShader=DepthPreview;}}
