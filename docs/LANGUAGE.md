# P 4 language reference

## Program structure
A module is a list of top-level items in any order: `const`, `import`, `fn ... endfn`. `;` starts a comment. Commas count as spaces.

```p
const LIMIT 100
import log.print buf -> i64 !io.log

fn main_task n:i64 -> i64 !io.log
  r = min n LIMIT
  ret r
endfn
```

| Item | Syntax | Notes |
|---|---|---|
| constant | `const NAME value` | integer literal or earlier const; replaced textually in later lines |
| import | `import mod.name TYPES -> RET !cap` | host function; TYPES are `i64` or `buf`; RET is `i64` or `void` |
| function | `fn name p:i64 q:buf -> i64 !cap !cap2` | up to 6 parameter slots (a buf takes 2); `-> i64` or no return; endfn closes |

## Types
- `i64`: 64-bit integer, wraps mod 2^64. Signedness is in the operation (`lt` vs `ult`, `div` vs `udiv`, `shr` vs `sar`), not in the type.
- `buf`: a pointer and a length in bytes. Created only by parameters and `slice`. Never copied, never turned into an integer.
Names are inferred from the first assignment. A name keeps its type for its whole scope.

## Operands
An operand is a name or an integer literal: `42`, `-7`, `0xff`. Large literals work (`0xcbf29ce484222325`).

## Statements

### Values
| Statement | Meaning |
|---|---|
| `x = 5`, `x = y` | set |
| `x = OP a b` | binary op |
| `x = OP a` | unary op (`bswap32 bswap64 popcnt`) |
| `x = min a b` `max` `umin` `umax` | smaller or larger, signed or unsigned |
| `x = abs a` | absolute value (wraps for the most negative number) |
| `x = sel cc a b p q` | `p` if `a cc b` else `q` |

Binary ops: `add sub mul and or xor shl shr sar rotl rotr rotl32 rotr32 div rem udiv urem`.
- Shifts and rotates mask the count (to 6 bits, or 5 for the 32-bit rotates). `shr` is logical, `sar` arithmetic.
- `rotl32`/`rotr32` use the low 32 bits and return a 32-bit result. `bswap32` likewise.
- `div`/`rem` are signed and truncate toward zero; `udiv`/`urem` unsigned. Dividing by zero traps. The most negative number divided by -1 gives itself (rem 0), it does not fault.
- `popcnt` counts set bits of all 64.

### Memory (always bounds-checked)
| Statement | Meaning |
|---|---|
| `v = ld8 s i`, `ld16`, `ld32`, `ld64` | little-endian load, zero-extended. `i` counts elements |
| `v = ld8s s i`, `ld16s`, `ld32s` | sign-extended |
| `st8 s i v`, `st16`, `st32`, `st64` | store low bits of `v` |
| `n = len s` | length in bytes |
| `w = slice s off n` | view of `n` bytes at byte offset `off`; traps unless `off <= len` and `n <= len - off` |

An access traps unless `i < len / element size`. Constant indexes are checked once against the length.

### Control flow
| Statement | Meaning |
|---|---|
| `if cc a b` / `else` / `end` | conditional. `cc`: `eq ne lt le gt ge ult ule ugt uge` |
| `loop` / `end` | repeat until `break` |
| `for i LO HI [STEP]` / `end` | `i = LO`; repeat while `i <u HI`; `i += STEP` (default 1). `HI` is re-read each pass; `cont` is not allowed inside |
| `while cc a b` / `end` | repeat while the condition holds |
| `break`, `cont` | leave or restart the innermost `loop`/`while` (`break` also works in `for`) |
| `ret [x]` | return. An `i64` function must end with `ret` or `trap` as its last top-level statement |
| `assert cc a b` | trap if false |
| `trap` | trap |

### Calls
`r = call f a b`, `call f a b` (result ignored). Direct calls only. Pass bufs by name. Recursion is allowed; depth is limited by a stack check that traps.
`call @mod.name args` calls an import. The caller must declare every capability the callee needs.

## Scoping
A name first assigned inside a block (`if`, `else`, `loop`, `for`, `while`) ends at that block's `end`. The parser frees its slot for reuse. There are at most 24 live values per function, and every `buf` must be among the first 10.

## Traps
Out-of-bounds access, bad slice, divide by zero, `assert`, `trap`, and stack exhaustion stop the task: the VM raises `PTrap`, native x86-64 executes `ud2` (SIGILL), AArch64 `brk` (SIGTRAP). The kernel decides what happens to the task.

## Capabilities
`!name` on a function or import. A call is legal only if the callee's capabilities are a subset of the caller's. A loader grants a set (`verify(mod, grant)`); a module needing more is refused as a whole. Pure functions (no `!`) cannot reach the host.

## Binary form (PTH1)
`encode(mod)` / `decode(bytes)`. Instructions are 1-4 bytes; blocks have no jump offsets; calls name function indices. `decode` plus `verify` accept hostile input: anything else raises `PError`.

## What P does not have (yet)
Floating point, globals, a heap, function pointers, structs (use buf layouts), strings (use buf), threads, atomics, generics. Sixth-slot and larger parameter lists: pass a buf holding the data.

---
# Part 2: everything added in P 5

## Floating point (f64)
There is still only one scalar type. An `f64` is the 64-bit pattern of an IEEE double kept in an `i64` slot, so floats need no new type, no new calling convention and no new verifier rules. Float literals (`2.5`, `1e-3`, `3.0f`) assemble to those bits.

| op | meaning |
|---|---|
| `fadd fsub fmul fdiv` | `x = fadd a b` |
| `fsqrt` | `x = fsqrt a` |
| `itof` | signed integer to f64 |
| `ftoi` | f64 to integer, truncating; **traps** on NaN or when the value is outside the i64 range (and for exactly -2^63) |
| `feq flt fle` | produce 1 or 0; any comparison with NaN is 0 |

Guarantees (tested bit for bit on the VM, x86-64 and AArch64): results follow IEEE 754 round-to-nearest; division by zero gives an infinity or NaN, never a trap; **every NaN produced by an operation is the canonical quiet NaN `0x7FF8000000000000`**, so a program computes identical bits on every target. There is no fused multiply-add and no fast-math, by design.

```p
fn scale_round x:i64 -> i64        ; round(x * 2.5) as an integer
  f = itof x
  g = fmul f 2.5
  g = fadd g 0.5
  r = ftoi g
  ret r
endfn
;; expect scale_round 4 => 10
;; expect scale_round 5 => 13
```
Convention used by dP: a function whose name ends in `_f64` takes and returns f64 values when called from dP.

## struct: named byte offsets
```p
struct Packet magic:4 kind:1 len:2 id:8 end    ; natural alignment, like C
```
defines constants `Packet.magic`=0, `Packet.kind`=4, `Packet.len`=6, `Packet.id`=8, `Packet.size`=16 and `Packet.align`=8. Access with `get` and `put`; BASE is the byte offset of the record and **must be a multiple of the record alignment** (checked: a misaligned base traps).

```p
struct Pt x:8 y:8 end
fn move_x b:buf base:i64 dx:i64 -> i64
  x = get b Pt.x base
  x = add x dx
  put b Pt.x base x
  y = get b Pt.y base
  r = add x y
  ret r
endfn
```
`get`/`put` expand into an alignment assert, an index computation and one bounds-checked load or store. Fields are 1, 2, 4 or 8 bytes. There are no pointers: a "reference to a struct" is a buffer plus an offset.

## enum
`enum Color red green blue end` defines `Color.red`=0, `Color.green`=1, `Color.blue`=2 and `Color.count`=3.

## switch
```p
enum Color red green blue end
fn name_len c:i64 -> i64
  r = 0
  switch c
  case Color.red
    r = 3
  case Color.green
    r = 5
  default
    r = 4
  endswitch
  ret r
endfn
;; expect name_len 1 => 5
;; expect name_len 2 => 4
```
Every case is a comparison chain; there is no fall-through.

## table and bytes: constant data
```p
table SQUARES 0 1 4 9 16 25 36 49
bytes GREETING "hello"
```
`table` defines `fn SQUARES i:i64 -> i64`; an out-of-range index **traps**. `bytes` does the same per byte and adds the constant `GREETING.len`. Tables compile to a balanced comparison tree (log2 n branches). That is honest and fast enough for small data; for big data pass a `buf` in instead. Real read-only data sections are on the roadmap.

## Modules: use
```text
use std.hash            ; from the bundled standard library
use acme.codec as codec ; a package installed with ppm
fn go s:buf -> i64
  h = call hash.fnv1a s
  ret h
endfn
```
`use a.b` looks in `p_modules/a/b.p`, then `./a/b.p`, then `std/`. A single name `use util` finds `./util.p` or `p_modules/util/lib.p`. Names in a module are reached as `alias.name`, constants as `alias.NAME`; names starting with `_` are private and refused from outside. Functions that are never reached from your own code are **tree-shaken** out of the build.

## design blocks
`design ... enddesign` embeds dP (the design language) in a `.p` file. See `dP.md`. The block is not part of the P program; `p dp file.p` renders it, and the block can call the P functions in the same file.

## Inlining
`p build`/`p run` inline small straight-line integer functions (up to 14 instructions, no loops, no buffers) into their callers automatically. You never write `inline`.

## Part 3: macros, error codes, checked arithmetic, dispatch (P6)

**Macros** are textual, hygienic where it matters. `macro NAME params...` / `endmacro` defines, `expand NAME args...` uses. Parameters are replaced by the argument names; any `$word` that is not a parameter becomes a fresh local per expansion, so two expansions never collide. Macros may expand other macros (limit 20000 expansions). Errors inside an expansion point at the `expand` line.

```p
macro clampmax x hi
  if gt $x hi
    $x = hi
  end
endmacro
fn cap100 a:i64 -> i64
  v = a
  expand clampmax v 100
  ret v
endfn
;; expect cap100 7 => 7
;; expect cap100 900 => 100
```

**Error codes with `try`.** The convention (used by `std.vec`, `std.hashmap`, `std.ring`, `std.arena`): a function that can fail returns a negative errno such as `-28` (ENOSPC) or `-22` (EINVAL). `x = try call f a b` calls and returns early with the same negative code; plain `try call f a` does it without keeping the value.

```p
const EINVAL -22
fn step a:i64 -> i64
  if lt a 0
    ret EINVAL
  end
  r = add a 1
  ret r
endfn
fn twice a:i64 -> i64
  x = try call step a
  y = try call step x
  ret y
endfn
;; expect twice 5 => 7
;; expect twice -3 => -22
```

**Checked arithmetic** traps on overflow instead of wrapping: `x = uadd_chk a b`, `usub_chk`, `umul_chk`, `sadd_chk`, `ssub_chk`.

**dispatch** is a safe replacement for function pointers: `dispatch NAME PARAMS -> i64 : f1 f2 f3` makes `fn NAME sel:i64 PARAMS` that calls the `sel`-th function and traps if `sel` is out of range. The set of targets is fixed at compile time, so the verifier still sees every call.

```p
fn inc a:i64 -> i64
  r = add a 1
  ret r
endfn
fn dbl a:i64 -> i64
  r = mul a 2
  ret r
endfn
dispatch ops a:i64 -> i64 : inc dbl
;; expect ops 1 10 => 20
```

**dassert** is `assert` in `dev` and `test` modes and disappears in `release` (`--mode release`). Use `assert` for contracts that must hold in production, `dassert` for expensive checks. **pragma report LEVEL** sets the default error-report level for the file (see ERRORS.md).

## Limits that remain (by design or not yet)
No pointers, no heap, no globals, no function pointers, no varargs, no unions, no goto, no 128-bit or 32-bit scalar types, no SIMD, no threads. Strings are `buf`s. Memory is passed in, not allocated. These are what keep the verifier small enough to trust; `EVOLVING.md` says how each would be added.
