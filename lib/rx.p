; aP-RX: the Reflex Engine's model runtime (design doc 2.3). A JEPA-style encoder reads a window of 8 telemetry ticks,
; a head reads the workload class from the latent, and the distance from the latent to the nearest of 16 learned
; centroids is the anomaly signal. Everything is fixed-point Q16, no floats. Weights: tools/reflex_train.py
; writes reflex_weights.p (fn rx_load, const RX_THR). The model only PROPOSES: rx_gate clamps and rate-limits every
; output, the kernel's Policy Gate has the final say, and an anomaly raises an alert level, it never kills anything.
const RX_E1 0
const RX_E2 2080
const RX_P1 2608
const RX_P2 3152
const RX_H 3680
const RX_C 3731
const RX_NC 16
static RXW 32768
static RXA 2048
static RXWIN 512
static RXOUT 128
; RXA word offsets: 0..63 input window, 64..95 hidden, 96..111 latent, 112..143 predictor hidden, 144..159 predicted latent, 160..162 class logits
const RA_H 64
const RA_Z 96
const RA_PH 112
const RA_PZ 144
const RA_L 160

fn rx_dense ioff:i64 nin:i64 ooff:i64 nout:i64 woff:i64 relu:i64
  a = static RXA
  w = static RXW
  bo = mul nin nout
  bo = add bo woff
  for o 0 nout
    s = 0
    for i 0 nin
      xi = add ioff i
      x = ld64 a xi
      wi = mul i nout
      wi = add wi o
      wi = add wi woff
      wv = ld64 w wi
      x = mul x wv
      s = add s x
    end
    s = sar s 16
    bi = add bo o
    b = ld64 w bi
    s = add s b
    if ne relu 0
      if lt s 0
        s = 0
      end
    end
    oi = add ooff o
    st64 a oi s
  end
endfn

fn rx_init
  w = static RXW
  call rx_load w
  call rx_reset
endfn

fn rx_reset
  win = static RXWIN
  out = static RXOUT
  for i 0 64
    st64 win i 0
  end
  for i 0 16
    st64 out i 0
  end
  st64 out 3 8
  st64 out 4 2
endfn

; run the encoder on the 64-word window currently in RXA[0..63]; leaves latent, class logits and predicted latent
fn rx_forward
  call rx_dense 0 64 RA_H 32 RX_E1 1
  call rx_dense RA_H 32 RA_Z 16 RX_E2 0
  call rx_dense RA_Z 16 RA_PH 32 RX_P1 1
  call rx_dense RA_PH 32 RA_PZ 16 RX_P2 0
  call rx_dense RA_Z 16 RA_L 3 RX_H 0
endfn

; squared distance (Q16) from the latent to the nearest centroid
fn rx_dist -> i64
  a = static RXA
  w = static RXW
  best = 0x7fffffffffffffff
  for c 0 RX_NC
    cb = mul c 16
    cb = add cb RX_C
    d = 0
    for i 0 16
      zi = add RA_Z i
      z = ld64 a zi
      ci = add cb i
      m = ld64 w ci
      z = sub z m
      z = mul z z
      z = sar z 16
      d = add d z
    end
    if lt d best
      best = d
    end
  end
  ret best
endfn

; push one telemetry tick (8 Q16 features in 0..1: cpu, runq, ctxsw, pagefault, iowait, mempress, syscall entropy, temp)
; into the window and update the proposals in RXOUT:
;   0 class (0 interactive, 1 batch, 2 idle)  1 anomaly alert level (0..2)  2 anomaly score (Q16)
;   3 time slice ms (2..20)  4 prefetch depth (0..8)  5 frequency governor (0 low, 1 balanced, 2 high)
fn rx_tick s:buf
  win = static RXWIN
  a = static RXA
  out = static RXOUT
  for i 0 56
    j = add i 8
    v = ld64 win j
    st64 win i v
  end
  for i 0 8
    v = ld64 s i
    j = add i 56
    st64 win j v
  end
  for i 0 64
    v = ld64 win i
    st64 a i v
  end
  call rx_forward
  best = 0
  bv = ld64 a RA_L
  for c 1 3
    ci = add RA_L c
    v = ld64 a ci
    if gt v bv
      bv = v
      best = c
    end
  end
  d = call rx_dist
  st64 out 0 best
  st64 out 2 d
  al = 0
  if gt d RX_THR
    al = 1
    t2 = shl RX_THR 1
    if gt d t2
      al = 2
    end
  end
  st64 out 1 al
  ; targets per class, then the gate: rate-limited and clamped
  tq = 8
  tp = 2
  gv = 1
  if eq best 0
    tq = 4
    tp = 2
    gv = 1
  end
  if eq best 1
    tq = 16
    tp = 6
    gv = 2
  end
  if eq best 2
    tq = 10
    tp = 0
    gv = 0
  end
  call rx_gate tq tp gv
endfn

fn rx_step cur:i64 tgt:i64 lim:i64 lo:i64 hi:i64 -> i64
  d = sub tgt cur
  if gt d lim
    d = lim
  end
  nl = sub 0 lim
  if lt d nl
    d = nl
  end
  v = add cur d
  if lt v lo
    v = lo
  end
  if gt v hi
    v = hi
  end
  ret v
endfn

fn rx_gate tq:i64 tp:i64 gv:i64
  out = static RXOUT
  q = ld64 out 3
  q = call rx_step q tq 2 2 20
  st64 out 3 q
  p = ld64 out 4
  p = call rx_step p tp 1 0 8
  st64 out 4 p
  st64 out 5 gv
endfn

fn rx_get k:i64 -> i64
  out = static RXOUT
  v = ld64 out k
  ret v
endfn

fn rx_dbg a:i64 -> i64
  x = static RXA
  v = ld64 x a
  ret v
endfn
