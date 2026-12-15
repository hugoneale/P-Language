; std.bitset: bits stored in the u64 words of a buffer. Indexes past the end trap.
fn set b:buf i:i64
  w = shr i 6
  o = and i 63
  x = ld64 b w
  m = shl 1 o
  x = or x m
  st64 b w x
endfn

fn clear b:buf i:i64
  w = shr i 6
  o = and i 63
  x = ld64 b w
  m = shl 1 o
  m = xor m -1
  x = and x m
  st64 b w x
endfn

fn test b:buf i:i64 -> i64
  w = shr i 6
  o = and i 63
  x = ld64 b w
  x = shr x o
  x = and x 1
  ret x
endfn

fn count b:buf -> i64
  n = len b
  n = shr n 3
  t = 0
  for i 0 n
    x = ld64 b i
    c = popcnt x
    t = add t c
  end
  ret t
endfn
