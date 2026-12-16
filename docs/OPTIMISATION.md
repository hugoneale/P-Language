# Optimisation experiments: P-Type against C

This page is the honest record of the work to close the speed gap with C while keeping every
safety check. **P-Type is not faster than C yet.** After two rounds it ties C on one benchmark and
trails on the other five, while doing work that C skips: a bounds check on every memory access, a
stack-overflow check on every call, and defined behaviour for division by zero and overflow.

## Results (one core, best of 11 runs, milliseconds, lower is better)

| kernel | C (`gcc -O2`) | P-Type, start | after round 1 | **after round 2** | gap to C now |
|---|---|---|---|---|---|
| hash   | 381.0 | 383.2 | 384.3 | **380.5** | 1.00x, a tie |
| fib    |  73.1 | 255.2 | 221.5 | **196.0** | 2.68x (was 3.5x) |
| sieve  | 244.4 | 367.0 | 361.9 | **314.0** | 1.28x (was 1.50x) |
| sha    | 147.5 | 317.2 | 314.4 | **305.7** | 2.07x (was 2.15x) |
| qsort  | 207.4 | 247.6 | 245.2 | **227.6** | 1.10x (was 1.19x) |
| matmul |  64.1 | 104.4 | 101.1 |  **89.2** | 1.39x (was 1.63x) |

**Geometric mean of the gap: 1.62x before round 2, 1.49x after.** Same sources and machine as
`bench/` (`examples/bench3.p` against `bench/c/bench.c`), and every kernel returns the same checksum
as the C program. Each column above was measured in one interleaved session, so the before and after
numbers face the same machine load. Run-to-run noise on this shared machine is about ±5 %.

## Round 3 (P-Type 1.0): measured against the previous release in the same session

`tools/bench_c.py` now builds C, the previous release (0.9, main at `97a134d`) and the current
compiler, and runs them interleaved, best of 15, with every checksum compared. Result
(`bench/c_gap.json`, chart `graphics/vs-c.png`): **the geometric-mean gap to C went from 1.44x to
1.39x on this machine.** hash ties C; quicksort 1.11x; sieve 1.12x; matmul 1.40x; SHA-256 1.81x;
fib 2.30x (was 2.70x).

| change | result | kept? |
|---|---|---|
| Call-aware register split (values not live across a call go to caller-saved registers) | fib 15 % faster; with register sharing it no longer slows quicksort | **on** |
| Accumulator rewrite assigns parameters directly when it can | removes two moves per turn | **on** |
| Constant stores go straight to memory (`mov byte [s+j], 1`) | no measurable change, one instruction fewer | **on** |
| Loop rotation (exit test at the bottom) | no measurable change | off (`rotate`) |
| Loop tops aligned to 16 or 32 bytes | matmul 5 to 8 % slower from NOPs in inner loops | off (`align`) |
| Padding so no branch crosses a 32-byte line (Intel's JCC erratum) | removes layout swings but costs about 3 % on tight loops | off (`b32`) |

**Code placement matters on this CPU.** The same fib machine code ran in 118 ms at one address and
165 ms at another, 16 bytes away. That is Intel's "jump conditional code" erratum: a branch that
crosses or ends on a 32-byte boundary is not cached. The `b32` option removes the swing by padding,
but it costs more than it saves on average, so it is off; `p tune` can switch it on per function.
When you compare two builds, compare several functions, not one.

## Round 2: four changes, all kept

**1. Accumulator recursion (`popt`, gene `accum`).** A function that ends in
`x = call self ...; r = add y x; ret r` becomes a loop that carries `y` in an accumulator, the
rewrite gcc applies to fib. It also works for `mul`, `xor`, `and` and `or`. The calls still happen
in the same order with the same arguments, and wrapping integer arithmetic is associative and
commutative, so the result is bit-identical; only the stack gets shallower. fib: 221 to 196 ms.
A variant that also tested the base case once before the loop was measured and rejected: it was
5 % slower.

**2. Fused loop exits (`px86`, option `fuse`).** `if cc a b / break / end` used to compile to a
taken branch around a `jmp`. It is now one conditional jump that is not taken while the loop runs.
sieve: 362 to 314 ms; matmul and qsort gain a few percent.

**3. 16-byte function alignment.** While measuring, the same fib bytes ran 14 % slower when the
function started at offset 135 than at 145, because the hot loop straddled a fetch boundary.
Every function now starts on a 16-byte boundary, so a kernel's speed no longer depends on the size
of the code in front of it. This one is about stable numbers more than raw speed.

**4. Register sharing from real liveness (`px86`, option `share`).** The allocator used to give
each value its own register for the whole function, so a hot accumulator could lose its register
to five short-lived temporaries. A backward liveness pass over the control-flow graph (loops,
if/else, break, cont, ret) now lets values that are never live at the same time share a register.
matmul's inner-loop sum moved out of memory: 101 to 89 ms.

**How they were checked.** A new test, `tests/test_opt.py`, writes 300 random recursive functions
of the accumulator shape and 300 random loop nests full of short-lived temporaries, and compares
native code against the reference VM. It was itself checked by planting two bugs (a wrong identity
for `mul`, and sharing registers between live values): both were caught on the first program. The
40-second-per-section stress run (`tests/stress.py`) then ran 15,648 optimiser comparisons and
3,139 optimised-native comparisons with 0 failures, and all 14 test suites pass.

## Round 1


**1. Shrink-wrapped early exit: kept.** Recursive functions usually start with a base case
(`if lt n 2 / ret n`). The backend now tests that before saving registers and before the stack
check, so the base case costs a compare, a branch and `ret`. No safety is lost: that path makes
no call and touches no saved register. Result: fib is 11 % faster (255 to 227 ms), and every
function shaped like that benefits.

**2. Call-aware register split: tried and rejected.** Values live across a call went into
callee-saved registers, and the rest into caller-saved ones. That removed three push/pop pairs
from fib, but qsort slowed by about 10 % because of extra moves around calls in its loops. It is
off by default and kept as a backend option (`split`) for the per-function genetic tuner.

**3. Encoding bug found on the way: fixed.** The fuzz tests found that the immediate value 222
encoded to the same byte as the new buffer-operand marker. The one-byte immediate range is now
0 to 221. An old binary containing that byte is rejected by the verifier, never misread.

## Where the remaining gap comes from

- **fib (2.7x):** P-Type now does gcc's accumulator rewrite too. What is left: gcc also inlines
  the remaining recursive call into itself several levels deep, and P-Type pays a stack check and
  four register saves on each call. Recursive inlining and lighter prologues are next.
- **sha, matmul, sieve:** no instruction scheduling, no loop unrolling, no loop rotation and no
  use of SIMD in ordinary loops; sha also has more live values than registers, so some spill (only the explicit `vadd`-style bulk operations use SSE2). The bounds checks
  are mostly removed in loops already. The checks that remain cost a few percent, not 2x.
- **hash, qsort:** branch-heavy or memory-bound code, where good register allocation is most of
  the battle. That is why P-Type is already close to C here.

## What would beat C on real NeOS code

On these micro-benchmarks, C will keep an edge for a while. Its compilers have had 40 years of
tuning. P-Type can win where the language knows more than C does:

1. **Proven bounds remove checks that C programmers add by hand.** Verified kernels that carry
   no defensive code can outrun defensive C.
2. **No aliasing guesswork.** A buffer can only partially overlap another through an explicit
   `slice`, so loops can be vectorised without the runtime overlap tests C compilers emit.
3. **Per-function evolution.** `p tune` already searches compiler genes per function, measured
   on the real input. `accum`, `fuse` and `share` can be switched per function like the others;
   the next genes to add are unroll factor and SIMD width.

## What this means for the self-hosted compiler

`bootstrap/pc-x86_64` (the compiler written in P-Type) does no optimisation yet: every value
lives in a stack slot. Programs it builds are correct and safe but slower than the Python
backend's output. The fx demo still renders a full glass frame in about 0.25 s. Porting the
register allocator and the two optimisations above into `pc.p` is the next step in making the
self-hosted toolchain as fast as the reference one.
