// Experimental X5 depthwise delivery, store width and traversal policies.
#pragma once
#include "depthwise.h"

namespace arch_project {
template<int Order, int StoreBytes, int SpatialBlock, int B, int H, int W,
         int C, int OH, int OW, int F, int SH, int SW, int PT, int PL, int IO,
         int OO, int LO, int HI, class R, int IA, int WA>
struct ScheduledDepthwise {
  static_assert(IO == 0 && (StoreBytes == 1 || StoreBytes == 4 || StoreBytes == 8));
  static_assert(Order >= 0 && Order <= 2 && SpatialBlock >= 1);

  template<bool Inside>
  __attribute__((noinline)) static void pixel(const int8_t* input, const int8_t* weights,
      const int32_t* bias, const int32_t* desc, int y, int x, int first, int end, int8_t* out) {
    const int oy = y * SH - PT, ox = x * SW - PL;
    const int y0 = Inside || oy >= 0 ? 0 : -oy, x0 = Inside || ox >= 0 ? 0 : -ox;
    const int y1 = Inside || oy + F <= H ? F : H - oy;
    const int x1 = Inside || ox + F <= W ? F : W - ox;
    for (int ch = first; ch < end; ch += 8) {
      dw::Bank bank;
      bank.set<0>(dw::bias_pair(bias + ch));
      bank.set<1>(dw::bias_pair(bias + ch + 2));
      bank.set<2>(dw::bias_pair(bias + ch + 4));
      bank.set<3>(dw::bias_pair(bias + ch + 6));
      if constexpr (Inside) {
#pragma GCC unroll 5
        for (int fy = 0; fy < F; ++fy) {
          const auto* a = input + ((oy + fy) * W + ox) * C + ch;
          const auto* w = weights + fy * F * C + ch;
          if constexpr (Order == 1) {
            uint64_t taps[F];
#pragma GCC unroll 5
            for (int k = 0; k < F; ++k) taps[k] = packed8<WA>(w + k * C);
#if defined(__riscv)
            // Tie all row weights to this program point without an architectural fence.
            if constexpr (F == 3) asm volatile("" : "+r"(taps[0]), "+r"(taps[1]), "+r"(taps[2]) : : "memory");
            else if constexpr (F == 5) asm volatile("" : "+r"(taps[0]), "+r"(taps[1]), "+r"(taps[2]), "+r"(taps[3]), "+r"(taps[4]) : : "memory");
#endif
#pragma GCC unroll 5
            for (int k = 0; k < F; ++k) bank.mac(packed8<IA>(a + k * C), taps[k]);
          } else if constexpr (Order == 2) {
#pragma GCC unroll 3
            for (int k = 0; k < F / 2; ++k) {
              auto a0 = packed8<IA>(a + 2*k*C), w0 = packed8<WA>(w + 2*k*C);
              auto a1 = packed8<IA>(a + (2*k+1)*C), w1 = packed8<WA>(w + (2*k+1)*C);
#if defined(__riscv)
              asm volatile("" : "+r"(a0), "+r"(w0), "+r"(a1), "+r"(w1) : : "memory");
#endif
              bank.mac(a0,w0); bank.mac(a1,w1);
            }
            if constexpr (F % 2) bank.mac(packed8<IA>(a+(F-1)*C),packed8<WA>(w+(F-1)*C));
          } else {
#pragma GCC unroll 5
            for (int k = 0; k < F; ++k) bank.mac(packed8<IA>(a+k*C),packed8<WA>(w+k*C));
          }
        }
      } else {
        for (int fy = y0; fy < y1 && x0 < x1; ++fy) {
          const auto* a = input + ((oy + fy) * W + ox + x0) * C + ch;
          const auto* w = weights + (fy * F + x0) * C + ch;
          for (int fx = x0; fx < x1; ++fx) {
            if constexpr (IA == 8 && WA == 8 && C <= 2047)
              bank.mac(postinc::load<uint64_t,C>(a),postinc::load<uint64_t,C>(w));
            else {
              bank.mac(packed8<IA>(a), packed8<WA>(w));
              if (fx + 1 < x1) {a += C; w += C;}
            }
          }
        }
      }
      const uint64_t pairs[] = {bank.get<0>(),bank.get<1>(),bank.get<2>(),bank.get<3>()};
      int8_t* dest = out + ch;
      if constexpr (StoreBytes == 1) {
#pragma GCC unroll 8
        for (int lane=0; lane<8; ++lane)
          postinc::store<int8_t,1>(dest, int8_t(R::finish(int32_t(uint32_t(pairs[lane/2] >> (32*(lane%2)))), R::load(desc,ch+lane))));
      } else {
#pragma GCC unroll 2
        for (int group=0;group<8/StoreBytes;++group) {
          using Word = std::conditional_t<StoreBytes==8,uint64_t,uint32_t>;
          Word packed=0;
#pragma GCC unroll 8
          for (int i=0;i<StoreBytes;++i) {
            const int lane = group*StoreBytes+i;
            const int32_t acc = int32_t(uint32_t(pairs[lane/2] >> (32*(lane%2))));
            packed |= Word(uint8_t(R::finish(acc,R::load(desc,ch+lane)))) << (8*i);
          }
          if ((reinterpret_cast<uintptr_t>(dest) & (StoreBytes-1)) == 0)
            postinc::store<Word,StoreBytes>(dest,packed);
          else {
            for (int i=0;i<StoreBytes;++i) postinc::store<int8_t,1>(dest,int8_t(uint8_t(packed >> (8*i))));
          }
        }
      }
    }
  }
  static void run(const int8_t* input, const int8_t* weights, const int32_t* bias,
                  const int32_t* desc, const int32_t* s, int8_t* out, const int32_t* regions) {
    if constexpr (C % 8) {
      DepthwiseBank8<B,H,W,C,OH,OW,F,SH,SW,PT,PL,IO,OO,LO,HI,R,IA,WA>::run(input,weights,bias,desc,s,out,regions);
    } else {
      for(int b=0;b<B;++b) {
        for(int y=0;y<OH;++y) for(int x0=0;x0<OW;x0+=SpatialBlock) {
          constexpr int step=SpatialBlock==1?C:8;
          for(int group=0;group<C;group+=step) {
            for(int x=x0;x<OW && x<x0+SpatialBlock;++x) {
              const int oy=y*SH-PT,ox=x*SW-PL;
              const auto* corrected=bias+regions[y*OW+x]*C;
              auto* dest=out+(y*OW+x)*C;
              if(oy>=0 && ox>=0 && oy+F<=H && ox+F<=W)
                pixel<true>(input,weights,corrected,desc,y,x,group,group+step,dest);
              else pixel<false>(input,weights,corrected,desc,y,x,group,group+step,dest);
            }
          }
        }
        input+=H*W*C; out+=OH*OW*C;
      }
    }
  }
};
}  // namespace arch_project
namespace arch_project {
template<int Order,int StoreBytes,int SpatialBlock,int B,int H,int W,int C,int OH,int OW,
         int F,int SH,int SW,int PT,int PL,int IO,int OO,int LO,int HI,class R,int IA,int WA>
inline void depthwise_scheduled(const int8_t* a,const int8_t* w,const int32_t* b,
    const int32_t* m,const int32_t* s,int8_t* out,const int32_t* regions) {
  ScheduledDepthwise<Order,StoreBytes,SpatialBlock,B,H,W,C,OH,OW,F,SH,SW,PT,PL,IO,OO,LO,HI,R,IA,WA>::run(a,w,b,m,s,out,regions);
}
}
