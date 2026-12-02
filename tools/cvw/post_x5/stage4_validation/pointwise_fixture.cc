// Compile against the fixed X5 kernels. Generated fixture data come from the Python oracle.
#define ARCH_PROJECT_PROJECT_NUMERICS 1
#include "kernels/project/quantization.h"
#include "kernels/rv64imc/pointwise.h"
#include "kernels/xpostinc/pointwise.h"
#include "kernels/xrequant/requant.h"
#include "vectors.h"

template <int Pixels, int Channels, int Outputs, int Block, bool Spatial, bool Postinc>
bool check(const int8_t* x, const int8_t* w, const int32_t* bias,
           const int32_t* descriptors, const int8_t* expected) {
  // Byte stores are legal at an odd address. Both guards must survive every tile.
  alignas(8) int8_t guarded[Pixels * Outputs + 2];
  for (auto& byte : guarded) byte = 93;
  using namespace arch_project;
  using Blocked = std::conditional_t<Postinc, Qmac8PostincBlock<8, 8, 64>, Qmac8Block<1, 1, 64>>;
  using Paired = std::conditional_t<Postinc, Qmac8PostincSpatialBlock<8, 8, 64>, Qmac8SpatialBlock<1, 1, 64>>;
  if constexpr (Spatial) {
    pointwise_dot8_spatial2<Pixels, Channels, Outputs, -3, -100, 96, Block, Paired, XRequantization, Postinc>(
        x, w, bias, descriptors, nullptr, guarded + 1);
  } else {
    pointwise_dot8_blocked<Pixels, Channels, Outputs, -3, -100, 96, Block, Blocked, XRequantization, Postinc>(
        x, w, bias, descriptors, nullptr, guarded + 1);
  }
  for (int i = 0; i < Pixels * Outputs; ++i) {
    if (guarded[i + 1] != expected[i]) return false;
  }
  return guarded[0] == 93 && guarded[Pixels * Outputs + 1] == 93;
}

template <int P, int K, int C, int B, bool Spatial>
bool check_paths(const int8_t* aligned_input, const int8_t* aligned_weights, const int8_t* skew_input,
                 const int8_t* skew_weights, const int32_t* bias, const int32_t* desc, const int8_t* expected) {
  return check<P, K, C, B, Spatial, true>(aligned_input, aligned_weights, bias, desc, expected) &&
         check<P, K, C, B, Spatial, false>(skew_input + 1, skew_weights + 3, bias, desc, expected);
}

#if defined(STAGE4_TEST_SPATIAL4)
#include "kernels/xpostinc/pointwise_spatial4.h"

template <int P, int K, int C>
bool check_four(const int8_t* input, const int8_t* weights, const int32_t* bias,
                const int32_t* descriptors, const int8_t* expected) {
  using namespace arch_project;
  alignas(8) int8_t guarded[P*C + 2];
  for (auto& byte : guarded) byte = 93;
  pointwise_dot8_spatial4<P, K, C, -3, -100, 96, 2, Qmac8PostincSpatial4Block<8, 8, 64>,
                          XRequantization, true>(
      input, weights, bias, descriptors, nullptr, guarded + 1);
  for (int i = 0; i < P*C; ++i) {
    if (guarded[i + 1] != expected[i]) return false;
  }
  return guarded[0] == 93 && guarded[P*C + 1] == 93;
}
#endif

int main() {
  return all_fixtures() ? 0 : 1;
}
