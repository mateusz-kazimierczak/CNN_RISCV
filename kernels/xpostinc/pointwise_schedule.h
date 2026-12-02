// Opt-in pointwise schedules. Each accumulator retains the original reduction order.
#pragma once
#include "kernels/xpostinc/pointwise_spatial4.h"

namespace arch_project {
enum class PointwiseSchedule { S1, S2, S3, S4 };

// A compiler-ordered, alias-safe aligned load. On RV64 the exact eight bytes
// read are visible to GCC. The single output is written after its address
// is consumed; no global memory clobber or hardware fence is needed.
inline uint64_t scheduled_load8(const int8_t* address) {
#if defined(__riscv) && __riscv_xlen == 64
  uint64_t value;
  asm volatile("ld %0,%1" : "=r"(value)
               : "m"(*reinterpret_cast<const postinc::Memory<8>*>(address)));
  return value;
#else
  return packed8<8>(address);
#endif
}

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
  uint64_t shared1, first;
  if constexpr (Schedule == PointwiseSchedule::S4) {
    first = postinc::load<uint64_t, 8>(stream);
    shared1 = scheduled_load8(common + (InputChannels - 8));
  } else {
    shared1 = packed8<8>(common + (InputChannels - 8));
    first = postinc::load<uint64_t, 8>(stream);
  }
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
  } else if constexpr (Schedule == PointwiseSchedule::S4) {
    const uint64_t second = scheduled_load8(stream + (InputChannels - 8));
    mac(0, 0, first, shared0);
    const uint64_t third = scheduled_load8(stream + (2 * InputChannels - 8));
    mac(1, 0, second, shared0);
    mac(0, 1, first, shared1);
    const uint64_t fourth = scheduled_load8(stream + (3 * InputChannels - 8));
    mac(2, 0, third, shared0);
    mac(1, 1, second, shared1);
    mac(3, 0, fourth, shared0);
    mac(2, 1, third, shared1);
    mac(3, 1, fourth, shared1);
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
    // Only paired depths take a second step; odd group counts use the single-group loop.
    if constexpr (Schedule == PointwiseSchedule::S3 && InputChannels % 16 == 0)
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
    // Only paired depths take a second step; odd group counts use the single-group loop.
    if constexpr (Schedule == PointwiseSchedule::S3 && InputChannels % 16 == 0)
      scheduled_pointwise_group<true, Schedule, InputChannels, Accumulator>(sums, input, weights);
  }
};
}  // namespace arch_project
