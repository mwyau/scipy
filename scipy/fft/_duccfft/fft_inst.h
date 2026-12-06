/*
 * Explicit instantiations of the DUCC transforms used by the Python binding.
 * Licensed under a 3-clause BSD style license - see LICENSE.md
 */

#include "ducc0/fft/fftnd_impl.h"

namespace DUCC0_NAMESPACE {
namespace detail_fft {

namespace {
using fft_scalar = SCIPY_DUCCFFT_SCALAR;
}

template void c2c(const cfmav<complex<fft_scalar>> &in,
  const vfmav<complex<fft_scalar>> &out, const shape_t &axes, bool forward,
  fft_scalar fct, size_t nthreads);
template void r2c(const cfmav<fft_scalar> &in,
  const vfmav<complex<fft_scalar>> &out, const shape_t &axes, bool forward,
  fft_scalar fct, size_t nthreads);
template void c2r(const cfmav<complex<fft_scalar>> &in,
  const vfmav<fft_scalar> &out, const shape_t &axes, bool forward,
  fft_scalar fct, size_t nthreads);
template void r2r_fftpack(const cfmav<fft_scalar> &in,
  const vfmav<fft_scalar> &out, const shape_t &axes, bool real2hermitian,
  bool forward, fft_scalar fct, size_t nthreads);
template void dct(const cfmav<fft_scalar> &in, const vfmav<fft_scalar> &out,
  const shape_t &axes, int type, fft_scalar fct, bool ortho, size_t nthreads);
template void dst(const cfmav<fft_scalar> &in, const vfmav<fft_scalar> &out,
  const shape_t &axes, int type, fft_scalar fct, bool ortho, size_t nthreads);

} // namespace detail_fft
} // namespace DUCC0_NAMESPACE
