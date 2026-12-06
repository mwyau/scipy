"""Swap only the FFTs imported into CBC lattice construction and explain its ties."""
import argparse
from collections import Counter
import importlib
import json
import math
from pathlib import Path
from unittest.mock import patch

import numpy as np
from scipy import stats
from scipy.stats import _qmvnt

reference = importlib.import_module("compare-dft")
dunnett = importlib.import_module("investigate-dunnett")


def matlab_case():
    covariance = np.array([
        [6.21786909, 0.2333667, 7.95506077],
        [0.2333667, 29.67390923, 16.53946426],
        [7.95506077, 16.53946426, 19.17725252],
    ])
    rng = np.random.default_rng(2967390923)
    value = stats.multivariate_t(shape=covariance, df=1.9559939787727658).cdf(
        [0, 0, 0], random_state=rng,
    )
    # A centered Student t has the same orthant probability as the
    # centered normal because its common independent scale is positive.
    pairs = [(0, 1), (0, 2), (1, 2)]
    exact = 1 / 8 + sum(math.asin(covariance[a, b] / math.sqrt(
        covariance[a, a] * covariance[b, b]
    )) for a, b in pairs) / (4 * math.pi)
    return {"value": float(value), "closed_form": exact, "matlab_reference": 0.2523}


def replay(transform=None, inverse_transform=None):
    raw_lattice = _qmvnt._cbc_lattice
    lattice_calls = Counter()
    decisions = {}

    def record_lattice(ndim, requested):
        lattice, prime = raw_lattice(ndim, requested)
        integers = tuple(np.rint(lattice * prime).astype(int).tolist())
        lattice_calls[(ndim, requested, int(prime), integers)] += 1
        return lattice, prime

    def forward_probe(x):
        real, complex_fft = transform
        return complex_fft(x) if np.iscomplexobj(x) else real(x)

    def inverse_probe(x):
        return inverse_transform[1](x, False)

    forward = _qmvnt.fft if transform is None else forward_probe
    inverse = _qmvnt.ifft if inverse_transform is None else inverse_probe
    case = dunnett.inputs()
    rng = np.random.default_rng(dunnett.SEED)
    with patch.multiple(_qmvnt, _cbc_lattice=record_lattice, fft=forward, ifft=inverse):
        result = stats.dunnett(*case["samples"], control=case["control"], rng=rng)
        before_ci = dunnett.digest_rng(rng)
        interval = result.confidence_interval()
        after_ci = dunnett.digest_rng(rng)
        dunnett_lattices = lattice_calls.copy()
        lattice_calls.clear()
        matlab = matlab_case()
        matlab["lattice_calls"] = [{"generator": g, "prime": p, "count": count}
                                   for (_, _, p, g), count in lattice_calls.items()]
    lattice_calls = dunnett_lattices
    for dim, requested, prime, generator in lattice_calls:
        if (prime, generator) not in decisions:
            decisions[(prime, generator)] = exact_cbc_cost(prime, generator, forward, inverse)
    return {
        "lower": interval.low.tolist(),
        "pvalue": result.pvalue.tolist(),
        "pre_interval_rng": before_ci,
        "post_interval_rng": after_ci,
        "matlab_orthant_test": matlab,
        "calls": [
            {"dimensions": d, "requested": requested, "prime": p, "generator": g,
             "number_of_calls": count, "arithmetic": decisions[(p, g)]}
            for (d, requested, p, g), count in lattice_calls.items()
        ],
    }


def fix_generators(results):
    """Run the untouched optimizer and integration against each tied lattice."""
    case = dunnett.inputs()
    old = results["old_ducc"]["calls"][0]
    new = results["new_ducc"]["calls"][0]
    outcomes = []
    for call in (old, new):
        prime = call["prime"]
        first = call["generator"][1]
        for second in call["arithmetic"][1]["exact_minimizer_generators"]:
            generator = (1, first, second)

            def frozen(dimension, requested):
                assert (dimension, requested) == (3, 300)
                return np.asarray(generator) / prime, prime

            with patch.object(_qmvnt, "_cbc_lattice", frozen):
                result = stats.dunnett(*case["samples"], control=case["control"],
                                       rng=np.random.default_rng(dunnett.SEED))
                ci = result.confidence_interval()
                matlab = matlab_case()
            outcomes.append({"generator": generator, "lower": float(ci.low[0]),
                             "matlab_orthant_test": matlab})
    return outcomes


def exact_cbc_cost(prime, generator, fft, ifft):
    m = (prime - 1) // 2
    g = _qmvnt._primitive_root(prime)
    assert len(generator) == 3
    perms = [min((a := pow(g, j, prime)), prime - a) for j in range(m)]
    # B2(x) = x^2 - x + 1/6. Store its exact rational numerator over 6*p^2.
    denominator = 6 * prime**2
    c = [6*p*p - 6*p*prime + prime**2 for p in perms]
    cp = np.asarray(perms) / prime
    floating_c = cp * cp - cp + 1 / 6
    fc = fft(floating_c)
    trace = []
    previous = 0
    q = [1] * m
    floating_q = np.ones(m)
    for value in generator[1:]:
        q = [q[j] * (denominator + c[(previous-j) % m]) for j in range(m)]
        floating_q = floating_q * (1 + np.r_[
            floating_c[:previous+1][::-1], floating_c[previous+1:][::-1],
        ])
        floating_cost = ifft(fc * fft(floating_q)).real
        # Keep every operation exact. Doubling q gives slices without a
        # modulo operation per product in the O(m^2) verifier.
        reversed_q = q[:1] + q[:0:-1]
        doubled_q = reversed_q + reversed_q
        costs = [
            sum(a*b for a, b in zip(c, doubled_q[(m-w)%m:(m-w)%m + m]))
            for w in range(m)
        ]
        minimum = min(costs)
        tied = [i for i, cost in enumerate(costs) if cost == minimum]
        runner_up = min(cost for cost in costs if cost > minimum)
        winner = perms.index(value)
        assert winner == np.argmin(floating_cost)
        trace.append({
            "forward_length": m,
            "chosen_index": winner,
            "chosen_generator": value,
            "exact_minimizer_indices": tied,
            "exact_minimizer_generators": [perms[i] for i in tied],
            "floating_cost_at_exact_minima": [float(floating_cost[i]) for i in tied],
            "exact_next_cost_gap": (runner_up - minimum) / denominator**(len(trace) + 2),
            "exact_argmin": winner in tied,
        })
        previous = winner
    return trace


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("libraries", nargs="*", type=Path)
    args = parser.parse_args()
    assert len(args.libraries) in (0, 2)
    results = {"installed_ducc": replay()}
    if args.libraries:
        old, new = map(reference.bridge, args.libraries)
        results["old_ducc"] = replay(old, old)
        results["new_ducc"] = replay(new, new)
        results["old_forward_new_inverse"] = replay(old, new)
        results["new_forward_old_inverse"] = replay(new, old)
        results["fixed_lattices"] = fix_generators(results)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
