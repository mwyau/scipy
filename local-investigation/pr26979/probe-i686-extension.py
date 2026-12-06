"""Check a linked i686 FFT extension without a full 32-bit SciPy build."""
import argparse
import hashlib
import importlib
import importlib.util
import json
from pathlib import Path
import timeit

import mpmath as mp
import numpy as np

dft = importlib.import_module("compare-dft")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("extension", type=Path)
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location("pyduccfft", args.extension)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    checks = {}
    rng = np.random.default_rng(0)
    for length in (37, 111, 146, 224):
        x = dft.failing_input() if length == 111 else rng.standard_normal(length)
        for x in (x, x.astype(np.float32), x + 1j*rng.standard_normal(length)):
            epsilon = np.finfo(x.real.dtype).eps
            for forward in (True, False):
                normalization = 0 if forward else 2
                values = module.c2c(x, (0,), forward, normalization, None, 1)
                exact = dft.direct_dft(x, range(length), 80)
                with mp.workdps(80):
                    if not forward:
                        exact = [exact[(-k) % length] / length for k in range(length)]
                    error = max(abs(dft.mp_complex(value) - ref)
                                for value, ref in zip(values, exact))
                scaled = float(error) / float(np.sum(abs(x))) * (1 if forward else length)
                assert scaled <= 8 * epsilon
                key = f"{length}/{x.dtype}/{'forward' if forward else 'inverse'}"
                checks[key] = {
                    "max_error_over_scaled_input_l1": scaled,
                    "output_sha256": hashlib.sha256(values.tobytes()).hexdigest(),
                }
    timings = {}
    for n in (111, 146, 224, 4096):
        x = rng.standard_normal(n)
        timings[n] = [t / 4000 for t in timeit.repeat(
            lambda: module.c2c(x, (0,), True, 0, None, 1), number=4000, repeat=7,
        )]
    print(json.dumps({"numpy": np.__version__, "extension": module.__file__,
                      "accuracy": checks, "seconds_per_fft": timings}, indent=2))


if __name__ == "__main__":
    main()
