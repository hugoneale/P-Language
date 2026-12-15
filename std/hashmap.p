; std.hashmap: open-addressing map from i64 keys to i64 values over a buffer.
; Layout: word 0 = slot count (power of two), word 1 = entries, then 3 words per slot: state(0 empty,1 used), key, value.
; No deletion (tombstones are a known gap, see docs/GAP-ANALYSIS.md). Needs at least 8 words of buffer.
fn init m:buf
  w = len m
  w = shr w 3
  w = sub w 2
  w = udiv w 3
  assert gt w 0
  c = 1
  loop
    d = shl c 1
    if ugt d w
      break
    end
    c = d
  end
  st64 m 0 c
  st64 m 1 0
  n = mul c 3
  for i 0 n
    j = add i 2
    st64 m j 0
  end
endfn

fn slot_of m:buf k:i64 -> i64
  c = ld64 m 0
  h = mul k 0x9E3779B97F4A7C15
  h = shr h 32
  mask = sub c 1
  s = and h mask
  loop
    b = mul s 3
    b = add b 2
    st = ld64 m b
    if eq st 0
      ret b
    end
    kk = add b 1
    y = ld64 m kk
    if eq y k
      ret b
    end
    s = add s 1
    s = and s mask
  end
  trap
endfn

; 0 on success, -28 (ENOSPC) when more than 3/4 full
fn put m:buf k:i64 v:i64 -> i64
  b = call slot_of m k
  st = ld64 m b
  if eq st 0
    n = ld64 m 1
    c = ld64 m 0
    lim = mul c 3
    lim = shr lim 2
    if uge n lim
      ret -28
    end
    n = add n 1
    st64 m 1 n
    st64 m b 1
  end
  kk = add b 1
  vv = add b 2
  st64 m kk k
  st64 m vv v
  ret 0
endfn

fn has m:buf k:i64 -> i64
  b = call slot_of m k
  st = ld64 m b
  ret st
endfn

; value for k, or 0 when absent (use has to tell the difference)
fn get m:buf k:i64 -> i64
  b = call slot_of m k
  st = ld64 m b
  if eq st 0
    ret 0
  end
  vv = add b 2
  v = ld64 m vv
  ret v
endfn

fn count m:buf -> i64
  n = ld64 m 1
  ret n
endfn
