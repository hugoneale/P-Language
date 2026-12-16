<p align="center"><img src="docs/img/p-type-banner.png" alt="P-Type programming language" width="100%"></p>

<h3 align="center">One glass P. Twelve sister languages. Every program verified before it runs.</h3>

<p align="center">
Self-hosting · memory safe · capability-secured · four CPU targets · glass from the first frame of boot<br>
<b>P-Type is the language NeOS is written in.</b>
</p>

<p align="center"><img src="docs/img/dp-effects.gif" alt="Aero glass, frost, blur, liquid glass and caustic light, rendered by P-Type" width="100%"></p>
<p align="center"><sub>Every pixel above is computed by P-Type code on the CPU, with no GPU, no floating point and no libraries. The same frame boots on bare metal.</sub></p>

---

## Contents

1. [What P-Type is](#what-p-type-is)
2. [The family](#the-family)
3. [One foundation](#one-foundation)
4. [It compiles itself, and it boots](#it-compiles-itself-and-it-boots)
5. [dP: glass, frost, Aero, liquid glass and light](#dp-glass-frost-aero-liquid-glass-and-light)
6. [Built by AI, checked by the machine](#built-by-ai-checked-by-the-machine)
7. [Security you can see](#security-you-can-see)
8. [Speed, honestly](#speed-honestly)
9. [Try it](#try-it)
10. [Status](#status)

---

## What P-Type is

P-Type stays close to machine code, but every program passes a **verifier** before it runs.
Memory is bounds-checked, there is no undefined behaviour, and a function can only touch the
outside world through the **capabilities** it declares (`!os`, `!hw`, `!thread`). One statement
per line and no hidden control flow make it cheap for a model to write and easy for a person to
review. It ships with its own compiler, written in P-Type.

```text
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

## The family

<p align="center"><img src="docs/img/family.png" alt="The P-Type family: twelve sister languages, each lit by one colour of the spectrum" width="100%"></p>

The caustic P splits light into a spectrum, and each sister language takes one colour from it.
**Only the small letter changes colour; the P is always the same glass P.** Each sister is a
front end for one kind of work, and all of them compile to the same verified binary, so a test
in tP, a driver in sP and a model in aP link together with no glue.

| | language | for | how | example |
|---|---|---|---|---|
| <img src="brand/family/tP-128.png" height="34" alt="tP"> | **Test** | tests, fuzzing, benchmarks | `test` / `expect` / `fuzz` / `bench`, run with `p test` | [tp.p](examples/family/tp.p) |
| <img src="brand/family/sP-128.png" height="34" alt="sP"> | **System** | kernels and drivers | `device` / `reg` maps, checked `rd` and `wr` | [sp.p](examples/family/sp.p) |
| <img src="brand/family/xP-128.png" height="34" alt="xP"> | **Shell** | scripts and automation | top-level statements, `say`, `print`, run with `p x` | [xp.xp](examples/family/xp.xp) |
| <img src="brand/family/qP-128.png" height="34" alt="qP"> | **Query** | data and state | `query count\|sum\|min\|max\|first … where …` | [qp.p](examples/family/qp.p) |
| <img src="brand/family/dP-128.png" height="34" alt="dP"> | **Design** | interfaces and visual effects | `.dp` pages, `material: frost` | [materials.dp](examples/fx/materials.dp) |
| <img src="brand/family/mP-128.png" height="34" alt="mP"> | **Media** | sound and media files | [lib/mp.p](lib/mp.p): synth, mix, echo, WAV | [chime.p](examples/family/chime.p) |
| <img src="brand/family/nP-128.png" height="34" alt="nP"> | **Network** | packets and protocols | [lib/np.p](lib/np.p): checksum, CRC-32, IPv4, UDP | [net.p](examples/family/net.p) |
| <img src="brand/family/aP-128.png" height="34" alt="aP"> | **AI** | inference | [lib/ap.p](lib/ap.p): shape-checked fixed-point tensors | [xor.p](examples/family/xor.p) |
| <img src="brand/family/cP-128.png" height="34" alt="cP"> | **Compute** | numeric kernels | [lib/cp.p](lib/cp.p): dot, axpy, scan, stencil | [lib_tests.p](examples/family/lib_tests.p) |
| <img src="brand/family/wP-128.png" height="34" alt="wP"> | **Web** | HTTP and the web | [lib/wp.p](lib/wp.p): zero-copy request parser | [lib_tests.p](examples/family/lib_tests.p) |
| <img src="brand/family/uP-128.png" height="34" alt="uP"> | **User** | app lifecycle | [lib/up.p](lib/up.p): checked state machine | [lib_tests.p](examples/family/lib_tests.p) |
| <img src="brand/family/gP-128.png" height="34" alt="gP"> | **General** | everyday apps | [std/](std): strings, vectors, maps, sorting | [STDLIB.md](docs/STDLIB.md) |

Every sister is built and tested (`tests/test_family.py`, 45 checks). Eight specialist
extensions (Hardware, Robotics, Visual 3D, Functional, Embedded, Physics, Crypto, Logic) are
planned and not built yet. **The full explanation of each language is in
[docs/FAMILY.md](docs/FAMILY.md).**

<table><tr>
<td width="50%"><b>tP</b> runs each test in the VM and as native code, and fuzz targets must agree on every input.
<pre>
PASS test gcd_known   vm: pass   native: pass
PASS fuzz mix   2000 runs, VM and native agree
tP: 2 tests, 2 fuzz targets, 0 benchmarks, 0 failures
</pre></td>
<td><b>sP</b> refuses a bad register map at compile time.
<pre>
device TIMER mmio 0xfee00000 0x400
  reg ID 0x20 4 ro
...
wr TIMER.ID 1
error[E-GENERIC]: TIMER.ID is read-only
</pre></td>
</tr></table>

<img src="docs/img/mp-chime.png" alt="Waveform of the NeOS boot chime, synthesised by mP" width="100%">
<p align="center"><sub>The NeOS boot chime, synthesised by mP in integer arithmetic (<a href="docs/img/neos-boot-chime.wav">listen</a>). Both compilers produce the same file, byte for byte.</sub></p>

## One foundation

```text
   tP  sP  xP  qP  dP  mP  nP  aP  cP  wP  uP  gP        sister languages and libraries
                         │
                 preprocessor (ppre)                       structs, modules, devices, queries, tests
                         │
                 verified P-Type binary                    one format for every sister
                         │
                    the verifier                           types, bounds, capabilities: the only trust gate
                         │
                  optimiser (popt)                         folding, propagation, accumulator recursion
                         │
      ┌──────────┬───────┴───┬───────────┬──────────┐
    x86-64    AArch64     RISC-V      portable VM   bare metal (multiboot kernel)
```

![pipeline](graphics/pipeline.png)

The sisters never get their own runtime or their own rules: everything they add is lowered to
plain P-Type before the verifier sees it, so no sister can weaken a safety guarantee. Each
function carries a genome of compiler settings, and a genetic search tunes it against measured
run time ([GENOME.md](docs/GENOME.md)).

## It compiles itself, and it boots

```sh
bin/pc < selfhost/pc.p > pc2          # the compiler, written in P-Type, compiling itself
cmp bootstrap/pc-x86_64 pc2           # identical, byte for byte: the fixpoint
bin/pc < examples/bare/hello_kernel.p > hello.bin
qemu-system-x86_64 -kernel hello.bin  # a kernel: P-Type switches the CPU to 64-bit mode itself
```

[`selfhost/pc.p`](selfhost/) is a complete compiler for core P-Type, written in P-Type. It writes
x86-64 machine code directly: a Linux executable, or with `target bare` a bootable kernel that
builds its own page tables and enters long mode. There is **no C, no assembler, no linker and no
Python** in that path. The 41 KB seed rebuilds itself in 4 ms, and the Python reference toolchain
produces the very same bytes, so the seed can be checked by an independent route. Every sister
library builds with it.

<table><tr>
<td width="62%"><img src="docs/img/dp-boot.png" alt="the dP demo drawn by a bare kernel in QEMU"></td>
<td>The frame at the top of this page, drawn by a <b>bare kernel</b> in QEMU. It finds the display on PCI, sets the video mode through ports and renders glass into the framebuffer. The test suite compares it with the Linux render pixel for pixel.</td>
</tr></table>

## dP: glass, frost, Aero, liquid glass and light

| material | how it is drawn |
|---|---|
| `blur` | separable box blur with running sums, so the cost per pixel stays the same at any radius |
| `frost` | strong blur, a white veil and stable per-pixel grain |
| `aero` | tinted blur, a gloss highlight, streaks and a lit edge |
| `liquid` | a thick-lens model: the backdrop bends at the rim, and red, green and blue bend by different amounts |
| `caustic` | the moving web of light on the floor of a pool |

The same names work in dP (`.panel { material: frost; blur: 24 }`). The browser output maps them
to real `backdrop-filter`, and the native renderer ([`lib/fx.p`](lib/fx.p)) draws them on a
framebuffer, in a kernel as much as in an app. See [dP-effects.md](docs/dP-effects.md), which also
covers the planned GPU path.

![dP showcase](graphics/dp-showcase.png)

## Built by AI, checked by the machine

<img src="docs/img/ai-build.gif" alt="An AI writes a P-Type program, the verifier names the missing capability, the AI fixes it and the self-hosted compiler builds a 475-byte executable" width="100%">

In the recording, the AI's first try is missing a capability. The verifier names the rule and the
fix in one line (machine-readable with `--json`). The fixed program is built by the self-hosted
compiler into a complete 475-byte executable. Every command in the recording ran for real
(`tools/make_gifs.py`). [AI-PROMPT.md](docs/AI-PROMPT.md) is the one-page brief a model needs.

![tokens](graphics/tokens.png)

## Security you can see

<img src="docs/img/security.gif" alt="A capability violation rejected at compile time, an out-of-bounds read trapping at run time, and the development report explaining it" width="100%">

![safety](graphics/safety.png)

- **The verifier is the only trust gate.** Types, bounds and capabilities are checked again when a
  binary loads, so a hostile binary is rejected rather than run.
- **Capabilities, not ambient authority.** A caller must hold every capability of its callees.
- **Function pointers that cannot be forged.** A handle indexes a typed table.
- **Hardware behind a map.** With sP, a driver cannot write a read-only register or touch an
  address outside its device.
- **Shapes that cannot lie.** With aP, a mismatched matrix multiply traps instead of reading the
  wrong memory.

![stress](graphics/stress.png)

## Speed, honestly

P-Type **does not beat C yet**, and it checks every memory access while C checks none. This round
narrowed the gap on five of six kernels; the average gap fell from **1.62x to 1.49x**.

| kernel | C (`gcc -O2`) | P-Type before | **P-Type now** | gap now |
|---|---|---|---|---|
| hash   | 381.0 ms | 384.3 | **380.5** | **a tie** |
| qsort  | 207.4 | 245.2 | **227.6** | 1.10x |
| sieve  | 244.4 | 361.9 | **314.0** | 1.28x |
| matmul |  64.1 | 101.1 |  **89.2** | 1.39x |
| sha    | 147.5 | 314.4 | **305.7** | 2.07x |
| fib    |  73.1 | 221.5 | **196.0** | 2.68x |

Four changes did it: accumulator recursion (gcc's fib rewrite), fused loop exits, 16-byte function
alignment, and register sharing from a real liveness analysis. All are checked against the VM by a
new randomised test (`tests/test_opt.py`), which caught both bugs planted to test it. The full
record, including what was tried and rejected, is in [OPTIMISATION.md](docs/OPTIMISATION.md).

![speed](graphics/benchmark.png)
<sub>The chart is the earlier cross-language shootout (C, C++, Rust, Java, C#, assembly; different inputs and machine, see <a href="docs/BENCHMARKS.md">BENCHMARKS.md</a>). The table above is the current P-Type against C.</sub>

## Systems features

| | |
|---|---|
| **Global state** | `static NAME SIZE`: zeroed program memory, as a bounds-checked buffer |
| **Hardware** | `mmio`, `inb/outb`, `rdtsc`, `cli/sti/hlt`, and sP device maps, all behind `!hw` |
| **Threads and atomics** | `spawn`/`join` (structured), atomic add/swap/CAS/load/store, on a libc-free runtime |
| **Small numbers and SIMD** | `u8 … i32`, `f32`, bulk vector operations (SSE2 on x86-64) |
| **Function pointers** | `sig`, `fnref`, `icall`: typed tables, trap on a bad handle |
| **CPU targets** | x86-64, AArch64, RISC-V and the portable VM, all tested against each other |

![features](graphics/features.png)

## Try it

```sh
bin/p check examples/p7.p                    # parse and verify (add --json for machine-readable errors)
bin/p run examples/core.p fib 30             # native on x86-64 Linux, VM elsewhere
bin/p test examples/family/tp.p --bench      # tP: tests, fuzz and benchmarks
bin/p x examples/family/xp.xp                # xP: run a script
bin/p build prog.p -o prog --target riscv64  # or x86_64, aarch64, portable
bin/pc < prog.p > prog                       # the self-hosted compiler (core P-Type, x86-64)
cat lib/mp.p examples/family/chime.p | bin/pc > chime && ./chime > chime.wav
examples/fx/build.sh                         # the glass demo, as a Linux program and as a kernel
bin/p dp examples/fx/materials.dp -o app.html
tests/run_all.sh                             # every test (14 suites)
```

The self-hosted compiler needs only an x86-64 Linux kernel. The reference toolchain needs Python
3.11+. Optional: qemu-user and cross gcc (AArch64 and RISC-V tests), qemu-system-x86_64 (boot
tests), node and Chromium (dP browser tests).

## Status

**Built and tested:** everything above, including all twelve sister languages.

**Not yet:**
- The eight specialist extensions (hP, rP, vP, fP, eP, pP, kP, lP) are planned only.
- The self-hosted compiler covers core P-Type on x86-64. It has no preprocessor (so no tP, sP,
  qP or xP syntax), floats, threads or optimiser yet; those still run in the Python toolchain,
  which checks itself against the same differential tests.
- No GPU path: glass is CPU-rendered, about 0.25 s for a full 1024x640 frame.
- No heap allocator or raw pointers, by design so far. No proof of the verifier.
- Not measured: how often a model writes correct P-Type the first time.

**Docs:** [family](docs/FAMILY.md) · [language](docs/LANGUAGE.md) · [guide](docs/GUIDE.md) ·
[AI prompt](docs/AI-PROMPT.md) · [self-hosting](selfhost/README.md) · [dP](docs/dP.md) ·
[dP effects](docs/dP-effects.md) · [security](docs/SECURITY.md) ·
[optimisation](docs/OPTIMISATION.md) · [benchmarks](docs/BENCHMARKS.md) ·
[gap analysis](docs/GAP-ANALYSIS.md) · [NeOS](docs/NEOS.md) · [brand](brand/BRAND.md)

Licence: MIT.
