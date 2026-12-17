# P-Type 4 internals

## Layers
1. `pcore.py`: parser (with sugar expansion), IR, verifier, PTH1 encode/decode, reference VM.
2. `popt.py`: IR optimiser (simplify, propagate, dead-code removal).
3. `px86.py`: x86-64 backend: analysis (liveness for call saves, bounds-check elision), register allocator, code generation.
4. `pa64.py`: AArch64 backend.
5. `compiler/ptune.py`: self-tuner. `tests/stress.py`: hyper stress harness.

## IR
Flat list of tuples per function over numbered slots; blocks are `loop`, `if`, `else`, `end`. No jumps, no labels. Operands are `('r', slot)` or `('i', value)`.

## Verifier (the trust boundary)
Tracks the type of every slot through a scope stack; checks operands, buf placement, call arity and types, capability subsets, loop context, final `ret`. Any internal inconsistency in hostile input is turned into a rejection, never an exception. The stress harness checks that all 11,000+ mutated binaries per run decode to a valid program or a `PError`.

## Optimiser
`simplify`: constant folding, `mul` by 2^k to `shl`, `udiv`/`urem` by 2^k to `shr`/`and`, identities. `prop`: constant and copy propagation inside straight-line regions (cleared at every block boundary). `dce`: removes unread `set`/`alu`/`len` (never loads, divides or calls, since they can trap). Output is re-verified and compared to the original by the stress harness.

## x86-64 backend
- Registers: params in rdi, rsi, rdx, rcx, r8, r9; result rax. rax and r15 scratch.
- Allocation: weight = uses x base^(loop depth) (base 10 by default, tunable). Bufs and params get registers first; the rest by weight. Remaining slots live in the frame and are staged through r13/r14 per instruction, with a small cache so repeated use of a spilled value does not reload it.
- Calls: arguments are moved with a parallel-move resolver; only values still needed after the call are saved.
- Bounds checks: `idx <u len>>k` (or `(idx+1)*w <= len` for constants). Removed when the backend proves them by loop shape (`if uge i n / break` with `n` an alias of `len s >> k`), never from information in the binary.
- Traps: one `ud2` per function. Functions that call get a stack-limit check.

## AArch64 backend
25 registers, so all 24 slots live in registers (no spilling). `x16/x17` scratch. Division checks for zero explicitly (the hardware returns 0). `brk #0` traps. Host calls not implemented yet.

## Self-tuner (what is real here)
Each function has a "genome" of seven compiler settings: three optimiser passes, bounds-check elision, register-weight base (4, 10, 50) and register preference. A genetic search (population 8, 4 generations, elitism, crossover, mutation) compiles candidates, rejects any that give a different answer from the default, times the rest, and re-measures the winner against the default (interleaved, best of 7).

Measured result on the benchmark kernels: SHA-256 improved 22-26% (register weight base 4 beats 10 because the hot loop has 13 hot values and 6 free registers, so flatter weights spill the right ones); fnv, sieve, quicksort, matrix multiply and fib were within +-1.6%, which is noise. The winner for SHA-256 is stored in `compiler/profiles.json` and used by `p build`.

### On "information blocks" and DNA
- **DNA-style genome, selection, crossover and mutation**: implemented as above; helps one function in six. Verdict: useful as an automatic way to find allocator settings, small otherwise.
- **String-theory information blocks**: no testable mapping to code generation exists, so nothing is implemented under that name. The nearest real idea (hold the compiler's decisions as a compact, replayable genome) is what `tuned.json` is.
- Earlier experiments (`../genome/GENOME.md`, `../../thrum/THRUM.md`): codon dictionaries shrink storage by about 40%, ECC repairs bit rot, waves do not help.

## Stress harness
`tests/stress.py N` runs four sections for N seconds each: A random token soup into the parser (hundreds of thousands of inputs, only `PError` allowed); B byte-level mutation of real binaries (decode/verify must reject cleanly, valid mutants must run in the VM, and agree with native code in a forked child); C optimiser vs original on random programs (VM and native); D verified random mutants run natively and may only die with a clean trap. It found six parser crashes and an unchecked index in the verifier on its first run; both are fixed.

## AArch64 bare-metal target (`--target aarch64-bare`)

`python3 bin/p build kernel.p -o kernel.img --target aarch64-bare` writes a flat image that QEMU's `virt` machine (and
any loader following the Linux arm64 boot protocol) starts with `-kernel`. `compiler/pa64bare.py` generates the image
header, a boot stub (EL2 to EL1 if needed, FP/SIMD on, stack, VBAR_EL1, zeroed statics, device-tree address saved), the
16 exception vectors and a common exception path, then places the code from `pa64.py`, the statics and a 64 KiB stack.
There is no assembler or linker. A `.map` file lists every function address (a panic's `pc` and `x30` resolve there).
The self-hosted `pc` is x86-64 only, so this target lives in the Python toolchain; moving it into `pc` is the follow-up.

Hardware forms (kind `hw`, all need `!hw`, accepted only by this target; there is no portable encoding):

| form | meaning |
|---|---|
| `x = mrs NAME`, `msr NAME v` | system register by name (`sctlr_el1`, `vbar_el1`, `ttbr0_el1`, `tcr_el1`, `mair_el1`, `esr_el1`, `far_el1`, `elr_el1`, `daif`, `currentel`, `cntfrq_el0`, `cntvct_el0`, `cntv_*`, `mpidr_el1`, ... see `SYSREGS` in `pcore.py`) or raw `sOP0_OP1_cN_cM_OP2` |
| `w = phys addr len` | bounds-checked buf over any address (page tables, frames, the exception frame) |
| `x = addr b`, `x = fnaddr f` | address of a buf, absolute address of a function |
| `x = dataend`, `x = codeend`, `x = bootarg` | end of statics + boot stack, end of code (page aligned), the x0 the loader passed (device tree) |
| `isb`, `dsb`, `tlbi`, `iciall`, `dcflush a`, `svc`, `wfe`, `sev` | barriers, TLB / I-cache maintenance, supervisor call |
| `x = semihost op arg` | ARM semihosting call (`hlt #0xf000`); `SYS_EXIT_EXTENDED` gives QEMU an exit status |

`cli`, `sti`, `hlt` map to `daifset/daifclr #2` and `wfi`. `mmio NAME BASE SIZE` regions keep their physical base.
Exceptions: define `fn exc_handler frame:i64 kind:i64 -> i64 !hw`. `frame` points at 36 saved words (x0-x30, ELR, SPSR,
ESR, FAR, SP_EL0) on the current stack, `kind` is the vector (4 sync, 5 IRQ at the current EL); the returned frame
address is the one restored before `eret`, so returning another thread's frame is a context switch. Atomics use LSE
(ARMv8.1), so run QEMU with `-cpu max`. See `examples/bare/hello_a64.p` and `tests/test_a64_bare.py`.
