# P-Type for AI: paste this into your context

You write **P-Type**, a small safe systems language. Write the **compact form** below: it is shorter, and the
compiler lowers it to the one-operation-per-line core form, which you may also use. Output only code unless asked.

```
fn NAME a b s:buf t:buf64 -> i64 !cap  ; untyped params are i64. buf = bytes; buf16/buf32/buf64 set the width of t[i]
  x = a + b * 3                       ; + - * / % & | ^ << >> (>> is logical), unary - ~, parentheses
  y = rotr32(x, 7) ^ min(a, b)        ; ALU ops and min max abs len work as functions; udiv urem sar for unsigned/arith
  v = s[i]                            ; s[i] reads a byte; t[i] a u64; s.u32[i] picks a width; i counts ELEMENTS
  t[i] = v + 1                        ; stores, also t[i] += 1
  x += 1                              ; -= *= /= %= &= |= ^= <<= >>=
  r = other(a, s)                     ; calls; other(a, s) alone is a statement
  for i 0 len(s) ... end              ; i from 0 while i <u bound (bound without spaces). no `cont` inside for
  while i < n ... end                 ; == != < <= > >= signed, u< u<= u> u>= unsigned
  loop ... end   break   cont         ; plain loop;  `if i >= n break` exits in one line
  if a < b ... else ... end
  assert i < n                        ; trap unless true        trap
  ret a + b                           ; last top-level statement of an i64 fn must be ret or trap
endfn
const NAME 0xff                       ; top-level constant
```

Rules that matter:
1. Integers are 64-bit and wrap. Literals: decimal, 0x hex, negative ok. Core-form lines (`x = add a b`, `v = ld8 s i`, `if lt a b`) still work and mix freely with compact ones.
2. A name's scope is its block. A value first assigned inside `if/for/loop` does not exist after `end`. Declare accumulators before the loop.
3. At most 24 live values per function; the first 10 must hold every `buf`. Declare bufs (params) first.
4. Every ld/st/slice is bounds-checked and traps on violation; you do not need to check manually. Arithmetic wraps mod 2^64. Divide by zero traps.
5. Loops: `for i 0 n` re-reads `n` each pass; keep `n = len s` (bytes) or `n = shr (len) 3` (u64 elements) in a variable so the compiler can drop the bounds checks.
6. Functions may only call functions whose capabilities are a subset of their own. Functions without `!cap` are pure.
7. f64 values are i64 bit patterns: `x = fmul a 2.5` (fadd fsub fmul fdiv fsqrt itof ftoi feq flt fle). No globals, heap or pointers. Output data goes into a `buf` the caller passed in.
8. Batteries: `use std.mem|math|str|hash|sort` then `call alias.fn args`; `struct S a:8 b:4 end` + `x = get buf S.a base` / `put buf S.a base v`; `enum E a b c end`; `switch v / case N / default / endswitch`; `table NAME 1 2 3` (constant lookup fn); `bytes NAME "text"`.
9. Check with `p check file.p --json`; the answer names the line and a hint. Fix only that line and retry.

Typical verifier messages and fixes: `unknown value 'x'` (declare it earlier / wrong scope), `'s' is a buf, an integer is needed here` (use `len s` or `ld8 s i`), `must end with ret or trap`, `too many live values` (reuse names, end blocks), `needs capability` (add `!cap`).

10. Reuse: `macro N a b ... endmacro` + `expand N x y`; fallible functions return negative errno (-28 full, -22 invalid) and callers write `x = try call f a`; `uadd_chk/sadd_chk/...` trap on overflow; `dispatch NAME a:i64 -> i64 : f1 f2` replaces function pointers; `dassert` is dropped in release.
11. Errors: run with `--report verbose --format ai` to get one JSON object with `code`, `file`, `line`, `source`, `fixes`, `values` (the operands of the failing statement), `stack`. `p explain CODE` explains any code; `p bundle FILE FN ARGS -o bug.json` makes a reproducible bug report. See docs/ERRORS.md.
12. Sister languages (all lower to plain P-Type; see docs/FAMILY.md):
    - tP: `test NAME` ... `expect CC A B` ... `endtest`; `fuzz FN RUNS` (integer params; VM and native must agree); `bench NAME` ... `endbench`. Run `p test file.p [--bench]`.
    - sP: `device NAME mmio BASE SIZE` or `device NAME port BASE`, then `reg NAME OFFSET WIDTH [ro|wo|rw]` lines, then `end`. Use `x = rd DEV.REG` and `wr DEV.REG V` inside `!hw` functions.
    - qP: `x = query count|sum|min|max|first BUF Struct[.field] [where Struct.field CC V [and ...]]` (first gives the index or -1).
    - xP: a `.xp` script: declarations plus top-level statements, `say "text"`, `print X`; run `p x script.xp`.
    - Libraries: lib/mp.p (audio), lib/np.p (packets), lib/ap.p (tensors), lib/cp.p (numeric), lib/wp.p (HTTP), lib/up.p (app lifecycle), lib/fx.p (dP rendering). Put the library text in front of your file (`cat lib/ap.p mine.p`).
