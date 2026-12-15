<p align="center"><img src="docs/img/p-type-banner.png" alt="P-Type programming language" width="100%"></p>

<p align="center"><b>A small systems language written by AI and trusted by machines.</b><br>
Self-hosting · verified before it runs · memory safe · capability-secured · four CPU targets · glass from the first frame of boot</p>

<p align="center"><img src="docs/img/dp-effects.gif" alt="Aero glass, frost, blur, liquid glass and caustic light, rendered by P-Type" width="100%"></p>
<p align="center"><sub>Every pixel above is computed by P-Type code (<a href="lib/fx.p">lib/fx.p</a>) on the CPU, with no GPU, no floating point and no libraries. The same frame boots on bare metal.</sub></p>

P-Type is the language **NeOS** is written in. It stays close to machine code, but every program
passes a verifier before it runs. Memory is bounds-checked, there is no undefined behaviour, and a
function can only touch the outside world through the capabilities it declares. It ships with its
own compiler written in P-Type, its own design language **P-Type (dP)** and its own package
manager.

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

---

## Built by AI, checked by the machine

<img src="docs/img/ai-build.gif" alt="An AI writes a P-Type program, the verifier names the missing capability, the AI fixes it and the self-hosted compiler builds a 475-byte executable" width="100%">

One statement per line and no nesting make P-Type cheap for a model to write and to fix. In the
recording, the AI's first try is missing a capability. The verifier names the rule and the fix
in one line (machine-readable with `--json`). The fixed program is built by `pc`, the compiler
written in P-Type, into a complete 475-byte executable. Every command in the recording ran for
real (`tools/make_gifs.py`).

## It compiles itself, and it boots

```sh
bin/pc < selfhost/pc.p > pc2          # the compiler, written in P-Type, compiling itself
cmp bootstrap/pc-x86_64 pc2           # identical, byte for byte: the fixpoint
bin/pc < examples/bare/hello_kernel.p > hello.bin
qemu-system-x86_64 -kernel hello.bin  # a kernel: P-Type switches the CPU to 64-bit mode itself
```

[`selfhost/pc.p`](selfhost/) is a complete compiler for core P-Type, written in P-Type. It writes
x86-64 machine code directly: a Linux executable, or with `target bare` a bootable kernel image
that builds its own page tables and enters long mode. There is **no C, no assembler, no linker
and no Python** in that path. The 41 KB seed rebuilds itself in 4 ms. The Python reference
toolchain produces the very same bytes, so the seed can be checked by an independent route.
Programs it builds agree with the reference VM on 3,000 random programs.

<table><tr>
<td width="62%"><img src="docs/img/dp-boot.png" alt="the dP demo drawn by a bare kernel in QEMU"></td>
<td>The frame at the top of this page, drawn by a <b>bare kernel</b> in QEMU. It finds the display on PCI, sets the video mode through ports and renders glass into the framebuffer. The test suite compares it with the Linux render pixel for pixel.</td>
</tr></table>

## P-Type (dP): glass, frost, Aero, liquid glass and light

| material | how it is drawn |
|---|---|
| `blur` | separable box blur with running sums, so the cost per pixel stays the same at any radius |
| `frost` | strong blur, a white veil and stable per-pixel grain |
| `aero` | tinted blur, a gloss highlight, streaks and a lit edge |
| `liquid` | a thick-lens model: the backdrop bends at the rim and red, green and blue bend by different amounts (dispersion) |
| `caustic` | the moving web of light on the floor of a pool |

The same names work in dP (`.panel { material: frost; blur: 24 }`). The browser output maps them
to real `backdrop-filter`, and the native renderer draws them on a framebuffer, in a kernel as
much as in an app. See [docs/dP-effects.md](docs/dP-effects.md), which also covers the planned
GPU path.

![dP showcase](graphics/dp-showcase.png)

## Security you can see

<img src="docs/img/security.gif" alt="A capability violation rejected at compile time, an out-of-bounds read trapping at run time, and the development report explaining it" width="100%">

![safety](graphics/safety.png)

- **The verifier is the only trust gate.** Types, bounds and capabilities are checked again when
  a binary loads, so a hostile binary is rejected rather than run (400 corrupted inputs per run).
- **Capabilities, not ambient authority.** `!os`, `!hw` and `!thread` are declared on the
  function, and a caller must hold every capability of its callees.
- **Function pointers that cannot be forged.** A handle indexes a typed table, so the worst a
  forged handle can do is call another function of the same type.

## The consolidation pipeline and the evolving compiler

![pipeline](graphics/pipeline.png)

Source is consolidated in stages: modules, structs and macros are expanded, unused code is
shaken out, everything is verified, then optimised. It ends as a portable verified binary or
native code for x86-64, AArch64 or RISC-V. Each function carries a genome of compiler settings,
and a genetic search tunes it against measured run time.

![genome](graphics/genome.png)

## Speed, honestly

![speed](graphics/benchmark.png)

P-Type **does not beat C yet**. It ties C on memory-bound loops and is 1.2x to 3.1x slower on
call-heavy and arithmetic-heavy kernels, while checking every access. This round's experiments
made recursive calls 11 % faster. One idea that made quicksort slower was rejected. The full
record and the plan to close the gap are in [docs/OPTIMISATION.md](docs/OPTIMISATION.md).

## Systems features (P-Type 7)

| | |
|---|---|
| **Global state** | `static NAME SIZE`: zeroed program memory, as a bounds-checked buffer |
| **Hardware** | `mmio` device memory, `inb/outb`, `rdtsc`, `cli/sti/hlt`, all behind `!hw` |
| **Threads and atomics** | `spawn`/`join` (structured), atomic add/swap/CAS/load/store, on a libc-free runtime |
| **Small numbers and SIMD** | `u8 … i32` types, `f32`, bulk vector operations (SSE2 on x86-64) |
| **Function pointers** | `sig`, `fnref`, `icall`: typed tables, trap on a bad handle |
| **CPU targets** | x86-64, AArch64, **RISC-V (new)**, and the portable VM, all tested against each other |

![features](graphics/features.png)

## Try it

```sh
bin/p check examples/p7.p                    # parse and verify (add --json for machine-readable errors)
bin/p run examples/core.p fib 30             # native on x86-64 Linux, VM elsewhere
bin/p build prog.p -o prog --target riscv64  # or x86_64, aarch64, portable
bin/pc < prog.p > prog                       # the self-hosted compiler (core P-Type, x86-64)
examples/fx/build.sh                         # the glass demo, as a Linux program and as a kernel
bin/p dp examples/fx/materials.dp -o app.html
tests/run_all.sh                             # every test
```

The self-hosted compiler needs only an x86-64 Linux kernel. The reference toolchain needs
Python 3.11+. Optional: qemu-user and cross gcc (AArch64 and RISC-V tests), qemu-system-x86_64
(boot tests), node and Chromium (dP browser tests).

## More

![tokens](graphics/tokens.png)
![ppm](graphics/ppm.png)
![stress](graphics/stress.png)

Docs: [language](docs/LANGUAGE.md) · [guide](docs/GUIDE.md) · [AI prompt](docs/AI-PROMPT.md) ·
[self-hosting](selfhost/README.md) · [dP](docs/dP.md) · [dP effects](docs/dP-effects.md) ·
[security](docs/SECURITY.md) · [optimisation](docs/OPTIMISATION.md) · [benchmarks](docs/BENCHMARKS.md) ·
[gap analysis](docs/GAP-ANALYSIS.md) · [NeOS](docs/NEOS.md) · [brand](brand/BRAND.md)

## Status and honesty

**Implemented and tested:** everything above.

**Not yet:**
- The self-hosted compiler covers core P-Type on x86-64 only. It has no preprocessor (structs,
  modules), floats, threads or optimiser yet. The rest of the toolchain is still Python and is
  being ported, checked against itself by the same differential tests.
- No GPU path: the glass is CPU-rendered, about 0.25 s for a full 1024x640 frame.
- No heap allocator or raw pointers, by design so far.
- No proof of the verifier.
- Not measured: how often a model writes correct P-Type the first time.

Licence: MIT.
