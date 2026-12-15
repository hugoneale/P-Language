fn fill s:buf
  x = 88172645463325252
  n = len s
  i = 0
  loop
    if uge i n
      break
    end
    x = mul x 6364136223846793005
    x = add x 1442695040888963407
    b = shr x 56
    st8 s i b
    i = add i 1
  end
endfn

fn fnv s:buf h:i64 -> i64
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

fn fib n:i64 -> i64
  if lt n 2
    ret n
  end
  a = sub n 1
  x = call fib a
  b = sub n 2
  y = call fib b
  x = add x y
  ret x
endfn

fn sieve s:buf -> i64
  n = len s
  i = 2
  loop
    p = mul i i
    if uge p n
      break
    end
    v = ld8 s i
    if eq v 0
      j = p
      loop
        if uge j n
          break
        end
        st8 s j 1
        j = add j i
      end
    end
    i = add i 1
  end
  c = 0
  i = 2
  loop
    if uge i n
      break
    end
    v = ld8 s i
    if eq v 0
      c = add c 1
    end
    i = add i 1
  end
  ret c
endfn

fn get s:buf i:i64 -> i64
  v = ld8 s i
  ret v
endfn

fn rec n:i64 -> i64
  a = add n 1
  r = call rec a
  r = add r n
  ret r
endfn
