# The smart compiler

The idea: **the AI writes small, boring, verifiable source; the compiler does the heavy lifting.** Everything below is implemented and tested unless it says otherwise.

## 1. Translation blocks: sugar that expands to fixed IR
Every convenience in P-Type is a *translation block*: a surface form that expands, before verification, into a fixed pattern of the core operations. An AI therefore only learns the small core's semantics, and the compiler guarantees the expansion. Nothing here adds a new trust assumption: the verifier only ever sees the core.

| surface form | expands to |
|---|---|
| `for i LO HI [STEP]` | `i = LO`, `loop`, `if uge i HI / break / end`, body, `i = add i STEP`, `end` |
| `while cc a b` | `loop`, `if NOT(cc) a b / break / end`, body, `end` |
| `min max umin umax abs sel` | temp, compare, conditional `set` |
| `ld8s ld16s ld32s` | zero-extending load, `shl`, `sar` |
| `get` / `put` (struct) | alignment `assert`, index arithmetic, one `ldN`/`stN` |
| `switch/case/default` | an `if/else` chain |
| `table`, `bytes` | a function containing a balanced `if` tree and a trap for out-of-range |
| `struct`, `enum`, `const` | named integer constants |
| `use` | module text with its names prefixed (`alias__name`), then tree-shaken |
| float literals | the 64-bit pattern as an integer immediate |
| calls to tiny functions | inlined by the optimiser (not by the source) |

Measured: `for`/`while` alone cut source tokens by 26% on the benchmark kernels with byte-identical output.

## 2. Diagnostics designed for machines
`p check FILE --json` prints one JSON object: `ok`, `error`, `line`, `source` (the offending line), `hint` (for a typo, the closest known name). A rejected program costs the AI tens of tokens, not hundreds:

| mistake | gcc | rustc | javac | P-Type | P-Type `--json` |
|---|---|---|---|---|---|
| undeclared name | 98 | 102 | 56 | **19** | 63 |
| wrong argument count | 111 | 193 | 88 | **14** | 44 |
| buffer used as a number | 127 | 120 | 89 | **17** | 47 |
| missing return on a path | accepted silently | 167 | 49 | **11** | 23 |

(Tokens by the benchmark tokenizer, `tools/errors/run.py`; reproducible.) `p fmt` gives one canonical layout so diffs and retries stay small.

## 3. Verify, then trust nothing else
Parser, optimiser and every backend are *outside* the trust boundary. The only thing a machine has to trust is the verifier (about 250 lines): after decode it re-checks types, buffer placement, call arity, capability subsets and structured control flow. That is why a portable PTH1 binary can come from anywhere.

## 4. Adaptive, multi-architecture code generation
One verified program, several back ends:

| target | status |
|---|---|
| `vm` | portable reference interpreter; defines the semantics |
| `x86_64` | native; allocator, bounds-check elision, inlining; tested on real hardware |
| `aarch64` | native; 25 registers so no spilling; tested under QEMU user-mode, bit-identical to the VM on integer and float programs; no host calls yet |
| `portable` | the PTH1 binary: compact, verified again at load, compiled by whichever back end matches the machine that loads it |
| aarch64-bare | kernel images for QEMU virt: boot stub, vectors, system-register and device-tree forms, see COMPILER-INTERNALS.md |
| riscv64, x86-32, arm32, wasm | **not implemented** (the IR is small, a back end is roughly 350 lines; this is the first roadmap item for NeOS hardware coverage) |

`p run --target auto` picks native code on an x86-64 Linux host and the VM elsewhere.

## 5. Genetic-inspired self-optimiser
Each function carries a *genome* of six genes: optimiser passes `simplify`, `prop`, `dce`; backend choices `elide` (bounds-check elision), `wbase` (register-allocation loop weight 4, 10 or 50) and `pref` (caller/callee-saved preference). `p tune FILE FN SPEC...` runs a genetic algorithm (population 8, tournament by elitism, crossover, mutation) where every candidate is compiled, **must return the same answer as the default build**, and is timed in a child process; the winner is re-measured against the default interleaved. Results are stored by content hash of the function's IR in `compiler/profiles.json`.

At build time the compiler asks `profiles.json` first for an exact hit (same IR hash), then for the **nearest neighbour** on a feature vector (instructions, loop depth, loops, calls, memory ops, multiplies, shifts, divisions, float ops), and uses its genes only if that neighbour gained at least 5% and is close. This is a small learned model (k-nearest-neighbour, k=1) trained on the six benchmark kernels, so it is honest to call it a learned heuristic, not deep learning.

Measured on this machine (4 shared vCPUs, so +-3% is noise):

| kernel | default | tuned | gain | genes changed |
|---|---|---|---|---|
| fnv hash | 4.3 ms | 4.3 ms | -0.6% | none |
| sieve | 1.33 ms | 1.31 ms | +1.0% | none |
| **sha256** | 18.2 ms | 12.7 ms | **+43%** | dce off, wbase 4, prefer callee-saved |
| quicksort | 10.9 ms | 10.9 ms | -0.6% | none |
| matmul | 11.6 ms | 11.2 ms | +3.1% | below threshold, discarded |
| fib | 9.3 ms | 9.3 ms | 0% | none |

One kernel in six benefits; the rest are within noise. The search is cheap, safe (wrong answers are disqualified) and the profile is shared by content hash, so a function is only ever tuned once.

## 6. Where the "DNA", "protein folding" and "string theory" ideas stand
See `GENOME.md`. Tested and kept: a shared codon dictionary (bodies shrink to 57% of raw; storage only), CRC16 error correction (corrects all single-bit flips; not a security feature), unfolding compact source into core IR (the `for`/`while` result above). The genetic search is the one mechanism that changes machine code quality. **"Info blocks from string theory": no testable mapping to code generation was found, so nothing was built under that name** and no claim is made.

## 7. Honest limits of the compiler
It does not beat C. Across the six kernels P-Type is level on memory-bound loops (hash, sieve) and 1.2x to 3.2x slower on recursion (fib), SHA-256 and matrix multiply. The causes are known (see `BENCHMARKS.md`): every call has a stack-limit prologue, bounds checks inside inner loops are only removed for the simplest loop shapes, no vectorisation, no instruction scheduling, no rematerialisation. Each is a back-end project; none needs a language change.
