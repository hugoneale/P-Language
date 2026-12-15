; Pith v1 example module: pure compute, no capabilities needed.

fn fib n:i64 -> i64
  a = 0
  b = 1
  loop
    if eq n 0
      break
    end
    t = add a b
    a = b
    b = t
    n = sub n 1
  end
  ret a
endfn

fn fact n:i64 -> i64            ; recursive: calls are direct and cheap
  if le n 1
    ret 1
  end
  m = sub n 1
  r = call fact m
  r = mul r n
  ret r
endfn

fn sum64 s:buf -> i64           ; sum of u64 elements, every load bounds-checked
  n = len s
  n = udiv n 8
  t = 0
  i = 0
  loop
    if uge i n
      break
    end
    v = ld64 s i
    t = add t v
    i = add i 1
  end
  ret t
endfn

fn fnv1a s:buf -> i64           ; FNV-1a hash over bytes
  h = 0xcbf29ce484222325
  n = len s
  i = 0
  loop
    if uge i n
      break
    end
    c = ld8 s i
    h = xor h c
    h = mul h 0x100000001b3
    i = add i 1
  end
  ret h
endfn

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

fn sum_sub s:buf off:i64 n:i64 -> i64   ; sums bytes of a sub-buffer; slice traps if out of range
  w = slice s off n
  t = 0
  i = 0
  loop
    if uge i n
      break
    end
    v = ld8 w i
    t = add t v
    i = add i 1
  end
  ret t
endfn

fn fill s:buf v:i64             ; memset
  n = len s
  i = 0
  loop
    if uge i n
      break
    end
    st8 s i v
    i = add i 1
  end
endfn

fn sdiv a:i64 b:i64 -> i64
  r = div a b
  ret r
endfn

fn srem a:i64 b:i64 -> i64
  r = rem a b
  ret r
endfn

fn sar_mix a:i64 k:i64 -> i64
  x = sar a k
  y = shl a k
  z = shr a k
  x = xor x y
  x = xor x z
  ret x
endfn

fn oob s:buf -> i64
  v = ld8 s 100
  ret v
endfn

fn forever n:i64 -> i64         ; unbounded recursion must trap, not crash
  r = call forever n
  ret r
endfn

fn calls_in_loop n:i64 -> i64   ; values live across calls inside a loop must survive them
  t = 0
  i = 0
  loop
    if ge i n
      break
    end
    f = call fib i
    t = add t f
    i = add i 1
  end
  ret t
endfn

fn tricky s:buf -> i64          ; the loop check is invalidated by i = add i 100; the load must still trap
  n = len s
  i = 0
  loop
    if uge i n
      break
    end
    i = add i 100
    v = ld8 s i
  end
  ret 0
endfn

fn tricky2 s:buf -> i64         ; slicing the buf after the check must also invalidate it
  n = len s
  i = 0
  loop
    if uge i n
      break
    end
    s = slice s 0 1
    v = ld8 s 0
    w = ld8 s i
    i = add i 1
  end
  ret 0
endfn
