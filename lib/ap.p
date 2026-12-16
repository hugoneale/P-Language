; aP (AI P-Type): fixed-point tensors with checked shapes, for inference that runs anywhere,
; including the boot path where there is no FPU state yet.
; A tensor is an i64 buf: [0] rows, [1] cols, then rows*cols values in Q16.16 (1.0 = 65536).
; Every operation asserts its shapes: a mismatched matmul traps instead of reading the wrong memory.
const AP_ONE 65536

fn ap_shape t:buf r:i64 c:i64
  n = mul r c
  n = add n 2
  m = len t
  m = shr m 3
  assert le n m
  st64 t 0 r
  st64 t 1 c
endfn

fn ap_get t:buf i:i64 j:i64 -> i64
  r = ld64 t 0
  c = ld64 t 1
  assert ult i r
  assert ult j c
  k = mul i c
  k = add k j
  k = add k 2
  v = ld64 t k
  ret v
endfn

fn ap_set t:buf i:i64 j:i64 v:i64
  r = ld64 t 0
  c = ld64 t 1
  assert ult i r
  assert ult j c
  k = mul i c
  k = add k j
  k = add k 2
  st64 t k v
endfn

; out = a x b, shapes (r x k) (k x c) -> (r x c); traps if the inner sizes differ
fn ap_matmul a:buf b:buf out:buf
  r = ld64 a 0
  k = ld64 a 1
  k2 = ld64 b 0
  c = ld64 b 1
  assert eq k k2
  call ap_shape out r c
  for i 0 r
    for j 0 c
      s = 0
      ai = mul i k
      ai = add ai 2
      bj = add j 2
      for t 0 k
        x = ld64 a ai
        y = ld64 b bj
        x = mul x y
        x = sar x 16
        s = add s x
        ai = add ai 1
        bj = add bj c
      end
      o = mul i c
      o = add o j
      o = add o 2
      st64 out o s
    end
  end
endfn

; add a (1 x c) bias row to every row of t
fn ap_bias t:buf b:buf
  r = ld64 t 0
  c = ld64 t 1
  br = ld64 b 0
  bc = ld64 b 1
  assert eq br 1
  assert eq bc c
  n = mul r c
  for i 0 n
    j = urem i c
    j = add j 2
    y = ld64 b j
    k = add i 2
    x = ld64 t k
    x = add x y
    st64 t k x
  end
endfn

fn ap_relu t:buf
  r = ld64 t 0
  c = ld64 t 1
  n = mul r c
  n = add n 2
  for i 2 n
    x = ld64 t i
    if lt x 0
      st64 t i 0
    end
  end
endfn

; index of the largest value in row i
fn ap_argmax t:buf i:i64 -> i64
  r = ld64 t 0
  c = ld64 t 1
  assert ult i r
  k = mul i c
  k = add k 2
  best = 0
  bv = ld64 t k
  for j 1 c
    q = add k j
    v = ld64 t q
    if gt v bv
      bv = v
      best = j
    end
  end
  ret best
endfn
