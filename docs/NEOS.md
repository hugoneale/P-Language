# Using P-Type for NeOS

> **Status (P-Type 7).** NeOS is to be written fully in P-Type. Already in place: a compiler written in P-Type that rebuilds itself byte for byte (`selfhost/`); bootable kernels compiled by it, which enter 64-bit long mode on their own (`examples/bare/`); port I/O, device memory, interrupt control; threads and atomics; and the glass renderer that draws Aero, frost, liquid glass and caustic light from the first frame of boot (`lib/fx.p`, `docs/dP-effects.md`). Since P-Type 1.1 the self-hosted compiler also has interrupt functions (`isr`/`esr`), descriptor-table, control-register, MSR and cpuid forms and `phys` windows over any address, and NeOS 0.2 uses them for its kernel: IDT, panic bundle, physical page allocator, paging above 4 GiB, heap, preemptive scheduler, capabilities and IPC. Next: a ring-3 return form, SMP, and porting the optimiser and the other back ends into the self-hosted compiler.

## What P-Type is ready to do today
- Write pure, verified, memory-safe components (parsers, codecs, hashes, schedulers' data structures, filesystems' on-disk logic) that run unchanged on a VM, x86-64 and AArch64.
- Load **untrusted** code safely: ship the PTH1 binary; the kernel verifies it, then compiles or interprets it. A module can only reach hardware through capabilities the kernel hands it.
- Build UI with dP and render it either to HTML (hosted shell) or to an SVG/scene snapshot with dP's own layout engine (no browser).
- Manage components with ppm, with capability review at install time.

## What is still missing for a kernel (be realistic)
1. **A native loader.** The toolchain is Python. NeOS needs the verifier, decoder and one back end re-implemented in a systems language (C or P-Type itself). The spec is small: `COMPILER-INTERNALS.md` + `tests/`. The bench loader (`bench/pith/loader.c`) shows the native side of loading. A self-hosted P-Type compiler written in P-Type is the natural milestone, and the test suite is the acceptance test.
2. **Heap, interrupts, threads, privileged instructions.** See `EVOLVING.md`. The intended design keeps all of these outside the language, as capabilities implemented by the loader.
3. **RISC-V back end** and 32-bit targets.
4. **Speed.** Within 1.0x to 3.2x of C today; acceptable for most services and drivers on the control path, not yet for a hot inner loop.

## Suggested first milestones
| milestone | done when |
|---|---|
| M1 native verifier+decoder in C, passing `tests/` binaries | `stress.py` mutants rejected identically |
| M2 x86-64 back end in P-Type (self-host) | compiles `std/` and the benchmark kernels bit-identically to the Python one |
| M3 capability table + first drivers (console, timer) as P-Type modules | a P-Type module prints through `!io.console` |
| M4 RISC-V back end | `tests/test_a64.py` equivalent passes on RISC-V under QEMU |
| M5 dP shell on the framebuffer | `p dp` scene snapshot drawn by a P-Type blitter |

## User programs (`target user`, P-Type 1.2)

A program whose first line is `target user` is compiled to a flat image that the NeOS kernel maps at `0x80_0000_0000`
into its own address space and starts in ring 3. It talks to the kernel with `r = syscall NR a b c d e f` (compiled to
`int 0x80`; the syscall numbers are in NeOS `docs/KERNEL.md`) and needs `!os` to do so. `main` returns the exit code.
Statics live 1 MiB above the code, and there are 56 KiB of stack. No hardware forms work in ring 3 (the CPU faults them).
