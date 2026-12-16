; cP (Compute P-Type): dense numeric kernels over i32 arrays in Q16.16, written so the optimiser
; keeps them in registers. Everything here builds with the self-hosted compiler. Bulk element-wise
; work can use the SIMD forms (vadd32, vsub32) in the Python back ends; parallel
; work splits a range across threads with spawn/join (needs !thread, see examples/p7.p).

; sum of a[i]*b[i] for i in [0, n), Q16.16
fn cp_dot a:buf b:buf n:i64 -> i64
  s = 0
  for i 0 n
    x = ld32 a i
    x = shl x 32
    x = sar x 32
    y = ld32 b i
    y = shl y 32
    y = sar y 32
    x = mul x y
    s = add s x
  end
  s = sar s 16
  ret s
endfn

; y[i] += k * x[i] (k in Q16.16)
fn cp_axpy y:buf x:buf k:i64 n:i64
  for i 0 n
    v = ld32 x i
    v = shl v 32
    v = sar v 32
    v = mul v k
    v = sar v 16
    w = ld32 y i
    w = shl w 32
    w = sar w 32
    w = add w v
    st32 y i w
  end
endfn

; inclusive prefix sum in place; returns the total
fn cp_scan a:buf n:i64 -> i64
  s = 0
  for i 0 n
    v = ld32 a i
    v = shl v 32
    v = sar v 32
    s = add s v
    st32 a i s
  end
  ret s
endfn

; c = a + b over every 32-bit lane of c (the vadd32 bulk form does this in SIMD with the Python back ends)
fn cp_add c:buf a:buf b:buf
  n = len c
  n = shr n 2
  for i 0 n
    x = ld32 a i
    y = ld32 b i
    x = add x y
    st32 c i x
  end
endfn

; 1-D three-tap stencil: out[i] = (in[i-1] + 2 in[i] + in[i+1]) / 4, edges copied
fn cp_smooth o:buf a:buf n:i64
  if lt n 2
    ret
  end
  v = ld32 a 0
  v = shl v 32
  v = sar v 32
  st32 o 0 v
  m = sub n 1
  v = ld32 a m
  v = shl v 32
  v = sar v 32
  st32 o m v
  for i 1 m
    j = sub i 1
    k = add i 1
    p = ld32 a j
    p = shl p 32
    p = sar p 32
    q = ld32 a i
    q = shl q 32
    q = sar q 32
    r = ld32 a k
    r = shl r 32
    r = sar r 32
    q = shl q 1
    p = add p q
    p = add p r
    p = sar p 2
    st32 o i p
  end
endfn
