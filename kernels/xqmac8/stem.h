// One signed RGB patch, reused for all output channels. No whole-image im2col.
#pragma once
#include "dot8.h"
#include "kernels/xrequant/requant.h"

namespace arch_project {
template<int H,int W,int OC,int OH,int OW,int PT,int PL,class Requantization=XRequantization,int Schedule=0>
inline void stem_qmac8(const int8_t* input,const int32_t* packed_weights,
    const int32_t* biases,const int32_t* regions,const int32_t* descriptors,int8_t* output){
  const auto* weights=reinterpret_cast<const int8_t*>(packed_weights);
  for(int y=0;y<OH;++y)for(int x=0;x<OW;++x){
    const int oy=2*y-PT,ox=2*x-PL;
    uint64_t patch[4]={0,0,0,0};
    // Missing spatial taps and the five padding lanes are signed integer zero.
#pragma GCC unroll 3
    for(int fy=0;fy<3;++fy){
#pragma GCC unroll 3
      for(int fx=0;fx<3;++fx){
        if(oy+fy>=0 && oy+fy<H && ox+fx>=0 && ox+fx<W){
          const auto* pixel=input+((oy+fy)*W+ox+fx)*3;
#pragma GCC unroll 3
          for(int c=0;c<3;++c){
            const int lane=(fy*3+fx)*3+c;
            patch[lane/8]|=uint64_t(uint8_t(pixel[c]))<<(8*(lane%8));
          }
        }
      }
    }
    const int32_t* corrected=biases+regions[y*OW+x]*OC;
    if constexpr (Schedule == 2) {
      int ch = 0;
      for (; ch + 1 < OC; ch += 2) {
        int64_t first = corrected[ch], second = corrected[ch+1];
#pragma GCC unroll 4
        for (int k = 0; k < 4; ++k) {
          auto w0 = packed8<8>(weights + ch*32 + k*8);
          auto w1 = packed8<8>(weights + (ch+1)*32 + k*8);
#if defined(__riscv) && __riscv_xlen == 64
          asm volatile("" : "+r"(w0), "+r"(w1) : : "memory");
#endif
          first = xqmac8_register(first, patch[k], w0);
          second = xqmac8_register(second, patch[k], w1);
        }
        *output++ = int8_t(Requantization::finish(first, Requantization::load(descriptors, ch)));
        *output++ = int8_t(Requantization::finish(second, Requantization::load(descriptors, ch+1)));
      }
      if (ch < OC) {
        int64_t accumulator = corrected[ch];
#pragma GCC unroll 4
        for (int k = 0; k < 4; ++k)
          accumulator = xqmac8_register(accumulator, patch[k], packed8<8>(weights + ch*32 + k*8));
        *output++ = int8_t(Requantization::finish(accumulator, Requantization::load(descriptors, ch)));
      }
    } else if constexpr (Schedule == 1) {
      for (int ch = 0; ch < OC; ++ch) {
        auto w0 = packed8<8>(weights + ch*32);
        auto w1 = packed8<8>(weights + ch*32 + 8);
        auto w2 = packed8<8>(weights + ch*32 + 16);
        auto w3 = packed8<8>(weights + ch*32 + 24);
#if defined(__riscv) && __riscv_xlen == 64
        asm volatile("" : "+r"(w0), "+r"(w1), "+r"(w2), "+r"(w3) : : "memory");
#endif
        int64_t accumulator = corrected[ch];
        accumulator = xqmac8_register(accumulator, patch[0], w0);
        accumulator = xqmac8_register(accumulator, patch[1], w1);
        accumulator = xqmac8_register(accumulator, patch[2], w2);
        accumulator = xqmac8_register(accumulator, patch[3], w3);
        *output++ = int8_t(Requantization::finish(accumulator, Requantization::load(descriptors, ch)));
      }
    } else {
#pragma GCC unroll 1
    for(int ch=0;ch<OC;++ch){
      int64_t acc=corrected[ch];
      acc=xqmac8_register(acc,patch[0],packed8<8>(weights+ch*32));
      acc=xqmac8_register(acc,patch[1],packed8<8>(weights+ch*32+8));
      acc=xqmac8_register(acc,patch[2],packed8<8>(weights+ch*32+16));
      acc=xqmac8_register(acc,patch[3],packed8<8>(weights+ch*32+24));
      *output++=int8_t(Requantization::finish(acc,Requantization::load(descriptors,ch)));
    }
    }
  }
}
}
