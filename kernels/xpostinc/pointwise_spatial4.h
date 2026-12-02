// Experimental X5 four-pixel, two-output-channel 1x1 kernel.
#pragma once

#include "kernels/rv64imc/pointwise.h"
#include "kernels/xpostinc/pointwise.h"

namespace arch_project {
template <int InputAlignment, int WeightAlignment, int AccumulatorBits>
struct Qmac8PostincSpatial4Block {
  static_assert(InputAlignment == 8 && WeightAlignment == 8);
  using Accumulator = typename Qmac8Accumulator<AccumulatorBits>::Accumulator;
  using Tail = Qmac8PostincSpatialBlock<InputAlignment, WeightAlignment, AccumulatorBits>;

  template <int InputChannels>
  static inline void accumulate(Accumulator (&sum)[4][2],
                                const int8_t*& input, const int8_t*& weights) {
    const uint64_t w0 = postinc::load<uint64_t, 8>(weights);
    const uint64_t w1 = packed8<WeightAlignment>(weights + InputChannels - 8);
    const uint64_t a0 = postinc::load<uint64_t, 8>(input);
    sum[0][0] = static_cast<Accumulator>(xqmac8_register(sum[0][0], a0, w0));
    sum[0][1] = static_cast<Accumulator>(xqmac8_register(sum[0][1], a0, w1));
#pragma GCC unroll 3
    for (int lane = 1; lane < 4; ++lane) {
      const uint64_t a = packed8<InputAlignment>(input + lane * InputChannels - 8);
      sum[lane][0] = static_cast<Accumulator>(xqmac8_register(sum[lane][0], a, w0));
      sum[lane][1] = static_cast<Accumulator>(xqmac8_register(sum[lane][1], a, w1));
    }
  }
};

template <int Pixels, int InputChannels, int OutputChannels, int OutputOffset,
          int ActivationMin, int ActivationMax, int Block, class Reduction,
          class Requantization, bool PostIncrement>
inline void pointwise_dot8_spatial4(const int8_t* input, const int8_t* weights,
                                   const int32_t* corrected_biases,
                                   const int32_t* multipliers,
                                   const int32_t* shifts, int8_t* output) {
  static_assert(Block == 2 && PostIncrement && Requantization::packed_output);
  static_assert(Pixels > 0 && InputChannels > 0 && OutputChannels > 0);
  static_assert(InputChannels % 8 == 0 && OutputChannels % Block == 0);
  static_assert(static_cast<int64_t>(Pixels) * InputChannels <= INT32_MAX &&
                static_cast<int64_t>(Pixels) * OutputChannels <= INT32_MAX);
  constexpr int complete_pixels = Pixels - Pixels % 4;
  for (int pixel = 0; pixel < complete_pixels; pixel += 4) {
    for (int oc = 0; oc < OutputChannels; oc += Block) {
      typename Reduction::Accumulator sum[4][Block];
#pragma GCC unroll 4
      for (int lane = 0; lane < 4; ++lane) {
        sum[lane][0] = corrected_biases[oc];
        sum[lane][1] = corrected_biases[oc + 1];
      }
      const int8_t* activation = input + pixel * InputChannels;
      const int8_t* end = activation + InputChannels;
      const int8_t* weight = weights + oc * InputChannels;
      do {
        Reduction::template accumulate<InputChannels>(sum, activation, weight);
      } while (activation != end);
#pragma GCC unroll 2
      for (int ch = 0; ch < Block; ++ch) {
        const uint64_t descriptor = Requantization::load(multipliers, oc + ch);
#pragma GCC unroll 4
        for (int lane = 0; lane < 4; ++lane)
          output[(pixel + lane) * OutputChannels + oc + ch] =
              static_cast<int8_t>(Requantization::finish(sum[lane][ch], descriptor));
      }
    }
  }
  if constexpr (Pixels % 4 != 0)
    pointwise_dot8_spatial2<Pixels % 4, InputChannels, OutputChannels, OutputOffset,
                            ActivationMin, ActivationMax, Block, typename Reduction::Tail,
                            Requantization, PostIncrement>(
        input + complete_pixels * InputChannels, weights, corrected_biases, multipliers,
        shifts, output + complete_pixels * OutputChannels);
}
}  // namespace arch_project
