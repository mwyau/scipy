# Environment and revision manifest

## Source identity

| Role | Commit |
| --- | --- |
| Base commit reported in the earlier PR review and PR API | `a93ee3955abc2f447d12fcca5165329bf667cd01` |
| PR head, `mreineck/scipy:update_duccfft` | `af72e97dc93714a5ceccba466d9253d3e5a8e236` |
| Pull-request merge ref subsequently advertised by GitHub | `cb90818b86a0cfa11030b4cc03315c821a8389a3` |
| First parent of the subsequently advertised merge ref | `15561a7b923287ceb468a530e4696cc7a0d79665` |
| CI checkout, confirmed by `git log -1 --format=%H` in checkout logs | `e6d9afbd91f05015d6ef1152e2d0386a53107188` |
| Baseline compiled locally, first parent of that CI checkout | `5d9605d01d086dbaa1f41f48636f39adabca85af` |
| Old vendored DUCC | `9837f9c243edea395a94af7995ea493919cff483` |
| Updated vendored DUCC | `2806c485a215fa9be1594f4c1ea36423202a741d` |

The parent of the checked-out CI merge provides the controlled baseline. A recursive Git diff from that parent to the merge showed 20 changed files, all under `subprojects/duccfft/` plus the vendoring script. The PR head is the other parent. GitHub job metadata reports the head SHA, while the checkout step resolves the synthetic merge. The current PR merge ref includes later changes to SciPy statistics and other subpackages. The checkout evidence covers the December 4–5, 2026 macOS, Linux, Windows, BLAS, wheel and Pyodide jobs sampled in [ci-jobs.json](results/ci-jobs.json). The relevant runs are the [Linux workflow](https://github.com/scipy/scipy/actions/runs/47407041576), [macOS workflow](https://github.com/scipy/scipy/actions/runs/47407041595), [Windows workflow](https://github.com/scipy/scipy/actions/runs/47407041768), and [wheel workflow](https://github.com/scipy/scipy/actions/runs/47407041921).

The vendoring script extracts dual-licensed files from upstream and drops the now-unused `math/pswf_rokhlin.h` and `fft/fft_inst_inc.h` in the update. Every retained vendored DUCC file matched its exact upstream counterpart byte for byte (19 baseline files and 21 updated files). Meson added `infra/system.cc` to the library's source list. Both builds use the default `ducc0` namespace with hidden extension symbols, compile-time SIMD selection and pthread support. The SciPy Python/C++ FFT wrapper is identical across the controlled builds. Its actual GCC compile command is in the [baseline](results/compiler-ci-base.json) and [updated](results/compiler-ci.json) manifests.

The investigation branch is `investigate/pr26979` in `~/scipy-pr26979`. The build worktrees are `~/scipy-pr26979-ci` and `~/scipy-pr26979-ci-base`. The later merge ref and its first parent were also inspected. The original SciPy checkout stays at the PR head. The original DUCC checkout stays at `edb214cf74467dcb068f52d2746065ecfab8d048` on `ducc0`. The upstream sources were used in detached worktrees under `~/pr26979-evidence`. Both SciPy builds initialized the seven submodules recorded by their respective commits.

## Native Linux comparison

- Ubuntu 26.04 LXC host, x86-64 AMD Ryzen 9 5950X with 16 physical cores and 32 logical CPUs. CPU flags include SSE2, AVX2 and FMA. The effective CPU set was 0–31 and `cpu.max` was `max 100000`. Memory visible from the LXC environment was 64 GiB with 15 GiB of swap, initially 9.1 GiB of swap free. The cgroup leaf reported `memory.max=max` and `memory.swap.max=max`. Initial storage headroom was 67 GiB.
- Host tools included GCC 13 and 15, Clang 21, Ninja, Docker 29.9.3, system CPython 3.14.4 and UV-managed CPython 3.12.16. Fortran was available in the build container. The default build used `quay.io/pypa/manylinux_2_28_x86_64@sha256:b74a5b6f1705ecff17be8bd792589bef9b3b039766d12205720ecd2a9e919192` with Red Hat GCC/G++/gfortran 14.2.1-11.
- CPython 3.12.16, NumPy 2.5.5, Cython 3.3.2, pybind11 3.1.0, Pythran 0.19.0, Meson 1.12.1, Ninja 1.13.2, pytest 9.2.0 and mpmath 1.4.1. The optional NumPy 2.0.0 run used the same native binaries.
- Both builds used SciPy OpenBLAS LP64 0.3.34.481.6 for BLAS and LAPACK, selected by pkg-config, and `OPENBLAS_NUM_THREADS=1` for tests. Matched Meson `debugoptimized` setups used `-std=c++17 -O2 -g` for the FFT extension. The independent source bridge used `-O2` and the same C++ compiler. The generic x86-64 C++ command has no architecture flags enabling FMA. The supplementary `-march=haswell` experiment verified actual FMA instruction emission with `objdump`.
- The build used ten Ninja jobs per checkout. Replay jobs were individual compiler commands, with at most four concurrent i686 commands. The native imports resolved to the two separate prefixes `~/pr26979-evidence/install-ci-base` and `~/pr26979-evidence/install-ci`, each with `lib/python3.12/site-packages/scipy/fft/_duccfft/pyduccfft.cpython-312-x86_64-linux-gnu.so`. The installations identify themselves as `2.0.0.dev0+git20261204.5d9605d` and `2.0.0.dev0+git20261204.e6d9afb`. No SciPy or DUCC Python wheels supplied the FFT implementation. The C++ bridge links the verified upstream sources directly and exposes only its two probe functions.

## CI and i686 replay

The [failing i686 job](https://github.com/scipy/scipy/actions/runs/47407041576/job/145300438745) used a native `linux/i386` userland inside Docker. The digest was `sha256:d8ad4f715da35294d3775ae236f8a8bb6d1a192969d8bd802dd3d2051c21063e` under `quay.io/pypa/manylinux_2_34_i686`. The digest still resolved and was used for the replay. Its compiler driver reports `i686-redhat-linux`; `file` identifies GCC 14.2.1-13's `cc1plus` as an ELF32 Intel 80386 executable. The Python 3.12.16 process has 4-byte pointers and the ABI tag `cpython-312-i386-linux-gnu`. The original job used NumPy 2.0.0, pybind11 3.1.0 and SciPy OpenBLAS32 0.3.34.237.2. The binding translation unit includes Python and pybind11 headers. NumPy 2.0.0 was compiled locally inside the image for the standalone extension runtime check. The standalone binding does not require BLAS.

The [Accelerate LP64 job](https://github.com/scipy/scipy/actions/runs/47407041595/job/145300354822) used Clang 21.1.7 and Python 3.14. The [ASan job](https://github.com/scipy/scipy/actions/runs/47407041595/job/145300354745) used Homebrew Clang 19.1.7 and NumPy 2.5.5. Both reported the same two complex numbers for the failing CZT bin. The Linux representative used Ubuntu GCC 13.3.0, CPython 3.12.16 and NumPy 2.5.5. The local paired builds control these dependencies across source revisions while the exact i686 replay matches the original toolchain and invocation.

Large CI and build logs, manifests, full map snapshots, allocation syscall traces, binaries and raw runtime output remain under `~/pr26979-evidence`. The compact artifacts are sufficient to check the conclusions and select a reproducer.
