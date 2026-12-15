#!/bin/sh
# usage: build.sh OUTDIR   (needs gcc g++ rustc nasm javac dotnet python3)
set -e
H=$(cd "$(dirname "$0")" && pwd); O=${1:-/tmp/shootout-build}; mkdir -p "$O"
gcc -O2 -o "$O/c" "$H/c/bench.c"
g++ -O2 -o "$O/cpp" "$H/cpp/bench.cpp"
rustc -O -o "$O/rust" "$H/rust/bench.rs" 
javac -d "$O/java" "$H/java/Bench.java" 
(cd "$H/cs" && dotnet build -c Release -o "$O/cs" >/dev/null 2>&1)
nasm -f elf64 "$H/asm/kernels.asm" -o "$O/kernels.o"
gcc -O2 -no-pie -o "$O/asm" "$H/asm/harness.c" "$O/kernels.o"
python3 "$H/../bin/p" build "$H/../examples/bench3.p" --target x86_64 -o "$O/bench.bin" >/dev/null
gcc -O2 -o "$O/pith" "$H/pith/loader.c"
