# Benchmarks

Six kernels, written in each language by the same plan and checked to produce **identical checksums**: FNV-1a over 32 MiB, recursive fib(38), prime sieve to 3M, SHA-256 over 32 MiB, quicksort of 2M u64, 384x384 u64 matrix multiply. Assembly has the first three. Best of 9 runs, wall time of the kernel in ms; one machine (4 shared vCPUs, so +-3% is noise). Compilers: gcc/g++ 13 -O2, rustc 1.97 -O, OpenJDK, .NET 8 Release, nasm. P-Type is compiled with `p build --target x86_64` (inlining, learned genes). Reproduce: `sh bench/build.sh /tmp/sb && python3 bench/run_shootout.py /tmp/sb`.

| language | hash | fib | sieve | sha256 | qsort | matmul | peak MB | startup ms | kernel tokens |
|---|---|---|---|---|---|---|---|---|---|
| C | 292 | 52 | 320 | 111 | 149 | 46 | 66 | 1 | 1144 |
| C++ | 293 | 53 | 326 | 114 | 154 | 45 | 67 | 2 | 1126 |
| Rust | 293 | 89 | 295 | 110 | 157 | 49 | 66 | 1 | 1166 |
| Assembly | 292 | 143 | 325 | - | - | - | 66 | 1 | - |
| Java | 300 | 126 | 321 | 182 | 181 | 66 | 108 | 42 | 1130 |
| C# | 298 | 175 | 311 | 139 | 236 | 67 | 88 | 23 | 1117 |
| P-Type | 296 | 168 | 307 | 235 | 179 | 97 | 66 | 1 | 995 |

![speed](../graphics/benchmark.png)

## Verdict, without spin
- **P-Type does not beat C.** It ties C, C++, Rust and assembly on the memory-bound loops (hash, sieve), is about level with Java on quicksort (1.2x C, faster than C#), and is **2.1x to 3.2x slower than C** on recursion, SHA-256 and matrix multiply. On those three it is also behind Java and C# except fib, where it is level with C# (168 vs 175 ms).
- Memory use equals C (the buffer dominates). Java and C# carry 20 to 40 MB of runtime.
- Source tokens are 13% fewer than C on these kernels; compiler errors are 3x to 14x shorter (`SMART-COMPILER.md`).
- Safety (`graphics/safety.png`): the same out-of-bounds read prints garbage in C, C++ and assembly, crashes with SIGSEGV when far enough, and is a clean trap in P-Type.

## Why P-Type is slower where it is, and what would fix it
| cause | affects | fix (none needs a language change) |
|---|---|---|
| stack-limit check in every function that calls | fib | check once per call chain or per frame size class; leaf functions already skip it |
| bounds checks inside inner loops are removed only for the simplest loop shapes | matmul, sha256 | hoist checks out of loops using induction-variable ranges |
| no vectorisation, no unrolling, simple scheduler | matmul, hash | loop unrolling then SIMD ops in the IR |
| 6 free registers when 13 values are hot | sha256 | better spilling and rematerialisation; the genetic tuner already finds +43% from a weighting choice |

## Honest caveats
One machine, shared CPUs, small kernels; C# and Java numbers exclude startup and JIT warm-up of other code. Rust and C ran their idiomatic safe/unsafe mix with bounds checks where the language adds them. The assembly entries are hand-written straightforward loops, not expert tuning.
