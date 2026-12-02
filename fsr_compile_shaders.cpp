// Build-time only: compile exactly the original HLSL and flags on native Windows.
#include <windows.h>
#include <d3dcompiler.h>
#include <wrl/client.h>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iostream>
using Microsoft::WRL::ComPtr;
int main(){
 struct Shader{const wchar_t* file;const char* id;};
 const Shader shaders[]={{L"runway-scene-pool.hlsl","pack"},{L"runway-cnn.hlsl","cnn"},{L"runway-linear-texture.hlsl","compose"},{L"runway-texture-read.hlsl","read"}};
 std::ofstream out("deckbild-precompiled.h",std::ios::binary);
 if(!out)return 1;
 out<<"#pragma once\n#include <cstddef>\n";
 for(auto& s:shaders)for(auto profile:{"cs_5_1","cs_5_0"}){
   ComPtr<ID3DBlob> code,errors;
   HRESULT hr=D3DCompileFromFile(s.file,nullptr,D3D_COMPILE_STANDARD_FILE_INCLUDE,"main",profile,D3DCOMPILE_ENABLE_STRICTNESS|D3DCOMPILE_IEEE_STRICTNESS|D3DCOMPILE_OPTIMIZATION_LEVEL3,0,&code,&errors);
   if(errors)std::cerr.write(static_cast<const char*>(errors->GetBufferPointer()),errors->GetBufferSize());
   if(FAILED(hr)||!code)return 2;
   auto* bytes=static_cast<const unsigned char*>(code->GetBufferPointer());
   if(code->GetBufferSize()<32||memcmp(bytes,"DXBC",4)!=0)return 3;
   out<<"static const unsigned char deckbild_"<<s.id<<(profile[5]=='1'?"51":"50")<<"[]={\n";
   for(size_t i=0;i<code->GetBufferSize();i++){out<<unsigned(bytes[i])<<",";if((i&31)==31)out<<"\n";}
   out<<"};\n";std::cout<<s.id<<" "<<profile<<" "<<code->GetBufferSize()<<" bytes\n";
 }
 return out.good()?0:4;
}
