#!/usr/bin/env bash
# Run in the CI i686 image with /source set to the same SciPy worktree as replay.
set -euo pipefail
cd "${1:-/replay}"
include=/source/subprojects/duccfft
infra=$include/ducc0/infra
sources=("$infra/mav.cc" "$infra/string_utils.cc" "$infra/threading.cc")
if [[ -f $infra/system.cc ]]; then sources+=("$infra/system.cc"); fi
objects=(build/scipy/fft/_duccfft/*.so.p/meson-generated_.._pyduccfft.cxx.o)
test "${#objects[@]}" -eq 1
set -x
c++ -Wl,--as-needed -Wl,--allow-shlib-undefined -shared -fPIC \
    -Wl,--version-script=/source/tools/building/link-version-pyinit.map -pthread \
    -I"$include" -std=c++17 -O2 -g -fvisibility=hidden -fvisibility-inlines-hidden \
    -Wno-psabi "${objects[0]}" "${sources[@]}" -o pyduccfft.cpython-312-i386-linux-gnu.so
objcopy --strip-debug pyduccfft.cpython-312-i386-linux-gnu.so pyduccfft-stripped.so
wc -c pyduccfft*.so
