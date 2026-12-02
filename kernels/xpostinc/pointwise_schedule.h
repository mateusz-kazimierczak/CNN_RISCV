// Opt-in pointwise schedules. Each accumulator retains the original reduction order.
#pragma once
#include "kernels/xpostinc/pointwise_spatial4.h"

namespace arch_project {
enum class PointwiseSchedule { S1, S2 };

// The four streams are pixels on 4x2, weight rows on 2x4. The two remaining
// operands are shared across all four. Pointer stepping is one group per call.
template <bool FourPixels, PointwiseSchedule Schedule, int InputChannels,
          class Accumulator, class Sums>
inline void scheduled_pointwise_group(Sums& sums, const int8_t*& input,
                                      const int8_t*& weights) {
  static_assert(InputChannels >= 8 && InputChannels % 8 == 0);
  const int8_t*& stream = FourPixels ? input : weights;
  const int8_t*& common = FourPixels ? weights : input;
  const uint64_t shared0 = postinc::load<uint64_t, 8>(common);
  const uint64_t shared1 = packed8<8>(common + (InputChannels - 8));
  const uint64_t first = postinc::load<uint64_t, 8>(stream);
  auto mac = [&](int index, int side, uint64_t operand, uint64_t shared) {
    auto& acc = FourPixels ? sums[index][side] : sums[side][index];
    acc = static_cast<Accumulator>(xqmac8_register(acc, operand, shared));
  };
  if constexpr (Schedule == PointwiseSchedule::S1) {
    const uint64_t operands[] = {first, packed8<8>(stream + (InputChannels - 8)),
                                 packed8<8>(stream + (2 * InputChannels - 8)),
                                 packed8<8>(stream + (3 * InputChannels - 8))};
#pragma GCC unroll 4
    for (int index = 0; index < 4; ++index) {
      mac(index, 0, operands[index], shared0);
      mac(index, 1, operands[index], shared1);
    }
  } else {
#pragma GCC unroll 2
    for (int index = 0; index < 4; index += 2) {
      const uint64_t a = index == 0 ? first : packed8<8>(stream + (index * InputChannels - 8));
      const uint64_t b = packed8<8>(stream + ((index + 1) * InputChannels - 8));
      mac(index, 0, a, shared0);
      mac(index + 1, 0, b, shared0);
      mac(index, 1, a, shared1);
      mac(index + 1, 1, b, shared1);
    }
  }
}

template <PointwiseSchedule Schedule, int A, int W, int Bits>
struct ScheduledPointwise2 : Qmac8PostincSpatialBlock<A, W, Bits> {
  static_assert(A == 8 && W == 8);
  using Accumulator = typename Qmac8Accumulator<Bits>::Accumulator;
  template <int Block, int InputChannels>
  static inline void accumulate_postinc(Accumulator (&sums)[2][Block], const int8_t*& input,
                                        const int8_t*& weights) {
    static_assert(Block == 4);
    scheduled_pointwise_group<false, Schedule, InputChannels, Accumulator>(sums, input, weights);
  }
};

template <PointwiseSchedule Schedule, int A, int W, int Bits>
struct ScheduledPointwise4 : Qmac8PostincSpatial4Block<A, W, Bits> {
  static_assert(A == 8 && W == 8);
  using Accumulator = typename Qmac8Accumulator<Bits>::Accumulator;
  template <int InputChannels>
  static inline void accumulate(Accumulator (&sums)[4][2], const int8_t*& input,
                                const int8_t*& weights) {
    scheduled_pointwise_group<true, Schedule, InputChannels, Accumulator>(sums, input, weights);
  }
};
}  // namespace arch_project
