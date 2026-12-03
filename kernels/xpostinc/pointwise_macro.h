// Reorder complete output tiles while retaining each register reduction.
#pragma once
#include "pointwise_schedule.h"

namespace arch_project {
template <int Spatial, int PixelBlock, int ChannelBlock, int Pixels,
          int InputChannels, int OutputChannels, int OutputOffset,
          int ActivationMin, int ActivationMax, int Block, class Reduction,
          class Requantization, bool PostIncrement>
inline void pointwise_dot8_macro(const int8_t* input, const int8_t* weights,
                                 const int32_t* bias, const int32_t* descriptors,
                                 const int32_t* shifts, int8_t* output) {
  static_assert((Spatial == 2 && Block == 4) || (Spatial == 4 && Block == 2));
  static_assert(PixelBlock > 0 && PixelBlock % Spatial == 0);
  static_assert(ChannelBlock > 0 && ChannelBlock % Block == 0);
  static_assert(InputChannels % 8 == 0 && OutputChannels % Block == 0);
  static_assert(PostIncrement && Requantization::packed_output);
  static_assert(static_cast<int64_t>(Pixels) * InputChannels <= INT32_MAX &&
                static_cast<int64_t>(Pixels) * OutputChannels <= INT32_MAX);
  constexpr int Complete = Pixels - Pixels % Spatial;
  for (int first_pixel = 0; first_pixel < Complete; first_pixel += PixelBlock) {
    const int last_pixel = Complete - first_pixel < PixelBlock ? Complete : first_pixel + PixelBlock;
    for (int first_channel = 0; first_channel < OutputChannels; first_channel += ChannelBlock) {
      const int last_channel = OutputChannels - first_channel < ChannelBlock
                                   ? OutputChannels : first_channel + ChannelBlock;
      for (int pixel = first_pixel; pixel < last_pixel; pixel += Spatial) {
        for (int channel = first_channel; channel < last_channel; channel += Block) {
          typename Reduction::Accumulator acc[Spatial][Block];
#pragma GCC unroll 4
          for (int p = 0; p < Spatial; ++p) {
#pragma GCC unroll 4
            for (int c = 0; c < Block; ++c)
              acc[p][c] = bias[channel + c];
          }
          const int8_t* a = input + pixel * InputChannels;
          const int8_t* end = a + InputChannels;
          const int8_t* w = weights + channel * InputChannels;
          do {
            if constexpr (Spatial == 4)
              Reduction::template accumulate<InputChannels>(acc, a, w);
            else
              Reduction::template accumulate_postinc<Block, InputChannels>(acc, a, w);
          } while (a != end);
#pragma GCC unroll 4
          for (int c = 0; c < Block; ++c) {
            const uint64_t desc = Requantization::load(descriptors, channel + c);
#pragma GCC unroll 4
            for (int p = 0; p < Spatial; ++p)
              output[(pixel + p) * OutputChannels + channel + c] =
                  static_cast<int8_t>(Requantization::finish(acc[p][c], desc));
          }
        }
      }
    }
  }
  if constexpr (Pixels % Spatial != 0) {
    const auto* tail_input = input + Complete * InputChannels;
    auto* tail_output = output + Complete * OutputChannels;
    if constexpr (Spatial == 4)
      pointwise_dot8_spatial2<Pixels % 4, InputChannels, OutputChannels, OutputOffset,
                              ActivationMin, ActivationMax, Block, typename Reduction::Tail,
                              Requantization, PostIncrement>(
          tail_input, weights, bias, descriptors, shifts, tail_output);
    else
      pointwise_dot8_blocked<1, InputChannels, OutputChannels, OutputOffset,
                             ActivationMin, ActivationMax, Block, typename Reduction::SinglePixel,
                             Requantization, PostIncrement>(
          tail_input, weights, bias, descriptors, shifts, tail_output);
  }
}
}  // namespace arch_project
