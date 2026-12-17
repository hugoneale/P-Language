# Changelog

## Unreleased

- **Bare-metal images up to 5 MiB, and bigger compiler tables.** The x86-64 `target bare` layout moved the boot tables, the 256 KiB stack
  and the statics from 2 MiB to 6 MiB (`0x600000`, first static at `0x648000`), so code may now fill `0x100000`-`0x5fffff`
  (error 94 was at 1 MiB). The self-hosted compiler's own tables grew: 8 MiB of source and of output, 8000 functions (was 3000),
  16000 constants (4000), 2000 statics (500; the table was really 384 and overflowed silently into the next one), 64000 call sites (16000).
  Kernels must map the whole code area read-only and executable (NeOS `kernel/vm.p` does); seed rebuilt, fixpoint holds.

- **P-Type 1.2 (self-hosted `pc`): atomics and a user-mode target**, for NeOS SMP and ring-3 programs.
  - Atomics: `x = aload B I`, `astore B I V`, `x = aadd B I V`, `x = axchg B I V`, `x = acas B I EXPECT NEW`
    (8-byte words, sequentially consistent, bounds-checked, trap on a misaligned address), as in the reference language.
    They need no capability. Spinlocks and per-CPU counters in the NeOS kernel are built on them.
  - `target user` (first line of a program): writes a flat NeOS user image instead of a Linux ELF. 32-byte header
    (`NUSR`, version, code bytes, data bytes, code base `0x80_0000_0000`, data base `0x80_0010_0000`), entry at the
    code base + 32. `syscall NR a b c d e f` is `int 0x80` (same registers as Linux), `main` returning `x` is `exit(x)`,
    the stack check is rip-relative (the image lives above 4 GiB) and the limit is 56 KiB below the entry `rsp`.
  - `tests/test_kernel_smp.py`; the seed is rebuilt (fixpoint and the Python reference still agree).

- **aP-LM and aP-RX**: integer-only model runtimes in P-Type. `lib/lm.p` runs a Qwen2-architecture language model (BPE tokenizer, 4-bit weights, KV cache)
  under the self-hosted `pc`; `lib/rx.p` runs the NeOS Reflex Engine's JEPA-style model. Tools in `tools/aplm/`, tests in `tests/test_aplm.py`,
  documented in [docs/AP-LM.md](docs/AP-LM.md).
- **oP, Motion P-Type** (the thirteenth sister). Easing curves, springs and choreographies (`anim`, `track`, `play`) that compile to
  integer-only core P on `lib/op.p`. Retargeting a moving value is smooth and springs keep their velocity. `p op FILE` expands the
  sugar for the self-hosted compiler. See [docs/MOTION.md](docs/MOTION.md).
## 1.1.0 (2026-12-16)

The kernel release: what the self-hosted compiler `pc` needed so that NeOS's kernel, interrupts, memory manager,
scheduler, capabilities and IPC could all be written in P-Type (NeOS 0.2). Details in `selfhost/README.md`.

**Self-hosted compiler (`pc`, target bare)**
- **Interrupt functions.** `fn name isr !hw` and `fn name esr !hw` (the second for vectors where the CPU pushes an
  error code). The function saves every register, runs its body, restores them and returns with `iretq`;
  `ret` inside it does the same. `x = iframe` gives the address of the saved frame (r15..rax, error code, rip,
  cs, rflags, rsp, ss), so a scheduler can read and rewrite the interrupted context. Handlers cannot be called.
- **Descriptor tables and CPU state.** `lidt buf`, `lgdt buf`, `ltr sel`, `invlpg a`, `int3`, `int N`,
  `x = cr0|cr2|cr3|cr4`, `setcr0|setcr3|setcr4 v`, `x = rdmsr n`, `wrmsr n v`, `x = cpuid leaf reg`,
  `x = rflags`. All need `!hw`.
- **Memory above 4 GiB and raw frames.** `w = phys addr len` makes a bounds-checked buf over any address
  (page tables, frames above 4 GiB, interrupt frames); `x = addr buf` is the address of a buf; `x = fnaddr name`
  is a function's address (IDT gates, thread entry points); `x = dataend` is the end of the image's statics.
- **Boot information.** `x = mbinfo` and `x = mbmagic` give what the multiboot loader passed in ebx and eax.
- The function table holds 3000 functions (was 1000); signature slots unchanged.
- Four new error codes: 95 (an interrupt function takes no arguments and returns nothing), 96 (calling an interrupt
  function), 97 (`iframe` outside one), 98 (wrong arity for a hardware form).

**Seed and tests**
- `bootstrap/pc-x86_64` rebuilt; it is still a fixpoint and the Python reference running `pc.p` still reproduces it
  byte for byte. New suite `tests/test_kernel_hw.py` (boots `examples/bare/interrupts.p` in QEMU, checks the
  machine code patterns and ten rejections). 16 suites in `tests/run_all.sh`.

## 1.0.0 (2026-12-16)

The first numbered release of P-Type and its twelve sister languages.

**Language**
- **Compact P-Type.** Infix expressions (`x = a + b * c`), calls (`f(a, b)`), indexing (`s[i]`,
  `s.u32[i]`), typed buffer parameters (`t:buf64`), compound assignment (`+=` and friends),
  compact conditions (`if i * i u> n`, `while i < n`), one-line exits (`if i >= n break`), untyped
  parameters default to i64. Lowered by the preprocessor to the core form, so the verifier and
  every safety rule are unchanged. Old and new forms mix freely.
- The benchmark kernels in compact form are **33 % fewer tokens than C** and 12 % fewer characters
  (`tools/token_count.py`).
- `p version`.

**Sister languages** (from 0.9): tP, sP, xP, qP, dP, mP, nP, aP, cP, wP, uP, gP, each with its own
spectral colour. See [docs/FAMILY.md](docs/FAMILY.md).

**Compiler**
- Call-aware register split is now on by default; the accumulator rewrite assigns parameters
  directly; constant stores go straight to memory.
- New options, measured and left off: loop rotation, loop alignment, 32-byte branch padding.
- Geometric-mean gap to gcc -O2 on the six benchmark kernels: 1.44x in 0.9, **1.39x** now.

**Tests**: new `tests/test_compact.py` (860 randomised checks against an independent model of the
arithmetic). 15 suites in `tests/run_all.sh`.

## 0.9 (merged 2026-12-16)

The P-Type family: tP, sP, qP, xP syntax; mP, nP, aP, cP, wP, uP libraries; spectral marks;
accumulator recursion, fused loop exits, register sharing.

## Unreleased
- `lib/fx.p`: the FXA and FXB scratch buffers grow from 4 MiB to 9 MiB so a panel can cover a full 1920x1080 frame (needed by the NeOS shell, which blurs maximised windows). Golden frame unchanged.
