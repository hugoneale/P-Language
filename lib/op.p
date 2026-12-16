; op.p: the oP (Motion P-Type) runtime, written in core P-Type.
; Easing curves, tweens and springs in 16.16 fixed point. Integer only (no FPU, no GPU), so it runs from the first
; instruction of a kernel and builds with the self-hosted compiler as well as the optimising toolchain.
;
; The whole library is a pure function of the clock you pass in: mo_tick now. Two runs fed the same times give the same
; numbers, which is what makes a transition testable and a recording repeatable.
;
;   value   16.16 fixed point: 65536 is 1.0. mo_px gives the rounded whole-number value (pixels, alpha 0..255 ...).
;   time    milliseconds, any monotonic counter the caller owns.
;   slot    one animated value, 0 .. MO_MAX-1. Retargeting a slot that is moving starts from where it is NOW; a spring
;           also keeps its velocity, which is what makes a change of mind look fluid instead of snapping.
const MO_ONE 65536
const MO_HALF 32768
const MO_MAX 128
const MO_M_IDLE 0
const MO_M_TWEEN 1
const MO_M_SPRING 2
const MO_VAL 0
const MO_VEL 1
const MO_MODE 2
const MO_FROM 3
const MO_TO 4
const MO_T0 5
const MO_DUR 6
const MO_EASE 7
const MO_K 8
const MO_C 9
const MO_LAST 10
; ease id = family * 4 + variant; variant 0 in, 1 out, 2 in-out
const MO_LINEAR 0
const MO_QUAD 4
const MO_CUBIC 8
const MO_QUINT 12
const MO_SINE 16
const MO_EXPO 20
const MO_BACK 24
const MO_ELASTIC 28
const MO_BOUNCE 29
const MO_SMOOTH 30
static MOS 16384

fn mo_mul a:i64 b:i64 -> i64
  p = mul a b
  r = sar p 16
  ret r
endfn

; sine of a, a in turns (16.16), result in 16.16 (-65536 .. 65536). Bhaskara's approximation, error under 0.2%.
fn mo_sinq a:i64 -> i64
  f = and a 65535
  ng = 0
  h = shl f 1
  if ge f 32768
    h = sub h 65536
    ng = 1
  end
  u = sub 65536 h
  u = call mo_mul h u
  num = mul u 16
  den = mul u 4
  den = sub 327680 den
  s = mul num 65536
  s = div s den
  if eq ng 1
    s = sub 0 s
  end
  ret s
endfn

; 2 ^ -x for x >= 0 in 16.16 (a degree-5 polynomial for the fraction, then a shift for the whole part)
fn mo_exp2neg x:i64 -> i64
  n = shr x 16
  if gt n 40
    ret 0
  end
  f = and x 65535
  f2 = call mo_mul f f
  f3 = call mo_mul f2 f
  f4 = call mo_mul f3 f
  f5 = call mo_mul f4 f
  p = 65536
  t = mul f 45426
  t = sar t 16
  p = sub p t
  t = mul f2 15743
  t = sar t 16
  p = add p t
  t = mul f3 3637
  t = sar t 16
  p = sub p t
  t = mul f4 630
  t = sar t 16
  p = add p t
  t = mul f5 87
  t = sar t 16
  p = sub p t
  r = shr p n
  ret r
endfn

; the "out" curve of one family; the in and in-out curves are made from it by symmetry
fn mo_outf fam:i64 t:i64 -> i64
  u = sub 65536 t
  if eq fam 0
    ret t
  end
  if eq fam 1
    u2 = call mo_mul u u
    r = sub 65536 u2
    ret r
  end
  if eq fam 2
    u2 = call mo_mul u u
    u3 = call mo_mul u2 u
    r = sub 65536 u3
    ret r
  end
  if eq fam 3
    u2 = call mo_mul u u
    u3 = call mo_mul u2 u
    u5 = call mo_mul u3 u2
    r = sub 65536 u5
    ret r
  end
  if eq fam 4
    h = sar t 1
    v = sub 65536 h
    v = call mo_mul h v
    num = mul v 16
    den = mul v 4
    den = sub 327680 den
    s = mul num 65536
    s = div s den
    ret s
  end
  if eq fam 5
    x = mul t 10
    e = call mo_exp2neg x
    r = sub 65536 e
    ret r
  end
  ; fam 6: back (overshoots about 10% and settles)
  w = sub t 65536
  w2 = call mo_mul w w
  w3 = call mo_mul w2 w
  a = mul w3 177053
  a = sar a 16
  b = mul w2 111517
  b = sar b 16
  r = add 65536 a
  r = add r b
  ret r
endfn

fn mo_elastic t:i64 -> i64
  x = mul t 10
  e = call mo_exp2neg x
  a = sub x 49152
  a = div a 3
  s = call mo_sinq a
  m = call mo_mul e s
  r = add 65536 m
  ret r
endfn

fn mo_bounce t:i64 -> i64
  x = t
  base = 0
  if lt x 23831
    base = 0
  else
    if lt x 47662
      x = sub x 35747
      base = 49152
    else
      if lt x 59578
        x = sub x 53620
        base = 61440
      else
        x = sub x 62557
        base = 64512
      end
    end
  end
  x2 = call mo_mul x x
  r = mul x2 495616
  r = sar r 16
  r = add r base
  ret r
endfn

; the curve itself: t in 0..65536 -> 0..65536 (back, elastic and bounce are allowed to leave that range in between)
fn mo_ease id:i64 t:i64 -> i64
  if le t 0
    ret 0
  end
  if ge t 65536
    ret 65536
  end
  if ge id 28
    if eq id 28
      r = call mo_elastic t
      ret r
    end
    if eq id 29
      r = call mo_bounce t
      ret r
    end
    x = t
    x2 = call mo_mul x x
    x3 = call mo_mul x2 x
    a = mul x 6
    a = sub a 983040
    a = call mo_mul x a
    a = add a 655360
    r = call mo_mul x3 a
    ret r
  end
  fam = shr id 2
  v = and id 3
  if eq v 1
    r = call mo_outf fam t
    ret r
  end
  if eq v 0
    o = sub 65536 t
    o = call mo_outf fam o
    r = sub 65536 o
    ret r
  end
  if lt t 32768
    a = shl t 1
    o = sub 65536 a
    o = call mo_outf fam o
    r = sub 65536 o
    r = sar r 1
    ret r
  end
  a = shl t 1
  a = sub a 65536
  o = call mo_outf fam a
  r = add 65536 o
  r = sar r 1
  ret r
endfn

fn mo_lerp a:i64 b:i64 t:i64 -> i64
  d = sub b a
  d = call mo_mul d t
  r = add a d
  ret r
endfn

; mix two 0x00RRGGBB colours, t in 0..65536 (clamped)
fn mo_rgb c0:i64 c1:i64 t:i64 -> i64
  k = t
  if lt k 0
    k = 0
  end
  if gt k 65536
    k = 65536
  end
  r0 = shr c0 16
  r0 = and r0 255
  g0 = shr c0 8
  g0 = and g0 255
  b0 = and c0 255
  r1 = shr c1 16
  r1 = and r1 255
  g1 = shr c1 8
  g1 = and g1 255
  b1 = and c1 255
  r = call mo_lerp r0 r1 k
  g = call mo_lerp g0 g1 k
  b = call mo_lerp b0 b1 k
  r = shl r 16
  g = shl g 8
  o = or r g
  o = or o b
  ret o
endfn

fn mo_init
  m = static MOS
  for i 0 2048
    st64 m i 0
  end
endfn

fn mo_set id:i64 px:i64
  m = static MOS
  b = shl id 4
  v = shl px 16
  st64 m b v
  i = add b 1
  st64 m i 0
  i = add b 2
  st64 m i 0
endfn

; set a slot to a raw 16.16 value (used by `track ... from`)
fn mo_set_raw id:i64 v:i64
  m = static MOS
  b = shl id 4
  st64 m b v
  i = add b 1
  st64 m i 0
  i = add b 2
  st64 m i 0
endfn

fn mo_get id:i64 -> i64
  m = static MOS
  b = shl id 4
  v = ld64 m b
  ret v
endfn

fn mo_px id:i64 -> i64
  m = static MOS
  b = shl id 4
  v = ld64 m b
  v = add v 32768
  v = sar v 16
  ret v
endfn

fn mo_vel id:i64 -> i64
  m = static MOS
  b = shl id 4
  i = add b 1
  v = ld64 m i
  ret v
endfn

fn mo_busy id:i64 -> i64
  m = static MOS
  b = shl id 4
  i = add b 2
  v = ld64 m i
  r = 0
  if ne v 0
    r = 1
  end
  ret r
endfn

; 1 while anything at all is still moving: the redraw loop can sleep when this is 0
fn mo_any -> i64
  m = static MOS
  r = 0
  for id 0 128
    b = shl id 4
    i = add b 2
    v = ld64 m i
    if ne v 0
      r = 1
    end
  end
  ret r
endfn

; move slot id to `to` (a 16.16 value) over dur ms along ease curve `ease`, starting `delay` ms from now
fn mo_tween id:i64 to:i64 dur:i64 ease:i64 now:i64 delay:i64
  m = static MOS
  b = shl id 4
  v = ld64 m b
  d = dur
  if lt d 1
    d = 1
  end
  st64 m b v
  i = add b 1
  st64 m i 0
  i = add b 2
  st64 m i 1
  i = add b 3
  st64 m i v
  i = add b 4
  st64 m i to
  i = add b 5
  t0 = add now delay
  st64 m i t0
  i = add b 6
  st64 m i d
  i = add b 7
  st64 m i ease
endfn

; move slot id to `to` as a damped spring (stiffness k, damping c, mass 1). The velocity it already has is kept.
fn mo_spring id:i64 to:i64 k:i64 c:i64 now:i64 delay:i64
  m = static MOS
  b = shl id 4
  i = add b 2
  st64 m i 2
  i = add b 4
  st64 m i to
  i = add b 5
  t0 = add now delay
  st64 m i t0
  i = add b 8
  st64 m i k
  i = add b 9
  st64 m i c
  i = add b 10
  st64 m i t0
endfn

; stop slot id where it is
fn mo_stop id:i64
  m = static MOS
  b = shl id 4
  i = add b 1
  st64 m i 0
  i = add b 2
  st64 m i 0
endfn

; advance every slot to time `now`. Springs are integrated in 2 ms steps so the result does not depend on how often this is called.
fn mo_tick now:i64
  m = static MOS
  for id 0 128
    b = shl id 4
    i = add b 2
    mode = ld64 m i
    if eq mode 1
      i = add b 5
      t0 = ld64 m i
      if ge now t0
        i = add b 6
        dur = ld64 m i
        e = sub now t0
        i = add b 4
        to = ld64 m i
        if ge e dur
          st64 m b to
          i = add b 2
          st64 m i 0
        else
          i = add b 7
          ez = ld64 m i
          t = mul e 65536
          t = div t dur
          k = call mo_ease ez t
          i = add b 3
          fr = ld64 m i
          v = call mo_lerp fr to k
          st64 m b v
        end
      end
    end
    if eq mode 2
      i = add b 5
      t0 = ld64 m i
      if ge now t0
        i = add b 10
        last = ld64 m i
        if lt last t0
          last = t0
        end
        lo = sub now 400
        if lt last lo
          last = lo
        end
        i = add b 4
        to = ld64 m i
        i = add b 8
        sk = ld64 m i
        i = add b 9
        sc = ld64 m i
        v = ld64 m b
        i = add b 1
        vel = ld64 m i
        done = 0
        while le last now
          if eq done 0
            df = sub to v
            a = mul sk df
            q = mul sc vel
            a = sub a q
            a = mul a 2
            a = div a 1000
            vel = add vel a
            s = mul vel 2
            s = div s 1000
            v = add v s
            ad = df
            if lt ad 0
              ad = sub 0 ad
            end
            av = vel
            if lt av 0
              av = sub 0 av
            end
            if lt ad 256
              if lt av 1024
                done = 1
              end
            end
          end
          last = add last 2
        end
        if eq done 1
          v = to
          vel = 0
          i = add b 2
          st64 m i 0
        end
        st64 m b v
        i = add b 1
        st64 m i vel
        i = add b 10
        st64 m i last
      end
    end
  end
endfn

; where slot id is heading (16.16): the target of its tween or spring
fn mo_target id:i64 -> i64
  m = static MOS
  b = shl id 4
  i = add b 4
  v = ld64 m i
  r = ld64 m b
  i = add b 2
  md = ld64 m i
  if eq md 0
    ret r
  end
  ret v
endfn

; make slot id chase a whole-number target as a spring. Call it every frame: it does nothing while the target is unchanged, and
; when the target changes it retargets from the current position AND velocity, so a window that is dragged, let go and dragged
; again never stops dead.
fn mo_follow id:i64 px:i64 k:i64 c:i64 now:i64
  want = shl px 16
  t = call mo_target id
  if eq t want
    ret
  end
  call mo_spring id want k c now 0
endfn
