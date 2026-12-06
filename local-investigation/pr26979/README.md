# SciPy PR #26979 investigation

The [report](report.md) connects the CI failures to controlled experiments. [Environment and revisions](environment.md) identifies the checkouts, dependencies and compiler commands. The [results](results/) directory contains the measurements. Large raw logs, build trees, binaries and virtual environments are in the external evidence directory used below.

## Set up the native comparisons

Use the existing SciPy and DUCC repositories. Set `SCIPY` and `DUCC` to their paths, `INVESTIGATION` to this directory and `EVIDENCE` to a fresh directory for generated output. You can also reuse the worktrees listed in the environment manifest and skip their setup commands.

```bash
export SCIPY=~/scipy DUCC=~/ducc
export EVIDENCE
EVIDENCE=$(mktemp -d "$HOME/pr26979-repro.XXXXXX")
export INVESTIGATION=~/scipy-pr26979/local-investigation/pr26979
git -C "$SCIPY" fetch --no-tags --no-recurse-submodules origin e6d9afbd91f05015d6ef1152e2d0386a53107188
git -C "$SCIPY" worktree add --detach "$EVIDENCE/ci" e6d9afbd91f05015d6ef1152e2d0386a53107188
git -C "$SCIPY" worktree add --detach "$EVIDENCE/base" 5d9605d01d086dbaa1f41f48636f39adabca85af
git -C "$DUCC" worktree add --detach "$EVIDENCE/ducc-old" 9837f9c243edea395a94af7995ea493919cff483
git -C "$DUCC" worktree add --detach "$EVIDENCE/ducc-new" 2806c485a215fa9be1594f4c1ea36423202a741d
for suffix in ci base; do
    git -C "$EVIDENCE/$suffix" submodule update --init --jobs 8 --depth 1
done

uv venv --python 3.12.16 "$EVIDENCE/venv"
source "$EVIDENCE/venv/bin/activate"
uv pip install numpy==2.5.5 mpmath==1.4.1 \
    meson==1.12.1 meson-python==0.22.1 cython==3.3.2 pybind11==3.1.0 \
    pythran==0.19.0 ninja==1.13.2 scipy-openblas32==0.3.34.481.6 \
    pytest==9.2.0 hypothesis==6.170.29 pytest-timeout==2.4.0 pytest-xdist==3.8.0 \
    pooch==1.9.0 threadpoolctl==3.8.0
python "$INVESTIGATION/compare-dft.py"
```

The reported macOS values and the 80/120-digit reference can be compared with the final command before building SciPy. For the native GCC comparison, run the next commands in the pinned x86-64 container in [environment.md](environment.md), or use a native C, C++ and Fortran toolchain. If running in Docker, mount the source and Python installation at the same paths. Use `JOBS` to limit each compile according to available resources.

```bash
for suffix in ci base; do
    "$INVESTIGATION/build-scipy.sh" "$EVIDENCE/$suffix" "$EVIDENCE/build-$suffix" \
        "$EVIDENCE/install-$suffix"
done
for version in old new; do
    "$INVESTIGATION/build-ducc-bridge.sh" "$EVIDENCE/ducc-$version" \
        "$EVIDENCE/bridge-$version.so"
done
export OPENBLAS_NUM_THREADS=1
for suffix in ci base; do
    (
        cd "$EVIDENCE/install-$suffix/lib/python3.12/site-packages"
        python -c 'import scipy; from scipy.fft._duccfft import pyduccfft; print(scipy.__version__, scipy.__file__, pyduccfft.__file__); scipy.show_config()'
        python "$INVESTIGATION/compare-dft.py" --scipy --bridge \
            "$EVIDENCE/bridge-old.so" "$EVIDENCE/bridge-new.so" \
            --output "$EVIDENCE/czt-$suffix.json"
        python "$INVESTIGATION/investigate-dunnett.py" > "$EVIDENCE/dunnett-$suffix.json"
        python "$INVESTIGATION/investigate-lattice.py" "$EVIDENCE/bridge-old.so" \
            "$EVIDENCE/bridge-new.so" > "$EVIDENCE/lattice-$suffix.json"
        python -m pytest -q --tb=short \
            scipy/signal/tests/test_czt.py::test_1D \
            'scipy/stats/tests/test_multicomp.py::TestDunnett::test_against_R_multicomp_glht[two-sided-case2]' \
            scipy/stats/tests/test_multivariate.py::TestMultivariateT::test_against_matlab \
            scipy/fftpack/tests/test_basic.py::TestFftnSingle::test_definition \
            scipy/fft/_duccfft/tests/test_basic.py::TestFftnSingle::test_definition
    )
done
```

When using an installed SciPy on macOS, `compare-dft.py --scipy` records its module paths, lengths, errors and mismatch indices. To repeat the one-variable Linux comparison, build the new bridge with `-march=haswell -ffp-contract=off` and `-march=haswell -ffp-contract=fast` and pass them as the two bridge arguments. To repeat the accumulation experiment, apply [the diagnostic patch](patches/ducc-radix37-old-sum-order.patch) to an isolated copy of the new DUCC worktree and use the unmodified/new diagnostic libraries as the two bridge arguments. The standalone bridge wraps publicly available C++ entry points and uses the exact upstream sources.

For the root-table comparison, copy `src/ducc0/math/unity_roots.h` from the old worktree into a separate copy of the new worktree and rebuild only the bridge. For the historical trigonometric comparison, build the bridge at DUCC `edf9a527dbc26c2358a6ee3cfbc5c77a73e6f758` and compare it with the final DUCC bridge.

To inspect concrete plan types, compile `trace-plans.cxx` with the same flags and infrastructure sources used by `build-ducc-bridge.sh`, omitting the shared-library, PIC and visibility flags. Run the executable and pipe its output through `c++filt -t`. The [plan trace](results/ducc-plans.txt) records the baseline, generic x86-64 and Haswell results.

## Replay the i686 translation unit

Run these commands from the same host virtual environment, with pybind11 3.1.0 available under `$EVIDENCE/venv/lib/python3.12/site-packages`. The i686 command compiles only the failed C++ binding. It uses the wheel's architecture-independent headers and the exact CI image and Python ABI. The replay directories mirror the required relative paths and reproduce Meson's source-copy step.

```bash
image=quay.io/pypa/manylinux_2_34_i686@sha256:d8ad4f715da35294d3775ae236f8a8bb6d1a192969d8bd802dd3d2051c21063e
for label in old-default new-default new-g1 new-g0 new-no-var-tracking-assignments; do
    src="$EVIDENCE/ci"
    [[ "$label" != old-default ]] || src="$EVIDENCE/base"
    variant="$EVIDENCE/i686/$label"
    mkdir -p "$variant/test/lib/python3.12/site-packages" "$variant/scipy/fft" "$variant/subprojects"
    ln -sfn /source/scipy/fft/_duccfft "$variant/scipy/fft/_duccfft"
    ln -sfn /source/subprojects/duccfft "$variant/subprojects/duccfft"
    ln -sfn /evidence/venv/lib/python3.12/site-packages/pybind11 \
        "$variant/test/lib/python3.12/site-packages/pybind11"
    extra=()
    case "$label" in
        new-g1) extra=(-g1) ;;
        new-g0) extra=(-g0) ;;
        new-no-var-tracking-assignments) extra=(-fno-var-tracking-assignments) ;;
    esac
    docker run --rm --platform linux/i386 --security-opt seccomp=unconfined \
        --user "$(id -u):$(id -g)" -v "$variant:/scipy" \
        -v "$src:/source:ro" -v "$EVIDENCE:/evidence" -v "$INVESTIGATION:/investigation:ro" \
        "$image" /investigation/reproduce-i686.sh "$label" "${extra[@]}"
done
```

Expect the original `new-default` command to return 1. The recorder saves the literal command, compiler exit code, child resource usage, sampled cc1plus memory and process limits. The `.maps` snapshot corresponds to the largest sampled `VmSize`. Host RSS measures resident pages, while `VmPeak` also counts nonresident mappings. A separate syscall experiment wrapped GCC subcommands in `strace -e trace=brk,mmap,mmap2,mremap,munmap`.

For successful variants, link the extension using [link-i686.sh](link-i686.sh) in the same container, with the variant directory at `/replay`, its source at `/source` and this directory at `/investigation`. To run the standalone accuracy and timing probe, create an i686 Python 3.12 venv with NumPy 2.0.0 and mpmath 1.4.1 in that container. Run `probe-i686-extension.py` with the linked `pyduccfft.cpython-312-i386-linux-gnu.so` as its argument. Both optimized debug variants can be compared with `objcopy --strip-debug --remove-section .note.gnu.build-id` and `cmp`.
