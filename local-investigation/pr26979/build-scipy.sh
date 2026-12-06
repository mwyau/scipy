#!/usr/bin/env bash
# Run with the pinned Python virtual environment activated.
set -euo pipefail
if (( $# != 3 )); then
    echo "usage: $0 SCIPY_WORKTREE BUILD_DIR INSTALL_PREFIX" >&2
    exit 2
fi
src=$1
build=$2
prefix=$3
mkdir -p "$build"
pc_dir="$(cd "$build" && pwd)"
python -c 'import scipy_openblas32 as blas; print(blas.get_pkg_config(), end="")' \
    > "$pc_dir/scipy-openblas.pc"
export PKG_CONFIG_PATH="$pc_dir${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}"
set -x
meson setup "$build" "$src" --prefix="$prefix" -Dbuildtype=debugoptimized \
    -Dblas=scipy-openblas -Dlapack=scipy-openblas
ninja -C "$build" -j "${JOBS:-10}"
meson install -C "$build" --no-rebuild
