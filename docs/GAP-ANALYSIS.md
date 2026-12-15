# What P-Type is missing, compared with C, C++, C#, Java, Python and Rust

> **Updated for P-Type 7.** Since this table was first written, P-Type gained global state, direct hardware access, threads and atomics, small integer types and f32, SIMD bulk operations, function pointers, a RISC-V back end, a self-hosting compiler written in P-Type (`selfhost/`), bootable bare-metal kernels and the native glass renderer (`lib/fx.p`). The rows below are updated to match.

An honest table. "Yes" means P-Type has it today and it is tested. "Workaround" means P-Type can express the same thing in a different, usually more verbose, way. "No" means it cannot be done yet, and the roadmap says how.

| Capability | C | C++ | C# | Java | Python | Rust | P-Type now |
|---|---|---|---|---|---|---|---|
| Integer arithmetic, 64-bit | yes | yes | yes | yes | big ints | yes | **yes** (wrapping, plus `*_chk` trapping forms) |
| 8/16/32-bit integers as types | yes | yes | yes | yes | no | yes | **yes** (P-Type 7): `u8 i8 u16 i16 u32 i32` parameters and locals, normalised after every assignment |
| Floating point | yes | yes | yes | yes | yes | yes | **yes** f64 and f32 (P-Type 7) |
| Pointers / references | yes | yes | yes | refs | refs | yes | **no, by design**: buffers with bounds instead |
| Heap allocation | malloc | new | GC | GC | GC | Box/Vec | **workaround**: `std.arena`, `std.vec`, `std.hashmap` over a caller buffer |
| Global / static variables | yes | yes | yes | yes | yes | yes | **yes** (P-Type 7): `static NAME SIZE` zeroed regions, plus `mmio` device regions behind `!hw` |
| Structs | yes | yes | yes | classes | classes | yes | **yes** as byte layouts (`struct`, `get`, `put`) |
| Enums, switch | yes | yes | yes | yes | match | yes | **yes** |
| Function pointers / callbacks | yes | yes | delegates | lambdas | yes | closures | **yes** (P-Type 7): typed tables with `sig`, `fnref` and `icall`; a forged handle can only reach a function of the same type |
| Generics / templates | no | yes | yes | yes | duck typing | yes | **workaround**: `macro` (textual) |
| Traits, interfaces, inheritance | no | yes | yes | yes | yes | yes | **no** |
| Closures, iterators | no | lambdas | yes | yes | yes | yes | **no** |
| Modules, packages | headers | modules | namespaces | packages | yes | crates | **yes** (`use`, `ppm`, lockfile, capability gate) |
| Error handling | errno | exceptions | exceptions | exceptions | exceptions | Result | **yes** by convention: negative errno + `try`; traps for bugs |
| Strings | char* | std::string | yes | yes | yes | String/&str | **workaround**: byte buffers + `std.str` (decimal only; no Unicode helpers, no formatting) |
| Threads, atomics, async | pthreads | std::thread | Task | threads | threads/async | threads | **yes** (P-Type 7): `spawn`/`join` structured threads and `atomic` add/swap/CAS/load/store on x86-64, AArch64 and RISC-V; no async yet |
| Inline assembly / SIMD | yes | yes | Vector<T> | Vector API | numpy | yes | **partly** (P-Type 7): bulk vector operations (SSE2 on x86-64), port I/O, `cli/sti/hlt`, `rdtsc`; no inline assembly by design |
| Calling C / FFI | native | native | P/Invoke | JNI | ctypes | extern | **workaround**: capability-gated host imports (`import ... !cap`) |
| Reflection, runtime types | no | RTTI | yes | yes | yes | limited | no |
| Debugger / diagnostics | gdb | gdb | VS | JDWP | pdb | gdb | **yes**: report levels, replay of native traps, bug bundles (docs/ERRORS.md) |
| Memory safety | no | no | yes | yes | yes | yes | **yes** (every access checked; no pointers) |
| Speed relative to C | 1.0 | 1.0 | 1.3 to 3 | 1.2 to 2.5 | 30+ | 1.0 | **1.0 to 3.1** (measured, see BENCHMARKS.md and OPTIMISATION.md) |

## What blocks building the whole of NeOS in P-Type today

Ordered by how much it hurts:
1. **No global or static state.** A kernel is mostly long-lived tables (process table, page tables, device state). Today you pass a "kernel state" buffer into every function. It works and is safe, but is clumsy. *Roadmap*: `static NAME size` declarations that the verifier gives a fixed region in a per-program data segment, access by capability.
2. **No raw hardware access.** A kernel needs port I/O, MMIO, control registers and interrupts. *Roadmap*: `!hw` capability with `mmio_ld32 / mmio_st32 / inb / outb` host imports that only the kernel image may hold, and a `naked` entry-point attribute for interrupt stubs written in the small assembly layer.
3. **No concurrency.** SMP scheduling and locks need atomics. *Roadmap*: `atomic_add/cas/xchg` ALU ops with x86 `lock` and AArch64 `ldaxr/stlxr` lowering, plus a memory model chapter.
4. **No 32-bit / sub-word values, no f32, no SIMD.** Slower on some drivers and crypto. *Roadmap*: `i32/u8` typed slots, `f32`, then 128-bit vectors.
5. **No indirect calls.** `dispatch` covers fixed tables only (system-call tables, driver ops). Open-ended plugins need a verified function-pointer type.
6. **Text handling.** No Unicode, no formatting. A shell and filesystem need `std.fmt` and `std.utf8`.
7. **Targets.** RISC-V, 32-bit ARM, x86-32 and WebAssembly backends do not exist.

## What P-Type already does that the six mainstream languages do not
- Every memory access checked with no pointers, so a whole class of kernel exploits cannot be written.
- Capabilities in the type of every function, verified, and a package manager that refuses a dependency asking for more than your project allows.
- The verifier, not the compiler, is the trust boundary: the binary is verified again at load.
- A grammar small enough to give to an AI in about 1,000 tokens, with errors an AI can fix in one step (11 to 19 tokens against 49 to 193 for gcc, rustc and javac) and report levels built for AI loops.
- One source file can contain the program and its dP interface.

## What P-Type is not
It does not beat C on speed. It is within 1.0 to 3.2 times of C on the measured kernels. It is a small, strict systems language, not yet a general-purpose one: expect to write more lines, not fewer, than Python or Rust for anything that wants dynamic data.

## Suggested order of work
1. `static` data and `!hw` capability (unblocks a bootable kernel skeleton).
2. Atomics and `naked` stubs (unblocks SMP and interrupts).
3. Sub-word types, `f32`, `std.fmt`, `std.utf8`.
4. Typed function pointers with verified signatures; RISC-V and WebAssembly backends.
5. SIMD.
