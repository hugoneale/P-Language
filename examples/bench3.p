; Pith 3 benchmark module: the original kernels plus real-world ones (SHA-256, quicksort, matrix multiply).
; Written with for/while sugar, as an AI would write it.

fn fill s:buf
  x = 88172645463325252
  n = len s
  for i 0 n
    x = mul x 6364136223846793005
    x = add x 1442695040888963407
    b = shr x 56
    st8 s i b
  end
endfn

fn fnv s:buf h:i64 -> i64
  n = len s
  for i 0 n
    c = ld8 s i
    h = xor h c
    h = mul h 0x100000001b3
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
      for j p n i
        st8 s j 1
      end
    end
    i = add i 1
  end
  c = 0
  for i 2 n
    v = ld8 s i
    if eq v 0
      c = add c 1
    end
  end
  ret c
endfn

fn fill64 a:buf
  x = 88172645463325252
  n = len a
  n = shr n 3
  for i 0 n
    x = mul x 6364136223846793005
    x = add x 1442695040888963407
    v = shr x 32
    st64 a i v
  end
endfn

; ctx words: [0..8) hash state, [8..72) message schedule, [72..136) round constants
fn sha256 ctx:buf data:buf
  nb = len data
  nb = shr nb 6
  for blk 0 nb
    wb = shl blk 4
    for t 0 16
      ix = add wb t
      x = ld32 data ix
      x = bswap32 x
      j = add t 8
      st32 ctx j x
    end
    for t 16 64
      j = add t 8
      u = sub j 15
      x = ld32 ctx u
      s0 = rotr32 x 7
      y = rotr32 x 18
      s0 = xor s0 y
      y = shr x 3
      s0 = xor s0 y
      u = sub j 2
      x = ld32 ctx u
      s1 = rotr32 x 17
      y = rotr32 x 19
      s1 = xor s1 y
      y = shr x 10
      s1 = xor s1 y
      u = sub j 16
      x = ld32 ctx u
      s0 = add s0 x
      u = sub j 7
      x = ld32 ctx u
      s0 = add s0 x
      s0 = add s0 s1
      st32 ctx j s0
    end
    a = ld32 ctx 0
    b = ld32 ctx 1
    c = ld32 ctx 2
    d = ld32 ctx 3
    e = ld32 ctx 4
    f = ld32 ctx 5
    g = ld32 ctx 6
    h = ld32 ctx 7
    for t 0 64
      x = rotr32 e 6
      y = rotr32 e 11
      x = xor x y
      y = rotr32 e 25
      x = xor x y
      y = and e f
      z = xor e 0xffffffff
      z = and z g
      y = xor y z
      x = add x y
      x = add x h
      z = add t 72
      y = ld32 ctx z
      x = add x y
      z = add t 8
      y = ld32 ctx z
      x = add x y
      y = rotr32 a 2
      z = rotr32 a 13
      y = xor y z
      z = rotr32 a 22
      y = xor y z
      z = and a b
      k = and a c
      z = xor z k
      k = and b c
      z = xor z k
      y = add y z
      h = g
      g = f
      f = e
      e = add d x
      e = and e 0xffffffff
      d = c
      c = b
      b = a
      a = add x y
      a = and a 0xffffffff
    end
    x = ld32 ctx 0
    x = add x a
    st32 ctx 0 x
    x = ld32 ctx 1
    x = add x b
    st32 ctx 1 x
    x = ld32 ctx 2
    x = add x c
    st32 ctx 2 x
    x = ld32 ctx 3
    x = add x d
    st32 ctx 3 x
    x = ld32 ctx 4
    x = add x e
    st32 ctx 4 x
    x = ld32 ctx 5
    x = add x f
    st32 ctx 5 x
    x = ld32 ctx 6
    x = add x g
    st32 ctx 6 x
    x = ld32 ctx 7
    x = add x h
    st32 ctx 7 x
  end
endfn

fn qsort a:buf lo:i64 hi:i64     ; Hoare partition: recurse on the smaller side, loop on the larger
  loop
    if ge lo hi
      break
    end
    m = add lo hi
    m = shr m 1
    p = ld64 a m
    i = lo
    j = hi
    loop
      if gt i j
        break
      end
      loop
        v = ld64 a i
        if uge v p
          break
        end
        i = add i 1
      end
      loop
        v = ld64 a j
        if ule v p
          break
        end
        j = sub j 1
      end
      if le i j
        x = ld64 a i
        y = ld64 a j
        st64 a i y
        st64 a j x
        i = add i 1
        j = sub j 1
      end
    end
    l1 = sub j lo
    l2 = sub hi i
    if lt l1 l2
      call qsort a lo j
      lo = i
    else
      call qsort a i hi
      hi = j
    end
  end
endfn

fn matmul m:buf n:i64            ; m holds A, B, C back to back, each n*n u64
  nn = mul n n
  nn2 = shl nn 1
  for i 0 n
    ri = mul i n
    for j 0 n
      s = 0
      for k 0 n
        ia = add ri k
        va = ld64 m ia
        ib = mul k n
        ib = add ib j
        ib = add ib nn
        vb = ld64 m ib
        t = mul va vb
        s = add s t
      end
      ic = add ri j
      ic = add ic nn2
      st64 m ic s
    end
  end
endfn

; ---- below this line: security probes, not benchmark kernels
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
