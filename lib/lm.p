; aP-LM: integer-only transformer inference for P-Type (Qwen2 architecture, 4-bit weights).
; Part of the aP (AI) sister. No floating point, no heap: it runs under the self-hosted pc, in a kernel, with the
; model mapped as one big static region.  Weights come from tools/mkmodel.py (NEM1 files).
;
; Usage (the host provides `static MODEL <bytes>` holding the whole NEM1 file):
;   call lm_init                  ; 1 if the header is valid
;   call lm_reset                 ; new conversation
;   n = call lm_chat_prompt n_user_bytes   ; user text is in TXT (lm_text), returns tokens now in the context
;   t = call lm_step tok          ; feed one token, returns the greedy next token
;   call lm_tok_bytes t out:buf   ; bytes of a token
; Numbers: activations are Q20 (1.0 = 2^20) in i64 words, the KV cache is Q16 in i32, rope tables Q15.
; Weights are 4-bit blocks of 32 with an i16 multiplier and a per-tensor shift (see tools/mkmodel.py).
const LM_CTX 512
const LM_DIMX 2048
const LM_FFNX 9216
const LM_KVX 512
const LM_LAYX 32
const LM_VOCX 152064
const LM_TXTX 4096
; header word indexes
const H_NL 2
const H_DIM 3
const H_FFN 4
const H_NH 5
const H_NKV 6
const H_HD 7
const H_VOC 8
const H_CTX 9
const H_EPS 10
const H_EOS 11
const H_IMS 12
const H_IME 13
const H_TOKOFF 14
const H_TOKB 15
const H_MERG 16
const H_MERGN 17
const H_BYTEM 18
const H_ROPE 19
const H_EMB 20
const H_EMBSW 21
const H_FNORM 22
const H_LAY 23
const H_LSTR 24
const H_NLID 27

static LM_X 16384
static LM_XB 16384
static LM_T 16384
static LM_Q 16384
static LM_K 4096
static LM_V 4096
static LM_O 16384
static LM_HB 73728
static LM_HB2 73728
static LM_ATT 4096
static LM_LOG 1216512
static LM_AQ 73728
static LM_AS 9216
static LM_ASUM 9216
static LM_KC 33554432
static LM_VC 33554432
static LM_ST 64
static LM_TXT 4096
static LM_IDS 8192
static LM_TMP 2048

; ---------------------------------------------------------------- small helpers
fn lm_hdr i:i64 -> i64
  m = static MODEL
  v = ld32 m i
  ret v
endfn

fn lm_sx16 v:i64 -> i64
  v = shl v 48
  v = sar v 48
  ret v
endfn

fn lm_sx32 v:i64 -> i64
  v = shl v 32
  v = sar v 32
  ret v
endfn

; round(v / 2^s) for s >= 0, v << -s for s < 0
fn lm_rsh v:i64 s:i64 -> i64
  if gt s 0
    h = sub s 1
    h = shl 1 h
    v = add v h
    v = sar v s
    ret v
  end
  if lt s 0
    s = sub 0 s
    v = shl v s
  end
  ret v
endfn

fn lm_isqrt n:i64 -> i64
  r = 0
  b = 0x4000000000000000
  while ugt b n
    b = shr b 2
  end
  while ne b 0
    t = add r b
    if uge n t
      n = sub n t
      r = shr r 1
      r = add r b
    else
      r = shr r 1
    end
    b = shr b 2
  end
  ret r
endfn

; exp(-x) for x >= 0 in Q16, result Q15
fn lm_expn x:i64 -> i64
  y = mul x 94548
  y = shr y 16
  ip = shr y 16
  if ge ip 16
    ret 0
  end
  f = and y 65535
  t = mul f 45426
  t = shr t 16
  p = 65536
  k = 6
  while ge k 1
    q = mul t p
    q = shr q 16
    q = div q k
    p = sub 65536 q
    k = sub k 1
  end
  p = shr p 1
  p = shr p ip
  ret p
endfn

; x * sigmoid(x), Q20 -> Q20
fn lm_silu x:i64 -> i64
  ax = x
  if lt x 0
    ax = sub 0 x
  end
  lim = shl 16 20
  if gt ax lim
    ax = lim
  end
  ax = shr ax 4
  e = call lm_expn ax
  d = add 32768 e
  s = 0
  if ge x 0
    s = shl 1 30
    s = div s d
  else
    s = shl e 15
    s = div s d
  end
  r = mul x s
  r = sar r 15
  ret r
endfn

; ---------------------------------------------------------------- activation quantiser
; src: n Q20 words -> LM_AQ (int8 values in words), LM_AS (group scale, Q20 per int8 step), LM_ASUM (sum of group)
fn lm_quant src:buf n:i64
  a = static LM_AQ
  sc = static LM_AS
  su = static LM_ASUM
  ng = shr n 5
  for g 0 ng
    base = shl g 5
    mx = 0
    for j 0 32
      i = add base j
      v = ld64 src i
      if lt v 0
        v = sub 0 v
      end
      if gt v mx
        mx = v
      end
    end
    s = add mx 126
    s = div s 127
    if eq s 0
      s = 1
    end
    st64 sc g s
    tot = 0
    s2 = shl s 1
    for j 0 32
      i = add base j
      v = ld64 src i
      v2 = shl v 1
      if ge v 0
        v2 = add v2 s
      else
        v2 = sub v2 s
      end
      q = div v2 s2
      if gt q 127
        q = 127
      end
      if lt q -127
        q = -127
      end
      st64 a i q
      tot = add tot q
    end
    st64 su g tot
  end
endfn

; ---------------------------------------------------------------- matrix-vector products
; out[r] = row r of the Q4 tensor at byte offset tn, rows x cols, times the quantised input
fn lm_mv4 out:buf tn:i64 rows:i64 cols:i64 sw:i64
  m = static MODEL
  a = static LM_AQ
  sc = static LM_AS
  su = static LM_ASUM
  nb = shr cols 5
  mb = mul rows nb
  mb = shl mb 4
  mb = add mb tn
  sh = sub sw 12
  for r 0 rows
    sum = 0
    rb = mul r nb
    for b 0 nb
      nbi = add rb b
      na = shl nbi 4
      na = add na tn
      wi = shr na 3
      w0 = ld64 m wi
      wi = add wi 1
      w1 = ld64 m wi
      ab = shl b 5
      acc = 0
      for k 0 8
        s8 = shl k 3
        lo = shr w0 s8
        lo = and lo 15
        s4 = add s8 4
        hi = shr w0 s4
        hi = and hi 15
        i0 = add ab k
        q0 = ld64 a i0
        i1 = add i0 16
        q1 = ld64 a i1
        lo = mul lo q0
        hi = mul hi q1
        acc = add acc lo
        acc = add acc hi
        lo = shr w1 s8
        lo = and lo 15
        hi = shr w1 s4
        hi = and hi 15
        i0 = add i0 8
        q0 = ld64 a i0
        i1 = add i0 16
        q1 = ld64 a i1
        lo = mul lo q0
        hi = mul hi q1
        acc = add acc lo
        acc = add acc hi
      end
      sq = ld64 su b
      sq = shl sq 3
      acc = sub acc sq
      ma = shl nbi 1
      ma = add ma mb
      ma = shr ma 1
      wm = ld16 m ma
      wm = shl wm 48
      wm = sar wm 48
      p = mul acc wm
      p = sar p 4
      bs = ld64 sc b
      p = mul p bs
      p = sar p 8
      sum = add sum p
    end
    v = call lm_rsh sum sh
    st64 out r v
  end
endfn

; same for the Q8 tensor (the tied embedding / output head)
fn lm_mv8 out:buf tn:i64 rows:i64 cols:i64 sw:i64
  m = static MODEL
  a = static LM_AQ
  sc = static LM_AS
  nb = shr cols 5
  mb = mul rows nb
  mb = shl mb 5
  mb = add mb tn
  sh = sub sw 18
  for r 0 rows
    sum = 0
    rb = mul r nb
    for b 0 nb
      nbi = add rb b
      na = shl nbi 5
      na = add na tn
      wi = shr na 3
      ab = shl b 5
      acc = 0
      for j 0 4
        w = ld64 m wi
        wi = add wi 1
        for k 0 8
          s8 = shl k 3
          x = sub 56 s8
          x = shl w x
          x = sar x 56
          i = add ab k
          q = ld64 a i
          x = mul x q
          acc = add acc x
        end
        ab = add ab 8
      end
      ma = shl nbi 1
      ma = add ma mb
      ma = shr ma 1
      wm = ld16 m ma
      wm = shl wm 48
      wm = sar wm 48
      p = mul acc wm
      p = sar p 10
      bs = ld64 sc b
      p = mul p bs
      p = sar p 8
      sum = add sum p
    end
    v = call lm_rsh sum sh
    st64 out r v
  end
endfn

; ---------------------------------------------------------------- layers
; embedding of token t into dst (Q20)
fn lm_embed t:i64 dst:buf
  m = static MODEL
  dim = call lm_hdr H_DIM
  voc = call lm_hdr H_VOC
  eo = call lm_hdr H_EMB
  sw = call lm_hdr H_EMBSW
  nb = shr dim 5
  mb = mul voc dim
  mb = add mb eo
  for b 0 nb
    nbi = mul t nb
    nbi = add nbi b
    ma = shl nbi 1
    ma = add ma mb
    ma = shr ma 1
    wm = ld16 m ma
    wm = shl wm 48
    wm = sar wm 48
    na = shl nbi 5
    na = add na eo
    for j 0 32
      ai = add na j
      q = ld8 m ai
      q = shl q 56
      q = sar q 56
      v = mul q wm
      v = shl v 20
      v = call lm_rsh v sw
      i = shl b 5
      i = add i j
      st64 dst i v
    end
  end
endfn

; dst = src / rms(src) * weight (Q16 i32 at byte offset wn)
fn lm_rms src:buf dst:buf wn:i64
  m = static MODEL
  dim = call lm_hdr H_DIM
  ss = 0
  for i 0 dim
    x = ld64 src i
    x = sar x 6
    x = mul x x
    ss = add ss x
  end
  ms = div ss dim
  ep = call lm_hdr H_EPS
  ep = shl ep 4
  ms = add ms ep
  r = call lm_isqrt ms
  if eq r 0
    r = 1
  end
  wb = shr wn 2
  for i 0 dim
    x = ld64 src i
    gi = add wb i
    g = ld32 m gi
    g = shl g 32
    g = sar g 32
    y = mul x g
    y = sar y 16
    y = shl y 14
    y = div y r
    st64 dst i y
  end
endfn

; add a Q20 i32 bias vector at byte offset bn to v (n entries)
fn lm_addbias v:buf bn:i64 n:i64
  m = static MODEL
  bb = shr bn 2
  for i 0 n
    bi = add bb i
    b = ld32 m bi
    b = shl b 32
    b = sar b 32
    x = ld64 v i
    x = add x b
    st64 v i x
  end
endfn

; rotary embedding of nh heads of v at position pos (rotate halves, as Qwen2)
fn lm_rope v:buf nh:i64 pos:i64
  m = static MODEL
  hd = call lm_hdr H_HD
  ro = call lm_hdr H_ROPE
  half = shr hd 1
  ro = shr ro 2
  pb = mul pos half
  pb = add pb ro
  for h 0 nh
    hb = mul h hd
    for i 0 half
      ti = add pb i
      w = ld32 m ti
      c = and w 65535
      c = shl c 48
      c = sar c 48
      s = shr w 16
      s = shl s 48
      s = sar s 48
      i0 = add hb i
      i1 = add i0 half
      a = ld64 v i0
      b = ld64 v i1
      x = mul a c
      y = mul b s
      x = sub x y
      x = sar x 15
      y = mul b c
      z = mul a s
      y = add y z
      y = sar y 15
      st64 v i0 x
      st64 v i1 y
    end
  end
endfn

; one attention block for layer li at position pos: reads LM_Q, LM_K, LM_V, writes LM_O
fn lm_attn li:i64 pos:i64
  q = static LM_Q
  kk = static LM_K
  vv = static LM_V
  o = static LM_O
  att = static LM_ATT
  kc = static LM_KC
  vc = static LM_VC
  nh = call lm_hdr H_NH
  nkv = call lm_hdr H_NKV
  hd = call lm_hdr H_HD
  kvd = mul nkv hd
  lb = mul li LM_CTX
  lb = mul lb kvd
  pb = mul pos kvd
  pb = add pb lb
  for i 0 kvd
    x = ld64 kk i
    x = sar x 4
    ci = add pb i
    st32 kc ci x
    x = ld64 vv i
    x = sar x 4
    st32 vc ci x
  end
  isr = shl 1 32
  isr = div isr hd
  isr = call lm_isqrt isr
  grp = div nh nkv
  np = add pos 1
  for h 0 nh
    kvh = div h grp
    qb = mul h hd
    ko = mul kvh hd
    mx = -9223372036854775807
    for t 0 np
      cb = mul t kvd
      cb = add cb lb
      cb = add cb ko
      s = 0
      for d 0 hd
        qi = add qb d
        a = ld64 q qi
        a = sar a 6
        ci = add cb d
        b = ld32 kc ci
        b = shl b 32
        b = sar b 32
        b = sar b 2
        a = mul a b
        s = add s a
      end
      s = mul s isr
      s = sar s 28
      st64 att t s
      if gt s mx
        mx = s
      end
    end
    tot = 0
    for t 0 np
      s = ld64 att t
      s = sub mx s
      e = call lm_expn s
      st64 att t e
      tot = add tot e
    end
    for d 0 hd
      acc = 0
      for t 0 np
        e = ld64 att t
        w = shl e 15
        w = div w tot
        cb = mul t kvd
        cb = add cb lb
        cb = add cb ko
        cb = add cb d
        b = ld32 vc cb
        b = shl b 32
        b = sar b 32
        w = mul w b
        acc = add acc w
      end
      acc = sar acc 11
      oi = add qb d
      st64 o oi acc
    end
  end
endfn

; one token through all layers; leaves the final hidden state in LM_X
fn lm_layers pos:i64
  x = static LM_X
  xb = static LM_XB
  tt = static LM_T
  q = static LM_Q
  kk = static LM_K
  vv = static LM_V
  o = static LM_O
  hb = static LM_HB
  hb2 = static LM_HB2
  dim = call lm_hdr H_DIM
  ffn = call lm_hdr H_FFN
  nh = call lm_hdr H_NH
  nkv = call lm_hdr H_NKV
  hd = call lm_hdr H_HD
  nl = call lm_hdr H_NL
  dbg = static LM_ST
  dn = ld64 dbg 3
  if gt dn 0
    nl = dn
  end
  if lt dn 0
    nl = 0
  end
  lo = call lm_hdr H_LAY
  ls = call lm_hdr H_LSTR
  qd = mul nh hd
  kvd = mul nkv hd
  m = static MODEL
  for li 0 nl
    base = mul li ls
    base = add base lo
    bi = shr base 2
    ni = add bi 0
    o0 = ld32 m ni
    o0 = add o0 base
    call lm_rms x xb o0
    call lm_quant xb dim
    ni = add bi 1
    t = ld32 m ni
    t = add t base
    sw = add bi 16
    sw = ld32 m sw
    call lm_mv4 q t qd dim sw
    ni = add bi 2
    t = ld32 m ni
    t = add t base
    call lm_addbias q t qd
    ni = add bi 3
    t = ld32 m ni
    t = add t base
    sw = add bi 17
    sw = ld32 m sw
    call lm_mv4 kk t kvd dim sw
    ni = add bi 4
    t = ld32 m ni
    t = add t base
    call lm_addbias kk t kvd
    ni = add bi 5
    t = ld32 m ni
    t = add t base
    sw = add bi 18
    sw = ld32 m sw
    call lm_mv4 vv t kvd dim sw
    ni = add bi 6
    t = ld32 m ni
    t = add t base
    call lm_addbias vv t kvd
    call lm_rope q nh pos
    call lm_rope kk nkv pos
    call lm_attn li pos
    call lm_quant o qd
    ni = add bi 7
    t = ld32 m ni
    t = add t base
    sw = add bi 19
    sw = ld32 m sw
    call lm_mv4 tt t dim qd sw
    for i 0 dim
      a = ld64 x i
      b = ld64 tt i
      a = add a b
      st64 x i a
    end
    ni = add bi 8
    o0 = ld32 m ni
    o0 = add o0 base
    call lm_rms x xb o0
    call lm_quant xb dim
    ni = add bi 9
    t = ld32 m ni
    t = add t base
    sw = add bi 20
    sw = ld32 m sw
    call lm_mv4 hb t ffn dim sw
    ni = add bi 10
    t = ld32 m ni
    t = add t base
    sw = add bi 21
    sw = ld32 m sw
    call lm_mv4 hb2 t ffn dim sw
    for i 0 ffn
      g = ld64 hb i
      g = call lm_silu g
      u = ld64 hb2 i
      g = sar g 4
      u = sar u 4
      g = mul g u
      g = sar g 12
      st64 hb i g
    end
    call lm_quant hb ffn
    ni = add bi 11
    t = ld32 m ni
    t = add t base
    sw = add bi 22
    sw = ld32 m sw
    call lm_mv4 tt t dim ffn sw
    for i 0 dim
      a = ld64 x i
      b = ld64 tt i
      a = add a b
      st64 x i a
    end
  end
endfn

; ---------------------------------------------------------------- conversation state
; LM_ST words: 0 position, 1 context token count
fn lm_init -> i64
  m = static MODEL
  mg = call lm_hdr 0
  if ne mg 0x314d454e
    ret 0
  end
  dim = call lm_hdr H_DIM
  ffn = call lm_hdr H_FFN
  nl = call lm_hdr H_NL
  if gt dim LM_DIMX
    ret 0
  end
  if gt ffn LM_FFNX
    ret 0
  end
  if gt nl LM_LAYX
    ret 0
  end
  v = call lm_hdr H_VOC
  if gt v LM_VOCX
    ret 0
  end
  call lm_reset
  ret 1
endfn

fn lm_reset
  st = static LM_ST
  st64 st 0 0
  st64 st 1 0
endfn

; debug: run only the first n layers (0 = all); read X back
fn lm_dbg_layers n:i64
  st = static LM_ST
  st64 st 3 n
endfn

fn lm_dbg_x i:i64 -> i64
  x = static LM_X
  v = ld64 x i
  ret v
endfn

fn lm_dbg_log i:i64 -> i64
  x = static LM_LOG
  v = ld64 x i
  ret v
endfn

fn lm_pos -> i64
  st = static LM_ST
  p = ld64 st 0
  ret p
endfn

; feed token t at the next position; returns the greedy next token when want = 1 (else 0)
fn lm_feed t:i64 want:i64 -> i64
  st = static LM_ST
  x = static LM_X
  xb = static LM_XB
  lg = static LM_LOG
  pos = ld64 st 0
  assert lt pos LM_CTX
  cx = call lm_hdr H_CTX
  assert lt pos cx
  call lm_embed t x
  call lm_layers pos
  pos = add pos 1
  st64 st 0 pos
  if eq want 0
    ret 0
  end
  fn0 = call lm_hdr H_FNORM
  call lm_rms x xb fn0
  dim = call lm_hdr H_DIM
  voc = call lm_hdr H_VOC
  call lm_quant xb dim
  eo = call lm_hdr H_EMB
  sw = call lm_hdr H_EMBSW
  call lm_mv8 lg eo voc dim sw
  best = 0
  bv = ld64 lg 0
  for i 1 voc
    v = ld64 lg i
    if gt v bv
      bv = v
      best = i
    end
  end
  ret best
endfn

; ---------------------------------------------------------------- tokenizer
; text is in LM_TXT; returns the token count written to LM_IDS at offset `at` (i32 words)
fn lm_isl c:i64 -> i64
  if ge c 128
    ret 1
  end
  if ge c 97
    if le c 122
      ret 1
    end
    ret 0
  end
  if ge c 65
    if le c 90
      ret 1
    end
  end
  ret 0
endfn

fn lm_isd c:i64 -> i64
  if ge c 48
    if le c 57
      ret 1
    end
  end
  ret 0
endfn

fn lm_iss c:i64 -> i64
  if eq c 32
    ret 1
  end
  if ge c 9
    if le c 13
      ret 1
    end
  end
  ret 0
endfn

; end of the contraction at i ('s 't 're 've 'm 'll 'd), or i if none
fn lm_contr i:i64 n:i64 -> i64
  t = static LM_TXT
  if ge i n
    ret i
  end
  c = ld8 t i
  if ne c 39
    ret i
  end
  j = add i 1
  if ge j n
    ret i
  end
  c = ld8 t j
  c = or c 32
  if eq c 115
    j = add i 2
    ret j
  end
  if eq c 116
    j = add i 2
    ret j
  end
  if eq c 109
    j = add i 2
    ret j
  end
  if eq c 100
    j = add i 2
    ret j
  end
  k = add i 2
  if ge k n
    ret i
  end
  d = ld8 t k
  d = or d 32
  if eq c 114
    if eq d 101
      j = add i 3
      ret j
    end
  end
  if eq c 118
    if eq d 101
      j = add i 3
      ret j
    end
  end
  if eq c 108
    if eq d 108
      j = add i 3
      ret j
    end
  end
  ret i
endfn

; end of the pre-token starting at i (Qwen2 split, ASCII approximation)
fn lm_pre i:i64 n:i64 -> i64
  t = static LM_TXT
  c = ld8 t i
  j = call lm_contr i n
  if gt j i
    ret j
  end
  k = i
  cl = call lm_isl c
  cd = call lm_isd c
  if eq cl 0
    if eq cd 0
      if ne c 10
        if ne c 13
          k1 = add k 1
          if lt k1 n
            c1 = ld8 t k1
            l1 = call lm_isl c1
            if eq l1 1
              k = k1
            end
          end
        end
      end
    end
  end
  ck = ld8 t k
  lk = call lm_isl ck
  if eq lk 1
    while lt k n
      ck = ld8 t k
      lk = call lm_isl ck
      if eq lk 0
        break
      end
      k = add k 1
    end
    ret k
  end
  if eq cd 1
    k = add i 1
    ret k
  end
  k = i
  if eq c 32
    k = add i 1
  end
  if lt k n
    ck = ld8 t k
    a = call lm_iss ck
    b = call lm_isl ck
    d = call lm_isd ck
    if eq a 0
      if eq b 0
        if eq d 0
          while lt k n
            ck = ld8 t k
            a = call lm_iss ck
            b = call lm_isl ck
            d = call lm_isd ck
            if ne a 0
              break
            end
            if ne b 0
              break
            end
            if ne d 0
              break
            end
            k = add k 1
          end
          while lt k n
            ck = ld8 t k
            if eq ck 10
              k = add k 1
            else
              if eq ck 13
                k = add k 1
              else
                break
              end
            end
          end
          ret k
        end
      end
    end
  end
  a = call lm_iss c
  if eq a 1
    k = i
    last = -1
    while lt k n
      ck = ld8 t k
      a = call lm_iss ck
      if eq a 0
        break
      end
      if eq ck 10
        last = k
      end
      if eq ck 13
        last = k
      end
      k = add k 1
    end
    if ge last 0
      r = add last 1
      ret r
    end
    d = sub k i
    if lt k n
      if gt d 1
        r = sub k 1
        ret r
      end
    end
    ret k
  end
  r = add i 1
  ret r
endfn

; merge rank and result for a token pair: returns rank in the low 32 bits, result in the high 32, or -1
fn lm_pair a:i64 b:i64 -> i64
  m = static MODEL
  mo = call lm_hdr H_MERG
  n = call lm_hdr H_MERGN
  mask = sub n 1
  h = mul a 0x9E3779B1
  g = mul b 0x85EBCA6B
  h = xor h g
  h = and h 0xffffffff
  h = and h mask
  mo = shr mo 2
  loop
    e = shl h 2
    e = add e mo
    r = add e 3
    mg = ld32 m r
    if eq mg 0xffffffff
      ret -1
    end
    ea = ld32 m e
    if eq ea a
      e1 = add e 1
      eb = ld32 m e1
      if eq eb b
        e2 = add e 2
        rk = ld32 m e2
        res = shl mg 32
        res = or res rk
        ret res
      end
    end
    h = add h 1
    h = and h mask
  end
  trap
endfn

; BPE of text[i, j) appended to LM_IDS at index at; returns the new count
fn lm_bpe i:i64 j:i64 at:i64 -> i64
  m = static MODEL
  t = static LM_TXT
  tp = static LM_TMP
  ids = static LM_IDS
  bm = call lm_hdr H_BYTEM
  bm = shr bm 2
  n = sub j i
  if gt n 500
    n = 500
  end
  for k 0 n
    c = add i k
    c = ld8 t c
    c = add c bm
    v = ld32 m c
    st32 tp k v
  end
  loop
    if lt n 2
      break
    end
    best = 0xffffffff
    bi = 0
    bres = 0
    lim = sub n 1
    for k 0 lim
      a = ld32 tp k
      k1 = add k 1
      b = ld32 tp k1
      r = call lm_pair a b
      if ne r -1
        rk = and r 0xffffffff
        if ult rk best
          best = rk
          bi = k
          bres = shr r 32
        end
      end
    end
    if eq best 0xffffffff
      break
    end
    st32 tp bi bres
    for k bi lim
      k1 = add k 1
      k2 = add k1 1
      if lt k2 n
        v = ld32 tp k2
        st32 tp k1 v
      end
    end
    n = sub n 1
  end
  for k 0 n
    v = ld32 tp k
    a = add at k
    st32 ids a v
  end
  at = add at n
  ret at
endfn

; tokenise LM_TXT[0, n) onto LM_IDS starting at index at; returns the new count
fn lm_encode n:i64 at:i64 -> i64
  i = 0
  while lt i n
    j = call lm_pre i n
    if le j i
      j = add i 1
    end
    at = call lm_bpe i j at
    i = j
  end
  ret at
endfn

; copy the bytes of token t to out (returns the count)
fn lm_tok_bytes t:i64 out:buf -> i64
  m = static MODEL
  to = call lm_hdr H_TOKOFF
  tb = call lm_hdr H_TOKB
  to = shr to 2
  a = add to t
  s = ld32 m a
  a = add a 1
  e = ld32 m a
  n = sub e s
  for k 0 n
    p = add tb s
    p = add p k
    c = ld8 m p
    st8 out k c
  end
  ret n
endfn

; put n literal bytes (little-endian in w) into LM_TXT at off
fn lm_put w:i64 n:i64 off:i64
  t = static LM_TXT
  for k 0 n
    sh = shl k 3
    c = shr w sh
    c = and c 255
    p = add off k
    st8 t p c
  end
endfn

; LM_ST words: 2 = number of ids in LM_IDS
fn lm_ids_reset
  st = static LM_ST
  st64 st 2 0
endfn

fn lm_ids_count -> i64
  st = static LM_ST
  n = ld64 st 2
  ret n
endfn

fn lm_id i:i64 -> i64
  ids = static LM_IDS
  assert ult i 2048
  v = ld32 ids i
  ret v
endfn

fn lm_add_tok t:i64
  st = static LM_ST
  ids = static LM_IDS
  n = ld64 st 2
  assert lt n 2040
  st32 ids n t
  n = add n 1
  st64 st 2 n
endfn

; tokenise LM_TXT[0, n) onto the id list
fn lm_add_text n:i64
  st = static LM_ST
  at = ld64 st 2
  at = call lm_encode n at
  assert lt at 2040
  st64 st 2 at
endfn

fn lm_txt_set src:buf n:i64
  t = static LM_TXT
  assert le n 2000
  for k 0 n
    c = ld8 src k
    st8 t k c
  end
endfn

; a role line: kind 0 = "system\n", 1 = "user\n", 2 = "assistant\n"
fn lm_role kind:i64
  if eq kind 0
    call lm_put 0x0a6d6574737973 7 0
    call lm_add_text 7
    ret
  end
  if eq kind 1
    call lm_put 0x0a72657375 5 0
    call lm_add_text 5
    ret
  end
  call lm_put 0x61747369737361 7 0
  call lm_put 0x0a746e 3 7
  call lm_add_text 10
endfn

; Qwen chat template: system text, user text -> ids (returns the count). The texts are copied into LM_TXT in turn.
fn lm_chat sys:buf sn:i64 usr:buf un:i64 -> i64
  ims = call lm_hdr H_IMS
  ime = call lm_hdr H_IME
  nl = call lm_hdr H_NLID
  call lm_ids_reset
  call lm_add_tok ims
  call lm_role 0
  call lm_txt_set sys sn
  call lm_add_text sn
  call lm_add_tok ime
  call lm_add_tok nl
  call lm_add_tok ims
  call lm_role 1
  call lm_txt_set usr un
  call lm_add_text un
  call lm_add_tok ime
  call lm_add_tok nl
  call lm_add_tok ims
  call lm_role 2
  n = call lm_ids_count
  ret n
endfn
