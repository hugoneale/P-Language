# pc: the P-Type compiler, written in P-Type

`pc.p` is a complete compiler for core P-Type, written in core P-Type. It reads a program on
standard input and writes a ready-to-run x86-64 Linux ELF executable on standard output.
It has no runtime, no libc and no linker: the output is one file of machine code that talks
to the kernel with `syscall` and nothing else.

```sh
bootstrap/pc-x86_64 < hello.p > hello && chmod +x hello && ./hello
selfhost/bootstrap.sh      # rebuild the compiler from its own source and check the fixpoint
```

## Trust chain

1. `bootstrap/pc-x86_64` (35 KB) is the seed. It is `pc.p` compiled by itself.
2. `pc-x86_64 < pc.p` gives back the same 35,340 bytes, so the seed and the source agree
   (stage1 == stage2 == stage3).
3. The seed is not an unexplained blob: the Python reference toolchain can run `pc.p` itself
   (`bin/p run selfhost/pc.p main --target x86_64 < selfhost/pc.p`) and produces the identical
   bytes. Two independent paths, one answer.
4. Once you have the seed, nothing else is needed: no C compiler, assembler or Python.
   The language depends only on itself and machine code.

`tests/test_selfhost.py` checks all of this, then compares programs compiled by the seed against
the reference VM: hand-written programs, a random fuzz (150 cases by default; 3,000 passed with
`FUZZ=3000`), 16 programs that must be rejected and 6 that must trap at run time.

## What it compiles

Core P-Type: `fn`/`endfn` with `i64` and `buf` parameters, `const`, `static`, assignment,
the integer ALU (`add sub mul div rem udiv urem and or xor shl shr sar rotl rotr rotl32 rotr32
bswap32 bswap64 popcnt`), `ld8/16/32/64`, `st8/16/32/64`, `len`, `slice`, `call`, `syscall`,
`if/else/end`, `loop`, `while`, `for` (with a constant step), `break`, `cont`, `assert`,
`trap`, `ret`, capabilities (`!os` and any other `!name`).

The safety rules are the same as the reference: every load, store and slice is bounds-checked,
division by zero traps, `MIN / -1` is defined, the stack has a hard limit, a function may only
call functions whose capabilities it holds, and `syscall` needs `!os`. A violation is a
compile error (`pc: error E line N`, exit 1) or a run-time trap (`ud2`, SIGILL), never
undefined behaviour.

## What it does not do yet (honest list)

- No preprocessor: `use`/`import`, `struct`, `enum`, `table`, macros and the other sugar
  still need the Python front end (`ppre.py`). Programs for `pc` are written in core P-Type.
- No floats, narrow types, threads, atomics, function pointers, vectors, regions or dP.
- x86-64 Linux only. The AArch64 and RISC-V backends are still Python.
- No optimiser. Every local lives in a stack slot, so code is simple and correct but slower
  than the optimising Python backend (fib(35): 0.11 s).
- Error messages are numbers plus a line, to keep the compiler small.

The plan to close these gaps is to port `ppre`, `popt` and the backends to P-Type one at a
time, each checked against the Python version with the same differential tests used here.
