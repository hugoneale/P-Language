# P-Type AI playbook: recipes, patterns and mistakes

Every `p` block in this file is compiled and verified by `python3 tests/test_docs.py`; lines starting `;; expect` are executed.

## 1. The shape of a P-Type function
Declare outputs and accumulators first, loop second, return last. Keep one idea per line.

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
;; expect sum_u8 s:abc => 294
```

## 2. Element size: indexes count elements
`ld32 s i` reads bytes `4*i .. 4*i+3`. The number of u32 elements is `len s` shifted right by 2.

```p
fn sum_u32 s:buf -> i64
  n = len s
  n = shr n 2
  t = 0
  for i 0 n
    v = ld32 s i
    t = add t v
  end
  ret t
endfn
```

## 3. Searching and early exit
```p
fn find_byte s:buf target:i64 -> i64     ; index of first match, or -1
  n = len s
  r = -1
  for i 0 n
    c = ld8 s i
    if eq c target
      r = i
      break
    end
  end
  ret r
endfn
;; expect find_byte s:hello 108 => 2
;; expect find_byte s:hello 120 => -1
```
Assign `r` before the loop (a value created inside a block is gone after `end`).

## 4. Writing output
P-Type has no allocation. The caller passes the output buffer.

```p
fn to_upper src:buf dst:buf -> i64       ; returns bytes written
  n = len src
  m = len dst
  n = umin n m
  for i 0 n
    c = ld8 src i
    if uge c 97
      if ule c 122
        c = sub c 32
      end
    end
    st8 dst i c
  end
  ret n
endfn
```

## 5. Parsing: a decimal number
```p
fn parse_u s:buf -> i64                  ; digits only; returns -1 on a bad character
  n = len s
  v = 0
  for i 0 n
    c = ld8 s i
    d = sub c 48
    if ugt d 9
      ret -1
    end
    v = mul v 10
    v = add v d
  end
  ret v
endfn
;; expect parse_u s:12345 => 12345
;; expect parse_u s:12a45 => -1
```

## 6. Bit tricks and constants
```p
const MASK32 0xffffffff

fn mix x:i64 -> i64
  a = rotl32 x 13
  b = bswap32 x
  a = xor a b
  a = and a MASK32
  p = popcnt a
  a = add a p
  ret a
endfn
```

## 7. Branch-free selection
```p
fn clamp x:i64 lo:i64 hi:i64 -> i64
  y = max x lo
  y = min y hi
  ret y
endfn
;; expect clamp 15 0 10 => 10
;; expect clamp -4 0 10 => 0
;; expect clamp 7 0 10 => 7

fn sign x:i64 -> i64
  r = sel gt x 0 1 0
  q = sel lt x 0 -1 0
  r = add r q
  ret r
endfn
;; expect sign -9 => -1
;; expect sign 0 => 0
;; expect sign 12 => 1
```

## 8. Calls and recursion
Calls are direct and cheap. Recursion depth is limited by a stack check that traps instead of crashing.

```p
fn gcd a:i64 b:i64 -> i64
  loop
    if eq b 0
      break
    end
    t = urem a b
    a = b
    b = t
  end
  ret a
endfn
;; expect gcd 1071 462 => 21

fn fact n:i64 -> i64
  if le n 1
    ret 1
  end
  m = sub n 1
  r = call fact m
  r = mul r n
  ret r
endfn
;; expect fact 10 => 3628800
```

## 9. Sub-buffers: split without copying
```p
fn checksum_halves s:buf -> i64
  n = len s
  h = shr n 1
  a = slice s 0 h
  rest = sub n h
  b = slice s h rest
  x = call sum_u8 a
  y = call sum_u8 b
  x = xor x y
  ret x
endfn

fn sum_u8 s:buf -> i64
  t = 0
  n = len s
  for i 0 n
    c = ld8 s i
    t = add t c
  end
  ret t
endfn
;; expect checksum_halves s:abcdef => 9
```

## 10. Capabilities: only what you declare
```p
import log.print buf -> i64 !io.log

fn say msg:buf -> i64 !io.log
  r = call @log.print msg
  ret r
endfn

fn size msg:buf -> i64                   ; no !cap, cannot reach the host
  n = len msg
  ret n
endfn
```

## 11. Performance rules of thumb
1. Keep loop bounds in a variable made from `len` (`n = len s`, `n = shr n 3`). `for i 0 n` then runs with no bounds checks.
2. Prefer `ld64`/`ld32` over four `ld8` when you can: fewer instructions.
3. Use `shl`/`shr` with constants. `mul x 8` becomes a shift automatically.
4. Keep hot loops under about 10 live values; beyond 10 the extra values live on the stack.
5. Hoist `mul`/`add` address arithmetic out of inner loops yourself (the compiler does not yet).
6. Small leaf helpers are not inlined yet; avoid calling a helper per byte in a hot loop.

## 12. Common mistakes
| You wrote | Verifier says | Fix |
|---|---|---|
| value created in an `if` and used after `end` | `unknown value` | assign it before the `if` |
| `x = add s 1` where `s` is a buf | `'s' is a buf, an integer is needed here` | `n = len s` or `ld8 s i` |
| `t = s` | `copying a buf is not allowed` | `t = slice s 0 n` |
| non-void fn without final `ret` | `must end with ret or trap` | end the function with `ret x` |
| `cont` inside `for` | `cont is not allowed inside for` | use `while` or `loop` |
| a function calls `@log.print` with no `!io.log` | `needs capability` | add `!io.log` to the fn |
| 25+ names live at once | `too many live values` | reuse names, end blocks earlier |
| `ld32 s i` with i as a byte offset | traps at run time (index too large) | index is in elements: `shr` the byte offset by 2 |
