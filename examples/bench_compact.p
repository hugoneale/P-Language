; The benchmark kernels of bench3.p in compact P-Type: the same algorithms, the same machine code.
fn fill s:buf
  x = 88172645463325252
  for i 0 len(s)
    x = x * 6364136223846793005 + 1442695040888963407
    s[i] = x >> 56
  end
endfn

fn fnv s:buf h -> i64
  for i 0 len(s)
    h = (h ^ s[i]) * 0x100000001b3
  end
  ret h
endfn

fn fib n -> i64
  if n < 2
    ret n
  end
  ret fib(n - 1) + fib(n - 2)
endfn

fn sieve s:buf -> i64
  n = len s
  i = 2
  loop
    p = i * i
    if p u>= n break
    if s[i] == 0
      for j p n i
        s[j] = 1
      end
    end
    i += 1
  end
  c = 0
  for i 2 n
    if s[i] == 0
      c += 1
    end
  end
  ret c
endfn

fn fill64 a:buf64
  x = 88172645463325252
  for i 0 len(a)>>3
    x = x * 6364136223846793005 + 1442695040888963407
    a[i] = x >> 32
  end
endfn

; ctx words: [0..8) hash state, [8..72) message schedule, [72..136) round constants
fn sha256 ctx:buf32 data:buf32
  for blk 0 len(data)>>6
    for t 0 16
      ctx[t + 8] = bswap32(data[blk * 16 + t])
    end
    for t 16 64
      x = ctx[t - 7]
      s0 = rotr32(x, 7) ^ rotr32(x, 18) ^ x >> 3
      x = ctx[t + 6]
      s1 = rotr32(x, 17) ^ rotr32(x, 19) ^ x >> 10
      ctx[t + 8] = s0 + s1 + ctx[t - 8] + ctx[t + 1]
    end
    a = ctx[0]
    b = ctx[1]
    c = ctx[2]
    d = ctx[3]
    e = ctx[4]
    f = ctx[5]
    g = ctx[6]
    h = ctx[7]
    for t 0 64
      x = (rotr32(e, 6) ^ rotr32(e, 11) ^ rotr32(e, 25)) + (e & f ^ ~e & g & 0xffffffff) + h + ctx[t + 72] + ctx[t + 8]
      y = (rotr32(a, 2) ^ rotr32(a, 13) ^ rotr32(a, 22)) + (a & b ^ a & c ^ b & c)
      h = g
      g = f
      f = e
      e = d + x & 0xffffffff
      d = c
      c = b
      b = a
      a = x + y & 0xffffffff
    end
    ctx[0] += a
    ctx[1] += b
    ctx[2] += c
    ctx[3] += d
    ctx[4] += e
    ctx[5] += f
    ctx[6] += g
    ctx[7] += h
  end
endfn

fn qsort a:buf64 lo hi     ; Hoare partition: recurse on the smaller side, loop on the larger
  while lo < hi
    p = a[lo + hi >> 1]
    i = lo
    j = hi
    while i <= j
      while a[i] u< p
        i += 1
      end
      while a[j] u> p
        j -= 1
      end
      if i <= j
        x = a[i]
        a[i] = a[j]
        a[j] = x
        i += 1
        j -= 1
      end
    end
    if j - lo < hi - i
      qsort(a, lo, j)
      lo = i
    else
      qsort(a, i, hi)
      hi = j
    end
  end
endfn

fn matmul m:buf64 n            ; m holds A, B, C back to back, each n*n u64
  nn = n * n
  for i 0 n
    ri = i * n
    for j 0 n
      s = 0
      for k 0 n
        s += m[ri + k] * m[k * n + j + nn]
      end
      m[ri + j + 2 * nn] = s
    end
  end
endfn

; ---- below this line: security probes, not benchmark kernels
fn get s:buf i -> i64
  ret s[i]
endfn

fn rec n -> i64
  ret rec(n + 1) + 1
endfn
