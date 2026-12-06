// Tiny public-API adapter for the two exact upstream DUCC source trees.
#include <complex>
#include <vector>
#include "ducc0/fft/fftnd_impl.h"

using Complex = std::complex<double>;
using Axes = std::vector<size_t>;

extern "C" __attribute__((visibility("default")))
void probe_r2c(size_t n, const double *input, Complex *output)
{
    ducc0::cfmav<double> src(input, Axes{n});
    ducc0::vfmav<Complex> dst(output, Axes{n / 2 + 1});
    ducc0::r2c(src, dst, Axes{0}, true, 1., 1);
}

extern "C" __attribute__((visibility("default")))
void probe_c2c(size_t n, const Complex *input, Complex *output, bool forward)
{
    ducc0::cfmav<Complex> src(input, Axes{n});
    ducc0::vfmav<Complex> dst(output, Axes{n});
    ducc0::c2c(src, dst, Axes{0}, forward, forward ? 1. : 1. / n, 1);
}
