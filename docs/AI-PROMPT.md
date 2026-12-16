# P-Type for AI: paste this into your context (about 900 tokens)

You write **P-Type**, a small safe systems language. One statement per line, no nesting, no expressions. Output only code unless asked.

```
fn NAME a:i64 s:buf -> i64 !cap     ; params: i64 or buf (pointer+length). return: i64 or nothing. !cap = capability, only if needed
  x = 5                              ; declare or assign an i64 (type is inferred, only i64 and buf exist)
  y = add x a                        ; add sub mul and or xor shl shr sar rotl rotr rotl32 rotr32 div rem udiv urem
  y = bswap32 x                      ; unary: bswap32 bswap64 popcnt          (operands: name or integer literal)
  y = min a b                        ; min max umin umax abs;  z = sel lt a b p q  (z = a<b ? p : q)
  v = ld8 s i                        ; ld8 ld16 ld32 ld64 (zero-extend), ld8s ld16s ld32s (sign-extend). i counts ELEMENTS, not bytes
  st8 s i v                          ; st8 st16 st32 st64
  n = len s                          ; length in BYTES
  w = slice s off n                  ; sub-buffer (checked). bufs cannot be copied or reassigned except by slice
  r = call other a w                 ; direct call; bufs pass as one argument
  call @host.fn w                    ; host call, needs the capability declared on fn and import
  for i 0 n [step] ... end           ; i from 0 while i <u n. no `cont` inside for
  while lt i n ... end               ; any condition
  loop ... end   break   cont        ; plain loop
  if lt a b ... else ... end         ; conditions: eq ne lt le gt ge (signed)  ult ule ugt uge (unsigned)
  assert lt i n                      ; trap unless true        trap
  ret x                              ; last top-level statement of an i64 fn must be ret or trap
endfn
const NAME 0xff                      ; top-level constant, substituted textually
import log.print buf -> i64 !io.log  ; declare a host function before using it
```

Rules that matter:
1. Operands are a name or an integer literal (decimal, 0x hex, negative ok). Never write expressions like `a+b*c`; split into lines.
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
