<p align="center"><img src="brand/p-wordmark.svg" alt="P language" width="640"></p>

**P is a small systems language written by AI and trusted by machines.** It is close to machine code, verified before it runs, memory safe by construction, capability-secured, portable across CPUs, and ships with its own design language (dP) and package manager (ppm). It is the foundation language for NeOS.

```p
fn sum_u8 s:buf -> i64
  t = 0
  n = len s
  for i 0 n
    c = ld8 s i
    t = add t c
  end
  ret t
endfn
```

## Try it
```sh
bin/p check examples/core.p                  # parse + verify (add --json for machine-readable errors)
bin/p run examples/core.p fib 30             # native on x86-64 Linux, VM elsewhere
bin/p build prog.p -o prog.pbin              # portable verified binary;  --target x86_64 | aarch64
bin/p dp examples/dp/counter.dp -o app.html  # design language to a web page (or .svg)
bin/ppm init mylib                           # packages
tests/run_all.sh                             # every test
```
Needs Python 3.11+. Optional: qemu-user + gcc-aarch64-linux-gnu (AArch64 tests), node and Chrome (dP tests).

## What is in it
| | |
|---|---|
| **Language** | two types (`i64`, `buf`), f64 as bit patterns, structs, enums, switch, constant tables, modules, `for`/`while`, capabilities, bounds-checked memory, traps instead of undefined behaviour |
| **Smart compiler** | translation blocks, one verifier as the only trust gate, inlining, optimiser, x86-64 and AArch64 back ends, genetic per-function tuning with a learned profile store |
| **dP** | CSS-like rules, reactive state, JavaScript-like handlers, HTML or SVG output, can call P functions (compiled to JS) |
| **ppm** | semver, lock file, sha256 pinning, capability gate at install, directory/HTTP/path/git sources |
| **std** | mem, math, str, hash (crc32, adler32, fnv), sort |
| **Docs** | `docs/` (AI prompt, playbook, guide, reference, error and bug reporting modes `ERRORS.md`, honest gap analysis vs C/C++/C#/Java/Python/Rust `GAP-ANALYSIS.md`, dP, ppm, security, benchmarks, evolving the language) |

## The honest scorecard
![speed](graphics/benchmark.png)
P ties C on memory-bound loops and is 1.2x to 3.2x slower on calls and arithmetic-heavy kernels. It **does not beat C**. It does trap every bad memory access, as the next chart shows.

![safety](graphics/safety.png)
![tokens](graphics/tokens.png)
![pipeline](graphics/pipeline.png)
![genome](graphics/genome.png)
![dp](graphics/dp-showcase.png)
![ppm](graphics/ppm.png)
![stress](graphics/stress.png)
![features](graphics/features.png)

## Status and honesty
Implemented and tested: everything above. Not implemented: pointers/heap/threads, RISC-V and wasm back ends, SIMD, a native (non-Python) toolchain, a proof of the verifier. Not measured: how often an LLM writes correct P first time (only token and diagnostic sizes are measured). The "string theory info block" idea was investigated and produced no testable compiler mapping, so it is not in the language. See `docs/NEOS.md` and `docs/EVOLVING.md` for the road to a kernel.

Brand: three colours, Paper `#F7F8FA` (background), Orange `#FF7A1A` (primary), Slate `#1B2230` (secondary and text); the mark is a faceted isometric P (`brand/BRAND.md`).

Licence: MIT.
