# Optimisation experiments: P-Type against C

You asked for evolution experiments to make P-Type faster than C while keeping its safety. This
page is the honest record. **P-Type is not faster than C yet.** It ties C on one benchmark and
trails on the other five, while doing work that C skips: a bounds check on every memory access,
a stack-overflow check on every call, and defined behaviour for division by zero and overflow.

## Results (one core, best of 11 runs, milliseconds, lower is better)

| kernel | C (`gcc -O2`) | P-Type before | P-Type after | after vs C |
|---|---|---|---|---|
| hash   | 381.5 | 383.2 | 384.6 | 1.01x, a tie |
| fib    |  73.5 | 255.2 | **226.9** | 3.1x |
| sieve  | 247.8 | 367.0 | 357.6 | 1.44x |
| sha    | 147.4 | 317.2 | 321.9 | 2.2x |
| qsort  | 206.4 | 247.6 | 243.4 | 1.18x |
| matmul |  64.5 | 104.4 | 100.6 | 1.56x |

Same sources and machine as `bench/` (`examples/bench3.p` against `bench/c/bench.c`), and the
same checksums. Run-to-run noise on this machine is about ±5 %, so only the fib change is
clearly outside it.

## The experiments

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

- **fib (3.1x):** at `-O2`, gcc turns one of the two recursive calls into a loop. That is an
  algorithmic rewrite, not better code for the same work. Matching it needs the same
  transformation (tail-call and accumulator rewriting) in `popt`.
- **sha, matmul, sieve:** no instruction scheduling, no loop unrolling and no use of SIMD in
  ordinary loops (only the explicit `vadd`-style bulk operations use SSE2). The bounds checks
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
   on the real input. The next genes to add are `wrap`, `split`, unroll factor and SIMD width.

## What this means for the self-hosted compiler

`bootstrap/pc-x86_64` (the compiler written in P-Type) does no optimisation yet: every value
lives in a stack slot. Programs it builds are correct and safe but slower than the Python
backend's output. The fx demo still renders a full glass frame in about 0.25 s. Porting the
register allocator and the two optimisations above into `pc.p` is the next step in making the
self-hosted toolchain as fast as the reference one.
