<p align="center"><img src="docs/img/p-type-banner.png" alt="P-Type" width="100%"></p>

<p align="center">
<b>A verified systems language with its own compiler, built to be written by people and AI alike.</b>
</p>

<p align="center">
<a href="CHANGELOG.md"><img src="https://img.shields.io/badge/release-1.0.0-7FDCFF?style=flat-square&labelColor=111832" alt="release 1.0.0"></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/licence-MIT-EEF2FF?style=flat-square&labelColor=111832" alt="MIT licence"></a>
<img src="https://img.shields.io/badge/targets-x86--64%20%C2%B7%20AArch64%20%C2%B7%20RISC--V%20%C2%B7%20bare%20metal-A86BFF?style=flat-square&labelColor=111832" alt="targets">
<img src="https://img.shields.io/badge/tests-15%20suites-5DFF9B?style=flat-square&labelColor=111832" alt="15 test suites">
</p>

<p align="center">
<a href="#install">Install</a> ·
<a href="#a-quick-tour">Tour</a> ·
<a href="#the-family">Family</a> ·
<a href="#performance">Performance</a> ·
<a href="#safety">Safety</a> ·
<a href="#documentation">Docs</a> ·
<a href="CHANGELOG.md">Changelog</a>
</p>

---

```text
fn fnv s:buf h -> i64
  for i 0 len(s)
    h = (h ^ s[i]) * 0x100000001b3
  end
  ret h
endfn
```

P-Type compiles to native code for x86-64, AArch64 and RISC-V, and to bootable kernels. Every
program passes a **verifier** before it runs: memory is bounds-checked, there is no undefined
behaviour, and a function reaches the outside world only through the **capabilities** it
declares. The compiler is written in P-Type and rebuilds itself byte for byte.

<table>
<tr>
<td width="25%" valign="top"><b>Verified</b><br>Types, bounds and capabilities are checked again every time a binary loads. A hostile binary is rejected, not run.</td>
<td width="25%" valign="top"><b>Compact</b><br>The same algorithms as C in a third fewer tokens, so models write it cheaply and people read it quickly.</td>
<td width="25%" valign="top"><b>Close to C</b><br>1.39x the time of gcc -O2 on average while checking every access; ties C on hashing.</td>
<td width="25%" valign="top"><b>Self-hosting</b><br>A 41 KB compiler written in P-Type, with no C, assembler, linker or Python in its path.</td>
</tr>
</table>

## Install

P-Type needs Linux x86-64 for native code and Python 3.11 or later for the reference toolchain.
There is nothing to build.

```sh
git clone https://github.com/hugoneale/P-Language.git p-type && cd p-type
bin/p version                        # P-Type 1.0.0
bin/p run examples/core.p fib 30     # compile natively and run
tests/run_all.sh                     # the full test suite (about two minutes)
```

Optional: `qemu-user` and cross gcc for the AArch64 and RISC-V tests, `qemu-system-x86_64` for the
boot tests, node and Chromium for the dP browser tests.

## A quick tour

**Functions and expressions.** Parameters without a type are 64-bit integers. Arithmetic wraps;
division by zero traps.

```text
fn gcd a b -> i64
  while b != 0
    t = urem(a, b)
    a = b
    b = t
  end
  ret a
endfn
```

**Buffers.** A `buf` is a pointer and a length that cannot be separated. `s[i]` reads a byte;
`buf16`, `buf32` and `buf64` set the element width. Every access is checked, and the optimiser
removes the checks it can prove.

```text
fn sum t:buf64 -> i64
  s = 0
  for i 0 len(t)>>3
    s += t[i]
  end
  ret s
endfn
```

**Capabilities and hardware.** A function that touches the outside world says so, and its callers
must too. Device registers are declared once and every access is checked against the map.

```text
device COM1 port 0x3f8
  reg DATA 0 1
  reg LSR 5 1 ro
end

fn uart_put c !hw
  loop
    s = rd COM1.LSR
    if s & 0x20 != 0 break
  end
  wr COM1.DATA c
endfn
```

**Tests next to the code.** `bin/p test` runs each test in the VM and as native code, and fuzz
targets must agree on every input.

```text
test gcd_known
  expect gcd(48, 18) == 6
endtest
fuzz gcd 500
```

Every compact line lowers to the one-operation-per-line core form that the verifier reads, so
both forms mix freely. The full grammar is in [docs/LANGUAGE.md](docs/LANGUAGE.md), and
[docs/AI-PROMPT.md](docs/AI-PROMPT.md) is the one-page brief for a model.

## The family

<p align="center"><img src="docs/img/family.png" alt="The P-Type family: thirteen sister languages, each lit by one colour of the spectrum" width="100%"></p>

Thirteen sister languages share one compiler, one verifier and one binary format, so a driver in sP,
a test in tP and a model in aP link together with no glue. Each takes one colour from the
spectrum of the glass P, on its letter only.

| | language | for | entry point |
|---|---|---|---|
| <img src="brand/family/tP-128.png" height="30" alt="tP"> | **Test** | tests, fuzzing, benchmarks | `test`, `expect`, `fuzz`, `bench`; `bin/p test` |
| <img src="brand/family/sP-128.png" height="30" alt="sP"> | **System** | kernels and drivers | `device` and `reg` maps, checked `rd` and `wr` |
| <img src="brand/family/xP-128.png" height="30" alt="xP"> | **Shell** | scripts and automation | `.xp` scripts; `bin/p x` |
| <img src="brand/family/qP-128.png" height="30" alt="qP"> | **Query** | data and state | `query count\|sum\|min\|max\|first … where …` |
| <img src="brand/family/dP-128.png" height="30" alt="dP"> | **Design** | interfaces and visual effects | `.dp` files; [lib/fx.p](lib/fx.p) |
| <img src="brand/family/mP-128.png" height="30" alt="mP"> | **Media** | sound and media files | [lib/mp.p](lib/mp.p) |
| <img src="brand/family/nP-128.png" height="30" alt="nP"> | **Network** | packets and protocols | [lib/np.p](lib/np.p) |
| <img src="brand/family/aP-128.png" height="30" alt="aP"> | **AI** | inference | [lib/ap.p](lib/ap.p) |
| <img src="brand/family/cP-128.png" height="30" alt="cP"> | **Compute** | numeric kernels | [lib/cp.p](lib/cp.p) |
| <img src="brand/family/wP-128.png" height="30" alt="wP"> | **Web** | HTTP | [lib/wp.p](lib/wp.p) |
| <img src="brand/family/uP-128.png" height="30" alt="uP"> | **User** | app lifecycle | [lib/up.p](lib/up.p) |
| <img src="brand/family/gP-128.png" height="30" alt="gP"> | **General** | everyday apps | [std/](std) |

Each language is explained, with examples, in [docs/FAMILY.md](docs/FAMILY.md).

## Performance

<img src="graphics/vs-c.png" alt="P-Type 1.0 against C on six kernels" width="100%">

Measured by `tools/bench_c.py`: C, the previous release and the current one, run interleaved
on one machine, best of 15, with every checksum compared. P-Type does **not** beat C yet. It ties
on memory-bound work and is slowest on deep recursion. The record of what was tried, kept and
rejected is in [docs/OPTIMISATION.md](docs/OPTIMISATION.md).

<img src="graphics/tokens.png" alt="Source tokens for the six kernels, and compiler output after one mistake" width="100%">

## Safety

<img src="docs/img/security.gif" alt="A capability violation rejected at compile time, an out-of-bounds read trapping at run time" width="100%">

- **One trust gate.** The verifier checks types, bounds, scopes and capabilities, and runs again
  when a binary loads.
- **No undefined behaviour.** Out-of-bounds access, division by zero and stack exhaustion trap
  cleanly. Arithmetic wraps.
- **Capabilities, not ambient authority.** `!os`, `!hw` and `!thread` are declared, and a caller
  must hold every capability of its callees.
- **Typed hardware and tensors.** sP rejects a write to a read-only register at compile time; aP
  traps on a mismatched matrix shape.
- **Tested hard.** Fifteen suites, differential testing between the VM and the native back ends,
  and a stress run with millions of hostile inputs. See [docs/SECURITY.md](docs/SECURITY.md).

## Glass from the first frame

<img src="docs/img/dp-effects.gif" alt="Aero glass, frost, blur, liquid glass and caustic light, rendered by P-Type" width="100%">

dP, the design language, has blur, frost, Aero, liquid glass and caustic light as built-in
materials. In a browser they map to CSS; natively they are drawn by [lib/fx.p](lib/fx.p), written
in P-Type, on any framebuffer, including from a bare kernel with no operating system. See
[docs/dP-effects.md](docs/dP-effects.md).

## Self-hosting

```sh
bin/pc < selfhost/pc.p > pc2       # the compiler, written in P-Type, compiling itself
cmp bootstrap/pc-x86_64 pc2        # identical: the fixpoint
bin/pc < examples/bare/hello_kernel.p > hello.bin
qemu-system-x86_64 -kernel hello.bin
```

[`selfhost/pc.p`](selfhost/) compiles core P-Type straight to x86-64 machine code: a Linux
executable, or a multiboot kernel that builds its own page tables and enters long mode. The
Python reference toolchain produces the same bytes, so each checks the other.

## Toolchain

| command | does |
|---|---|
| `bin/p check FILE [--json]` | preprocess and verify; `--json` gives machine-readable diagnostics |
| `bin/p run FILE FN ARGS` | run natively (VM elsewhere) |
| `bin/p build FILE -o OUT --target T` | `x86_64`, `aarch64`, `riscv64` or `portable` |
| `bin/p test FILE [--bench]` | tP tests, fuzz targets and benchmarks |
| `bin/p x SCRIPT.xp` | run an xP script |
| `bin/p dp FILE.dp -o page.html` | render a dP design |
| `bin/p tune FILE FN SPEC` | evolve per-function compiler settings against measured time |
| `bin/p explain CODE` | explain an error code and its usual fixes |
| `bin/pc` | the self-hosted compiler (core P-Type, x86-64) |

## Documentation

| | |
|---|---|
| [Language reference](docs/LANGUAGE.md) | the core form, compact P-Type and every construct |
| [Guide](docs/GUIDE.md) | writing your first programs |
| [The family](docs/FAMILY.md) | the thirteen sister languages |
| [AI brief](docs/AI-PROMPT.md) | the one page a model needs |
| [Standard library](docs/STDLIB.md) | `std/` |
| [dP](docs/dP.md) and [effects](docs/dP-effects.md) | the design language |
| [Self-hosting](selfhost/README.md) | the compiler written in P-Type |
| [Security](docs/SECURITY.md) | the safety model and how it is tested |
| [Optimisation](docs/OPTIMISATION.md) and [benchmarks](docs/BENCHMARKS.md) | performance, honestly |
| [Errors](docs/ERRORS.md) | diagnostics and error codes |
| [Brand](brand/BRAND.md) | the mark and the family colours |

## Status

**In 1.0:** everything above. **Not yet:**
- The self-hosted compiler reads core P-Type only: no compact form, structs, modules or sister
  syntax yet, and no optimiser. The Python toolchain handles those.
- Eight specialist extensions (hardware description, robotics, 3D, functional, embedded, physics,
  crypto, logic) are planned, not built.
- No GPU back end, heap allocator or raw pointers. No formal proof of the verifier.
- Not measured: how often a model writes correct P-Type the first time.

## Built for NeOS

P-Type is the language of **NeOS**, an operating system written from the boot loader up in P-Type
and its sister languages. Its needs set the roadmap: [docs/NEOS.md](docs/NEOS.md).

## Licence

MIT. See [LICENSE](LICENSE).
