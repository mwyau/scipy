"""Trace the original Dunnett input and compare with deterministic quadrature."""
import hashlib
import json
import math
from unittest.mock import patch
import sys

import numpy as np
import scipy
from scipy import fft, special, stats
from scipy.fft._duccfft import pyduccfft
from scipy.optimize import brentq
from scipy.stats import _multicomp as multicomp
from scipy.stats.tests.test_multicomp import TestDunnett


SEED = 189117774084579816190295271136455278291


def digest_rng(rng):
    state = json.dumps(rng.bit_generator.state, sort_keys=True)
    return hashlib.sha256(state.encode()).hexdigest()


def inputs():
    case = TestDunnett.case_3  # zero-based pytest ID 'case2'
    assert case["cis"]["twosided"][0][0] == 0.7529028025053
    return case


def run():
    case = inputs()
    rng = np.random.default_rng(SEED)
    calls = set()

    def profile(frame, event, arg):
        if event == "call":
            calls.add((frame.f_globals.get("__name__", ""), frame.f_code.co_name))
        elif event == "c_call":
            calls.add((getattr(arg, "__module__", "") or "", arg.__qualname__))

    # Verify the runtime profiler can see the actual FFT C-extension method.
    sys.setprofile(profile)
    try:
        fft.fft(np.arange(8.0))
    finally:
        sys.setprofile(None)
    positive_control = sorted([module, name] for module, name in calls
                              if module == pyduccfft.__name__)
    assert positive_control

    calls.clear()
    sys.setprofile(profile)
    try:
        result = stats.dunnett(*case["samples"], control=case["control"], rng=rng)
        rng_at_ci = digest_rng(rng)
        ci = result.confidence_interval()
    finally:
        sys.setprofile(None)
    fft_calls = sorted([module, name] for module, name in calls
                       if "fft" in module or module == pyduccfft.__name__)
    call_path = sorted([module, name] for module, name in calls
                       if module.endswith(("_multicomp", "_qmvnt", "_qmvnt_cy", "_multivariate",
                                           "_optimize"))
                       and not name.startswith("__"))

    groups = np.asarray(result._n_samples)
    df = result._df
    load = np.sqrt(groups / (groups + result._n_control))
    rho = load[:, None] * load[None, :]
    np.fill_diagonal(rho, 1)
    np.testing.assert_allclose(rho, result._rho, rtol=1e-14)

    # The shared control contributes one independent N(0,1) variable.
    # Conditional on it and on a common chi-square divisor, the groups
    # become independent normals. Integrate against those two densities.
    def tail_probability(order):
        normal, normal_weight = special.roots_hermitenorm(order)
        gamma, gamma_weight = special.roots_genlaguerre(order, df / 2 - 1)
        shifts = normal[None, :, None] * load
        half_width = np.sqrt(2 * gamma / df)[:, None, None]
        sigma = np.sqrt(1 - load**2)
        weights = gamma_weight[:, None] * normal_weight
        weights /= math.gamma(df / 2) * math.sqrt(2 * math.pi)

        def survival(t):
            upper = (t * half_width - shifts) / sigma
            lower = (-t * half_width - shifts) / sigma
            mass = np.prod(special.ndtr(upper) - special.ndtr(lower), axis=-1)
            return np.sum((1 - mass) * weights)

        return survival

    exact_t = {}
    for order in (32, 64, 128):
        sf = tail_probability(order)
        exact_t[order] = brentq(lambda t: sf(t) - 0.05, 1, 6, xtol=1e-14)

    original_objective = []
    original_probability = multicomp._pvalue_dunnett
    debug = {}

    def log_probability(*args, **kwargs):
        value = original_probability(*args, **kwargs)
        original_objective.append((np.asarray(kwargs["statistic"]).item(), np.asarray(value).item()))
        return value

    def log_minimizer(*args, **kwargs):
        res = brent_original(*args, **kwargs)
        debug.update(x=np.asarray(res.x).item(), relative_residual=np.asarray(res.fun).item(), nfev=int(res.nfev))
        return res

    brent_original = multicomp.minimize_scalar

    def calculate_ci(probability):
        repeat = stats.dunnett(*case["samples"], control=case["control"],
                               rng=np.random.default_rng(SEED))
        with patch.object(multicomp, "_pvalue_dunnett", probability), \
                patch.object(multicomp, "minimize_scalar", log_minimizer):
            return repeat.confidence_interval()

    original = calculate_ci(log_probability)
    np.testing.assert_array_equal(original.low, ci.low)
    reported_optimizer = debug.copy()
    stable = calculate_ci(lambda **kw: sf(np.asarray(kw["statistic"]).item()))
    center = (ci.high + ci.low) / 2
    standard_error = result._std * np.sqrt(1 / groups + 1 / result._n_control)
    direct_ci = center - exact_t[128] * standard_error
    reference = np.array(case["cis"]["twosided"][0])
    return {
        "scipy_file": scipy.__file__,
        "fft_extension": pyduccfft.__file__,
        "numpy": np.__version__,
        "seed": SEED,
        "pvalue": result.pvalue.tolist(),
        "rng_before_ci": rng_at_ci,
        "lower": ci.low.tolist(),
        "upper": ci.high.tolist(),
        "r_reference_lower": reference.tolist(),
        "fft_profile_positive_control": positive_control,
        "fft_calls_during_dunnett": fft_calls,
        "observed_stats_calls": call_path,
        "original_brent": reported_optimizer,
        "original_objective_samples": original_objective,
        "exact_tail_probability_at_original_t": float(sf(reported_optimizer["x"])),
        "quadrature_critical_value_by_order": exact_t,
        "quadrature_only_brent": debug,
        "quadrature_only_brent_lower": stable.low.tolist(),
        "quadrature_only_brent_agrees_with_r": bool(np.allclose(stable.low, reference, rtol=5e-3, atol=1e-5)),
        "critical_root_direct_lower": direct_ci.tolist(),
    }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
