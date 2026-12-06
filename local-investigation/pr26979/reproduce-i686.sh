#!/usr/bin/env bash
# Run in the CI i686 image with the selected SciPy source mounted at /scipy.
set -euo pipefail
export LC_ALL=C
label=$1
shift
result_dir=${RESULT_DIR:-/evidence/i686}
recorder=${RECORDER:-/investigation/measure-compiler.py}
mkdir -p "$result_dir"
mkdir -p /scipy/build/scipy/fft/_duccfft /scipy/build/subprojects/duccfft
cd /scipy/build
target=scipy/fft/_duccfft
object=$target/pyduccfft.cpython-312-i386-linux-gnu.so.p/meson-generated_.._pyduccfft.cxx.o
mkdir -p "$(dirname "$object")"
cp "../$target/pyduccfft.cxx" "$target/pyduccfft.cxx"
rm -f "$object"
{
    uname -a
    c++ --version
    c++ -dumpmachine
    file "$(c++ -print-prog-name=cc1plus)"
    python3.12 -c 'import struct,sys,sysconfig; print(sys.version,struct.calcsize("P"),sysconfig.get_config_var("SOABI"))'
    cat /proc/self/limits
    for name in memory.max memory.swap.max memory.events cpu.max; do
        cat "/sys/fs/cgroup/$name"
    done
} > "$result_dir/$label.env"
status=0
python3.12 "$recorder" --object "$object" --result "$result_dir/$label.json" -- \
    c++ -I"$(dirname "$object")" -I"$target" -I"../$target" \
    -Isubprojects/duccfft -I../subprojects/duccfft \
    -I/opt/python/cp312-cp312/include/python3.12 \
    -I/scipy/test/lib/python3.12/site-packages/pybind11/include \
    -I/opt/_internal/cpython-3.12.16/include/python3.12 \
    -fvisibility=hidden -fvisibility-inlines-hidden -fdiagnostics-color=always \
    -D_GLIBCXX_ASSERTIONS=1 -D_FILE_OFFSET_BITS=64 -Wall -Winvalid-pch \
    -std=c++17 -O2 -g -Wno-psabi -fPIC -pthread -MD -MQ "$object" \
    -MF "$object.d" -o "$object" -c "$target/pyduccfft.cxx" "$@" || status=$?
cat /sys/fs/cgroup/memory.events >> "$result_dir/$label.env"
exit "$status"
