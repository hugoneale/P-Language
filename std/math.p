; std.math: integer math
fn gcd a:i64 b:i64 -> i64
  while ne b 0
    t = urem a b
    a = b
    b = t
  end
  ret a
endfn

; floor(sqrt(n)) for unsigned n
fn isqrt n:i64 -> i64
  if ult n 2
    ret n
  end
  lo = 1
  hi = 4294967296
  loop
    if uge lo hi
      break
    end
    mid = add lo hi
    mid = add mid 1
    mid = shr mid 1
    q = udiv n mid
    if ult q mid
      hi = sub mid 1
    else
      lo = mid
    end
  end
  ret lo
endfn

; (b ** e) mod m ; m must be nonzero and below 2^32 so products cannot overflow
fn powmod b:i64 e:i64 m:i64 -> i64
  r = 1
  b = urem b m
  while ne e 0
    bit = and e 1
    if eq bit 1
      r = mul r b
      r = urem r m
    end
    b = mul b b
    b = urem b m
    e = shr e 1
  end
  r = urem r m
  ret r
endfn

; floor(log2(n)), n > 0 (traps for 0)
fn ilog2 n:i64 -> i64
  assert ne n 0
  r = 0
  while ugt n 1
    n = shr n 1
    r = add r 1
  end
  ret r
endfn

fn clamp x:i64 lo:i64 hi:i64 -> i64
  r = max x lo
  r = min r hi
  ret r
endfn

; f64 helpers
fn fabs x:i64 -> i64
  r = and x 0x7fffffffffffffff
  ret r
endfn
