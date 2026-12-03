// Packed signed INT8 dense reduction with proved offline corrected biases.
#pragma once
#include "dot8.h"
#include "kernels/xrequant/requant.h"

namespace arch_project {
template <int Batches, int Inputs, int Outputs, int Offset, int Multiplier,
          int Shift, int Minimum, int Maximum, int InputAlignment, int WeightAlignment>
inline void packed_fully_connected(const int8_t* input, const int8_t* weights,
                                   const int32_t* corrected_bias, int8_t* output) {
  static_assert(Inputs % 8 == 0);
  for (int batch = 0; batch < Batches; ++batch) {
    for (int channel = 0; channel < Outputs; ++channel) {
      const int8_t* row = weights + channel * Inputs;
      int64_t accumulator = corrected_bias[channel];
      for (int i = 0; i < Inputs; i += 8)
        accumulator = xqmac8_register(accumulator, packed8<InputAlignment>(input + i),
                                         packed8<WeightAlignment>(row + i));
      *output++ = static_cast<int8_t>(
          XRequantization::output(accumulator, Multiplier, Shift, Offset, Minimum, Maximum));
    }
    input += Inputs;
  }
}
}  // namespace arch_project
