#!/usr/bin/env bash
set -euo pipefail
if (( $# < 2 )); then
    echo "usage: $0 DUCC_WORKTREE OUTPUT.so [CXX_FLAGS...]" >&2
    exit 2
fi
src=$1/src
output=$2
shift 2
adapter=$(dirname "$0")/ducc-bridge.cxx
infra=$src/ducc0/infra
units=("$infra/mav.cc" "$infra/string_utils.cc" "$infra/threading.cc")
if [[ -f $infra/system.cc ]]; then units+=("$infra/system.cc"); fi
set -x
"${CXX:-c++}" -std=c++17 -O2 -fPIC -shared -fvisibility=hidden -fvisibility-inlines-hidden \
    -D_GLIBCXX_ASSERTIONS=1 -pthread -I"$src" "$@" "$adapter" "${units[@]}" -o "$output"
