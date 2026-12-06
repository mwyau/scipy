# Root causes of the remaining SciPy PR #26979 failures

| Finding | Classification | Controlled evidence |
| --- | --- | --- |
| Dunnett confidence interval | `CONFIRMED_DUCC_REGRESSION` in observable SciPy behavior | The CI baseline passes. The new DUCC produces the exact failing Linux value by switching among truly tied lattice generators. |
| Multivariate t MATLAB comparison | `CONFIRMED_DUCC_REGRESSION` through the same lattice mechanism | The native default builds pass. Replaying the alternate tied lattice reproduces the CI discrepancy, and a closed-form orthant probability identifies the integration error. |
| CZT `test_1D` | `CONFIRMED_TEST_TOLERANCE_ISSUE` with a numerically acceptable rounding change | An independent DFT places both reported macOS values within 0.36 binary64 epsilon times the input L1 norm. Their errors have opposite real components at a strongly cancelled coefficient. |
| i686 `pyduccfft.cxx` | `COMPILER_RESOURCE_LIMITATION` | The exact CI compiler command fails in isolation with a 32-bit `cc1plus` at 4,041 MiB peak virtual memory. An allocation of 32 MiB returns `ENOMEM`. Reducing debug detail makes the same optimized source compile. |
| Sparse interior-point `linprog` in the Linux coverage job | `CONFIRMED_EXISTING_SCIPY_FAILURE` | The same two test IDs and status 4 messages occur on the exact CI parent in its Linux coverage workflow. |

The original failure cohort used SciPy merge `e6d9afbd91f05015d6ef1152e2d0386a53107188` and baseline `5d9605d01d086dbaa1f41f48636f39adabca85af`. The PR head is `af72e97dc93714a5ceccba466d9253d3e5a8e236`. GitHub subsequently advertised merge `cb90818b86a0cfa11030b4cc03315c821a8389a3`. The old and new vendored DUCC revisions are `9837f9c243edea395a94af7995ea493919cff483` and `2806c485a215fa9be1594f4c1ea36423202a741d`. The controlled builds and reproductions below use the actual CI parent and merge. [Revision and environment manifest](environment.md)

## Dunnett and the multivariate t comparison

The untouched `TestDunnett.test_against_R_multicomp_glht[two-sided-case2]` passes on the baseline and fails on the CI merge. The lower bound changes from `0.7501090635096048` to `0.7411062282100094`, exactly the representative Linux job's result. The R reference is `0.7529028025053` with `rtol=0.005` and `atol=1e-5`. The same local pass/fail split occurs with NumPy 2.0.0 and 2.5.5. The test uses `default_rng(189117774084579816190295271136455278291)`. [Linux CI](https://github.com/scipy/scipy/actions/runs/47407041576/job/145300438678) · [Windows ARM64 CI](https://github.com/scipy/scipy/actions/runs/47407041768/job/145300343778) · [Native pytest results](results/pytest-ci.txt)

The runtime path is `stats/_multicomp.py` → `multivariate_t.cdf` → `stats/_qmvnt.py::_qmvt` → `_cbc_lattice`. The lattice uses imported `fft` and `ifft` aliases to evaluate candidate costs and calls `.real.argmin()`. A Python/C call trace observes the loaded DUCC extension during the original test. An explicit call to `scipy.fft.fft` serves as the profiler's positive control. The 3-dimensional lattice rounds a request for 300 points per batch down to prime 293, so each cost evaluation uses FFTs of length 146.

Exact integer evaluation of the Bernoulli-polynomial cost gives an exact first-stage tie between generator components 81 and 123 (indices 44 and 102). The next exact cost is about `6.69e-5` higher. The floating cost differences within the tie are about `1e-16` and reverse sign across the old and new forward transforms. The second stage also has an exact tie. The `_qmvt_inner` integration receives different lattice points with hashes of the RNG state identical before and after the confidence-interval calculation. Brent's minimizer then sees different sampled t-tail probabilities.

The table comes from replacing only those two imported FFT aliases in the same baseline or PR SciPy process. Either installed base gives the same results. Forcing each explicit lattice vector also reproduces the corresponding CI lower bound and CDF.

| CBC forward FFT | CBC inverse FFT | Generator, prime 293 | Dunnett first lower bound | MATLAB test CDF estimate |
| --- | --- | --- | ---: | ---: |
| Old | Old | `(1,123,81)` | 0.7501090635096048 | 0.25225621054765623 |
| Old | New | `(1,123,81)` | 0.7501090635096048 | 0.25225621054765623 |
| New | Old | `(1,81,123)` | 0.7472524682069626 | 0.25293925402140566 |
| New | New | `(1,81,115)` | 0.7411062282100094 | 0.2522107274881444 |

The new forward path flips the first tie. The inverse path influences the second tie once the new forward path selected 81. The CI coverage job's alternate Dunnett error is `0.00565033`, and its MATLAB error is `0.00063925`. Both match the `(1,81,123)` row to printed precision. The default native builds pass the MATLAB test. The mixed-transform replay and explicit generator replay reproduce the failing values without depending on the coverage job's exact build flags. At the origin the reference probability is `1/8 + sum(asin(rho_ij))/(4*pi)`, independent of degrees of freedom because the t distribution multiplies the centered normal by a positive common scale. It evaluates to `0.25227721118469465`. The mixed lattice's value exceeds the specified tolerance against both this reference and the MATLAB test's rounded `0.2523`. [Linux coverage CI](https://github.com/scipy/scipy/actions/runs/47407041576/job/145300438642) · [Exact costs and intervened runs](results/lattice-ci.json)

The plan probe confirms that the old 146-point real FFT uses the real multipass plan, which includes the generic real radix 73. The updated 146-point real FFT packs the input into a 73-point complex plan and selects Rader for that prime. The old complex inverse uses a multipass plan, while the updated inverse chooses two SIMD lanes and a 73-point subplan. The QMC mechanism requires only a rounding-level difference in the cost of an exact tie. [Native plan trace](results/ducc-plans.txt)

An independent conditional-normal quadrature for this Dunnett case gives critical value `2.8796615054` and first lower bound `0.7512095891`. The quadrature integrates out the common control normal and chi-square divisor, with critical values verified at 32, 64 and 128 nodes per dimension. Replacing only the CI objective's t-tail computation with this quadrature makes the same Brent optimizer return `0.7508067514` on either build. The PR's original `2.8825003048` critical value has an exact tail of `0.0497902647`, compared with target `0.05`. This demonstrates both the DUCC-triggered change and the sensitivity of the sampled confidence-interval objective. [Dunnett reference and optimizer trace](results/dunnett-ci.json)

The smallest defensible upstream action is to make the CBC tie handling deterministic at roundoff scale and verify statistical accuracy across the equivalent choices. A canonical tie choice can still expose a poor integration estimate. Pinning whichever generator passes this seed would leave that sensitivity in place. The independent CDF and interval checks provide targets for improving the integration budget or minimizer in a separate stats change.

## CZT at bin 75

The deterministic sequence first consumes arrays of lengths 180, 55, 125 and 75 before the length-111 input. The helpers use no additional random numbers. The generator in `compare-dft.py` verifies the traceback's visible values and the SHA-256 of the full little-endian binary64 array. The exact binary inputs are converted via integer ratios for an independent, unnormalized forward DFT. Moving from 80 to 120 digits changes bin 75 by `3.81e-80`.

```text
0.0528729011950381775670244321938223220205518769891795387907663326461904281810764979422301741
+ 0.0358327555963622218233997798243766534105760682929739719270112011994302395593248265965192064j
```

The printed values round-trip to binary64 and reproduce the CI comparison distance exactly at the displayed precision.

| macOS result | Signed real error | Signed imaginary error | Absolute error | Relative error vs DFT | Absolute error / input L1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| FFT | +3.77717e-15 | +2.17440e-15 | 4.35833e-15 | 6.82362e-14 | 7.86678e-17 |
| CZT | −2.91886e-15 | +6.96414e-16 | 3.00079e-15 | 4.69819e-14 | 5.41643e-17 |

The two algorithms differ by `6.85720721e-15`, or `1.07359926e-13` relative to the FFT. The coefficient is about 867 times smaller than the sum of input magnitudes `55.4017007925`. Thus the assertion allows only `6.39e-15` of disagreement there. Each algorithm independently agrees with the DFT within that amount, and the CZT is closer. Each absolute error is below half of binary64 epsilon times the input L1 norm. Other CI jobs also reported the same test and length, including Linux coverage with pair distance `6.60832292e-15`. [macOS Accelerate](https://github.com/scipy/scipy/actions/runs/47407041595/job/145300354822) · [macOS ASan](https://github.com/scipy/scipy/actions/runs/47407041595/job/145300354745) · [Linux coverage](https://github.com/scipy/scipy/actions/runs/47407041576/job/145300438642) · [DFT results](results/czt-ci.json)

Both local builds pass the unchanged `test_1D`. At bin 75 the FFT error grows from `3.06e-16` to `2.97e-15`, while the CZT error falls from `3.13e-15` to `2.18e-15`. The new FFT's all-bin relative L2 error is `2.42e-16`, compared with `2.15e-16` before. Their maximum absolute errors are both `8.33e-15`. Both default bridge implementations reproduce the corresponding SciPy FFT and staged CZT results bit for bit at bin 75. Data for every coefficient, including ZoomFFT, provide component and normwise checks. The exact macOS build was verified through its logs and the reference comparison, with native execution on Apple hardware outside the available environment. [Native numerical results](results/czt-native.json) · [All DFT bins](results/czt-bins.csv)

The ordinary `scipy.fft.fft` dispatch goes through `pyduccfft.cxx::c2c_sym_internal` for real input, then DUCC's real length-111 plan and Hermitian completion. Both versions execute real radix 37 followed by radix 3. The old implementation uses the generic `rfftpg` and specialized `rfftp3`. The new one uses `rfftpR<0>` and `rfftpR<3>`. The radix-37 real edge has `l1=3, ido=1` and uses scalar Singleton accumulation. The following radix-3 pass can vectorize across butterflies. The primes here are handled by the generic real pass. Neither Rader nor Bluestein is selected for the ordinary length-111 FFT.

CZT uses Bluestein's identity with explicit chirp generation. CZT and ZoomFFT both use length 224 complex FFTs for the kernel and the modulated input, multiply the spectra, apply a normalized inverse (`1/224`), and finish with a chirp. The older 224 plan is the complex multipass below its 300-point SIMD-plan threshold. The updated plan can use its structure-of-arrays SIMD pass, with a length-112 subplan on the generic two-double-lane x86-64 build and length 56 in the Haswell four-lane build. The complex plans use powers of two and radix 7. The runtime unity-root tables reduce arguments before evaluating sine and cosine. The new specialized codelets also use compile-time long-double expressions and cast the constants to the transform scalar type. The data path in this experiment is double throughout. ZoomFFT uses a different chirp phase expression and showed larger errors in both versions.

The staged CZT reconstruction fixes the chirps, padding, scaling and modulation. Old and new kernel spectra already differ by up to `9.93e-15` and modulated spectra by `4.13e-15`. All eight transform combinations keep bin 75 within `4e-15` of the DFT. Direct convolution of the rounded modulated samples and reciprocal chirps gives a bin-75 error of `7.20e-16` before FFT-convolution rounding. Replacing the new runtime root-table source with the old one leaves the local results unchanged at this input. Restoring the old real radix-37 sum grouping changes the new direct error from `2.97e-15` to `2.45e-15`, so the changed reduction is a contributor, with the observed discrepancy also sensitive to the other arithmetic. Changing only contraction policy in two Haswell builds changes the new direct bin error from `2.97e-15` to `4.19e-15`. Disassembly verifies FMA instructions in the contracted build. These controlled differences explain how small platform and arithmetic changes move the cross-comparison at a cancellation-sensitive bin.

The next test change should assess against an independent reference or use a forward-error scale that accounts for cancellation. For this input, binary64 epsilon times the input L1 norm is `1.23e-14`, about twice the measured pair distance. That scale should be validated across the existing input set and architectures before selecting any production test bound.

## Native i686 compiler replay

The exact failing command uses `-std=c++17 -O2 -g` and fails while compiling the copied `pyduccfft.cxx` source. The replay runs one translation unit at a time per compiler invocation in the CI image by digest, with GCC 14.2.1-13 and the same CPython 3.12.16 and pybind11 3.1.0 headers. The source wrapper is identical across the old and new commands. The memory measurement is for the 32-bit `cc1plus` child. The helper samples procfs and uses child rusage for RSS and timing. [i686 CI log](https://github.com/scipy/scipy/actions/runs/47407041576/job/145300438745) · [Replay commands, limits and measurements](results/i686.json)

| DUCC and compiler flags | Result | cc1plus VmPeak (MiB) | max RSS (MiB) | Wall time (s) | Object bytes |
| --- | --- | ---: | ---: | ---: | ---: |
| Old, `-O2 -g` | compiled | 1,455 | 1,226 | 104 | 30,115,692 |
| New, `-O2 -g` | allocation failed | 4,041 | 3,535 | 199 | — |
| New, `-O2 -g1` | compiled | 2,183 | 1,845 | 192 | 30,487,440 |
| New, `-O2 -g0` | compiled | 2,090 | 1,679 | 189 | 4,986,648 |
| New, `-O2 -g -fno-var-tracking-assignments` | compiled | 3,371 | 3,149 | 147 | 80,538,496 |

The largest free address gap in the sampled failing process was 29,956 KiB. A repeat with syscall tracing shows 32 MiB `mmap2` returning `ENOMEM`, followed by GCC's diagnostic. `RLIMIT_AS` and the data-segment limit were unlimited and container OOM counters remained unchanged. The host had tens of GiB of RAM free. These observations identify exhaustion of process virtual address space. The optimized stripped binding object grows from 2,402,204 bytes (old) to 4,978,016 bytes (new), consistent with the expanded, specialized templates; retaining full variable-tracking debug information takes the larger unit past the virtual limit. Disabling assignment tracking alone drops the peak to 3,371 MiB. The replay does not attribute all incremental compiler allocations to any single codelet or GCC pass.

Both `-g1` and `-g0` retain `-O2` and produce byte-identical stripped objects. Their linked i686 extensions have identical stripped bytes after removing the linker build ID. The two extensions yield identical output hashes for 24 forward/inverse checks against direct DFTs across float32, float64 and complex128 at lengths 37, 111, 146 and 224. Short timings on a pinned core varied between repeated samples. The identical code and numeric outputs provide stronger validation than the microbenchmark for a debug-only change. The linked stripped library grows from 1,960,324 bytes (old) to 4,402,364 bytes (new). The least invasive demonstrated way to make the i686 build pass is to append `-g1` to the GCC i686 binding translation unit alone. This preserves source-level line information and avoids changing optimization for other modules. Full x86-64 SciPy control builds already compile at `-O2 -g`.

## Earlier FFT accuracy failures and CI coverage

Both previously failing `TestFftnSingle.test_definition` tests pass on the CI revision and its parent. SciPy `04fdb94ac9df6285c55327a937019b6a6260c13f` and `af72e97dc93714a5ceccba466d9253d3e5a8e236` update compile-time trigonometric constants for exact special angles and common radix codelets. The upstream DUCC constants commits are `39e4f4f5b3eb712d972277401e24a11b9489d7f6` and `8b5d299b93d8fb000cc38c309673c49177a6af27`. The separate source change for SciPy #26967, `ab1718ad3e2fe4090ba55e56c6306500faee79f6`, changes plan-cache locking. A standalone build of the exact pre-accuracy vendoring revision `edf9a527dbc26c2358a6ee3cfbc5c77a73e6f758` gives the same local bin-75 FFT and CZT values as the final update. The precision correction therefore does not explain the remaining bin-75 change on the native configuration.

The CI inspection covered Linux, Windows, macOS, different BLAS backends, Windows and Linux wheels, and Pyodide. The wheel and Pyodide failures sampled here reached the test stage and mostly report Dunnett, with CZT on some platforms. The Linux coverage job additionally reports the MATLAB comparison and the two sparse interior-point `linprog` failures. Both sparse `linprog` failures occur in the earlier coverage job on the actual baseline SHA. Canceled jobs supply no additional defect evidence. [Baseline Linux coverage](https://github.com/scipy/scipy/actions/runs/47383449239/job/145218231880) · [Baseline log excerpt](results/ci-baseline-linprog.txt) · [CI job index and excerpts](results/ci-jobs.json)

[Reproduction commands](README.md) cover the unmodified tests, direct DFT, stage and lattice swaps, exact compiler replay and i686 extension verification. The only source-level change is the separate radix-37 diagnostic patch. It is included as a reproducer and has no production remedy claim.
