"""Reconstruct the CI input and compare outputs against direct mpmath DFTs."""
import argparse
import ctypes
import hashlib
import itertools
import json
import math
from pathlib import Path

import mpmath as mp
import numpy as np


N = 111
K = 75
EXPECTED_LENGTHS = [
    180, 55, 125, 75, 111, 17, 29, 44, 95, 78,
    96, 148, 66, 47, 95, 182, 96, 89, 173, 33,
]
EXPECTED_SHA256 = "bf7e14dccc20fcb512c2d6405ebe8bd23d2b678aba9f57721270ccb0be0cb7f8"
CI = {
    "fft": (0.052872901195041955, 0.035832755596364396),
    "czt": (0.05287290119503526, 0.03583275559636292),
}


def failing_input():
    rng = np.random.RandomState(0)
    lengths = rng.randint(8, 200, 20)
    assert lengths.tolist() == EXPECTED_LENGTHS
    for length in lengths:
        sample = rng.random(length)
        if length == N:
            break
    assert hashlib.sha256(sample.astype("<f8").tobytes()).hexdigest() == EXPECTED_SHA256
    # The traceback elides the middle of the array and truncates one value.
    first = [0.90494835, 0.29655627, 0.99201124, 0.24942004, 0.10590615,
             0.95095261, 0.23342026, 0.68976827]
    last = [0.44203564, 0.51995237, 0.69395641, 0.09088573,
            0.2277595, 0.41030156, 0.62329467, 0.88696078]
    np.testing.assert_array_equal(np.round(sample[:len(first)], 8), first)
    np.testing.assert_array_equal(np.round(sample[-len(last):], 8), last)
    return sample


def mp_float(value):
    numerator, denominator = float(value).as_integer_ratio()
    return mp.mpf(numerator) / denominator


def mp_complex(value):
    return mp.mpc(mp_float(value.real), mp_float(value.imag))


def direct_dft(samples, bins, digits):
    with mp.workdps(digits):
        size = len(samples)
        roots = [mp.exp(-2j * mp.pi * k / size) for k in range(size)]
        values = [mp_complex(sample) for sample in samples]
        return [
            mp.fsum(value * roots[(j * k) % size] for j, value in enumerate(values))
            for k in bins
        ]


def errors(value, reference, input_l1):
    delta = mp_complex(value) - reference
    return {
        "value": [float(value.real), float(value.imag)],
        "error_real": float(delta.real),
        "error_imag": float(delta.imag),
        "absolute": float(abs(delta)),
        "relative": float(abs(delta) / abs(reference)),
        "absolute_over_input_l1": float(abs(delta) / input_l1),
        "component_ulp": [
            float(err / math.ulp(float(component))) if component != 0 else None
            for err, component in ((delta.real, reference.real), (delta.imag, reference.imag))
        ],
    }


def comparison(values, reference, input_l1):
    rows = [errors(value, ref, input_l1) for value, ref in zip(values, reference)]
    absolute = np.array([row["absolute"] for row in rows])
    return {
        "bin_75": rows[K],
        "max_absolute": float(absolute.max()),
        "max_absolute_bin": int(absolute.argmax()),
        "rms": float(np.sqrt(np.mean(absolute**2))),
        "relative_l2": float(np.linalg.norm(absolute) / np.linalg.norm(np.complex128(reference))),
        "max_absolute_over_input_l1": float(absolute.max() / input_l1),
        "bins": rows,
    }


def bridge(library):
    dll = ctypes.CDLL(str(library.resolve()))
    pointer = np.ctypeslib.ndpointer(flags="C_CONTIGUOUS")
    dll.probe_r2c.argtypes = [ctypes.c_size_t, pointer, pointer]
    dll.probe_c2c.argtypes = [ctypes.c_size_t, pointer, pointer, ctypes.c_bool]
    dll.probe_r2c.restype = dll.probe_c2c.restype = None

    def real(x):
        half = np.empty(x.size // 2 + 1, dtype=np.complex128)
        dll.probe_r2c(x.size, x, half)
        return np.r_[half, half[1:(-1 if x.size % 2 == 0 else None)].conj()[::-1]]

    def complex_fft(x, forward=True):
        x = np.ascontiguousarray(x, dtype=np.complex128)
        out = np.empty_like(x)
        dll.probe_c2c(x.size, x, out, forward)
        return out

    return real, complex_fft


def czt_stages(sample, backends, sizes):
    """Swap only DUCC transforms, using identical NumPy chirps and padding."""
    n = sample.size
    k = np.arange(n)
    chirp = np.exp(-(1j * np.pi * ((k**2) % (2*n))) / n)
    modulated = sample * (1.**-k * chirp)
    kernel = 1 / np.hstack((chirp[n-1:0:-1], chirp))
    nfft = sizes
    pad = lambda x: np.pad(x, (0, nfft - x.size))
    kernel_ffts = {name: fft(pad(kernel)) for name, fft in backends.items()}
    input_ffts = {name: fft(pad(modulated)) for name, fft in backends.items()}
    stages = {}
    for a, b, c in itertools.product(backends, repeat=3):
        inverse = backends[c](kernel_ffts[a] * input_ffts[b], False)
        stages[f"{a}/{b}/{c}"] = inverse[n-1:2*n-1] * chirp
    return stages, kernel_ffts, input_ffts, modulated, kernel, chirp


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scipy", action="store_true")
    parser.add_argument("--bridge", type=Path, nargs=2, metavar=("OLD", "NEW"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    sample = failing_input()
    bins = range(N) if args.scipy or args.bridge else [K]
    low = direct_dft(sample, bins, 80)
    reference = direct_dft(sample, bins, 120)
    with mp.workdps(120):
        bin75 = reference[K if len(reference) > 1 else 0]
        input_l1 = mp.fsum(mp_float(value) for value in sample)
        ci = {name: errors(complex(*value), bin75, input_l1) for name, value in CI.items()}
        ci_delta = abs(mp.mpc(*map(mp_float, CI["czt"])) - mp.mpc(*map(mp_float, CI["fft"])))
        result = {
            "numpy": np.__version__,
            "input_sha256_le_binary64": EXPECTED_SHA256,
            "bin_75_reference_real": mp.nstr(bin75.real, 90),
            "bin_75_reference_imag": mp.nstr(bin75.imag, 90),
            "max_80_vs_120_digits_difference": float(max(abs(a-b) for a, b in zip(low, reference))),
            "input_l1": float(input_l1),
            "bin_75_cancellation": float(input_l1 / abs(bin75)),
            "ci": ci,
            "ci_pair_absolute_delta": float(ci_delta),
            "ci_pair_relative_to_fft": float(ci_delta / abs(mp_complex(complex(*CI["fft"])))),
            "ci_pair_absolute_over_input_l1": float(ci_delta / input_l1),
        }

        if args.scipy:
            import scipy
            from scipy import fft, signal
            from scipy.fft._duccfft import pyduccfft

            outputs = {"fft": fft.fft(sample), "czt": signal.czt(sample),
                       "zoom_fft": signal.zoom_fft(sample, [0, 2])}
            result["scipy"] = {
                "version": scipy.__version__, "file": scipy.__file__, "extension": pyduccfft.__file__,
                "czt_nfft": signal.CZT(N)._nfft,
                "zoom_nfft": signal.ZoomFFT(N, [0, 2])._nfft,
                "czt_vs_fft_max_relative_bin": int(np.argmax(abs(outputs["czt"] - outputs["fft"]) / abs(outputs["fft"]))),
                "czt_vs_fft_violations": np.flatnonzero(abs(outputs["czt"] - outputs["fft"]) > 1e-13 * abs(outputs["fft"])).tolist(),
                "outputs": {name: comparison(value, reference, input_l1) for name, value in outputs.items()},
            }

        if args.bridge:
            real_fns, fft_fns = {}, {}
            for name, path in zip(("old", "new"), args.bridge):
                real_fns[name], fft_fns[name] = bridge(path)
            result["standalone"] = {
                name: {"library": str(path.resolve()), **comparison(real_fns[name](sample), reference, input_l1)}
                for name, path in zip(("old", "new"), args.bridge)
            }
            nfft = result.get("scipy", {}).get("czt_nfft", 224)
            stages, kernel_ffts, input_ffts, modulated, kernel, chirp = czt_stages(sample, fft_fns, nfft)
            baked = mp_complex(chirp[K]) * mp.fsum(
                mp_complex(value) * mp_complex(kernel[N-1+K-j])
                for j, value in enumerate(modulated)
            )
            result["stage_mix"] = {
                "nfft": nfft,
                "exact_convolution_of_rounded_chirps_and_input": errors(complex(baked), bin75, input_l1),
                "kernel_fft_max_delta": float(max(abs(kernel_ffts["old"] - kernel_ffts["new"]))),
                "modulated_input_fft_max_delta": float(max(abs(input_ffts["old"] - input_ffts["new"]))),
                "outputs": {key: errors(out[K], bin75, input_l1) for key, out in stages.items()},
            }
    encoded = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(encoded)
    else:
        print(encoded, end="")


if __name__ == "__main__":
    main()
