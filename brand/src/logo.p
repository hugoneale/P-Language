; The P-Type mark: a glass P full of water caustics, splitting light into rainbow rays.
; Rendered by P-Type itself with lib/fx.p:   cat lib/fx.p brand/src/logo.p | bootstrap/pc-x86_64 > logo && echo 0 | ./logo > mark.ppm
; Frame number on stdin animates the caustics and the rays (brand/src/make_brand.py builds the PNGs and the GIF).
const N 1024
static IMG 4194304
static OUTP 3145760
static INB 64
static LV 128
const L_T 0
const L_CX 1
const L_CY 2

fn lget k:i64 -> i64
  v = static LV
  r = ld64 v k
  ret r
endfn

fn lset k:i64 x:i64
  v = static LV
  st64 v k x
endfn

; distance (1/16 px, negative inside) from (x,y) to a box [x0,x1) x [y0,y1)
fn boxd x:i64 y:i64 x0:i64 y0:i64 x1:i64 y1:i64 -> i64
  dx = sub x0 x
  t = sub x x1
  if gt t dx
    dx = t
  end
  dy = sub y0 y
  t = sub y y1
  if gt t dy
    dy = t
  end
  d = dx
  if gt dy d
    d = dy
  end
  if gt dx 0
    if gt dy 0
      a = mul dx dx
      b = mul dy dy
      a = add a b
      a = mul a 256
      d = call isqrt a
      ret d
    end
  end
  d = mul d 16
  ret d
endfn

; the letter: a stem plus a bowl (ring of mid radius 148 and thickness 104 around (520,420)), with a watery wobble
fn pdist x:i64 y:i64 -> i64
  t = call lget L_T
  ds = call boxd x y 340 216 430 724
  dx = sub x 515
  dy = sub y 400
  a = mul dx dx
  b = mul dy dy
  a = add a b
  a = mul a 256
  r = call isqrt a
  r = sub r 2240
  r = call iabs r
  r = sub r 720
  if lt x 515
    ay = call iabs dy
    ay = mul ay 16
    br = sub ay 2240
    br = call iabs br
    br = sub br 720
    cut = sub 400 x
    cut = mul cut 16
    if gt cut br
      br = cut
    end
    r = br
  end
  d = ds
  if lt r d
    d = r
  end
  ; organic edge
  u = mul x 5
  k = mul y 3
  k = add k t
  k = call fx_sin k
  k = sar k 7
  u = add u k
  w1 = call fx_sin u
  u = mul y 6
  k = mul x 2
  k = sub k t
  k = call fx_sin k
  k = sar k 7
  u = add u k
  w2 = call fx_sin u
  w1 = add w1 w2
  w1 = sar w1 6
  d = add d w1
  ret d
endfn

; integer atan2 in 1/1024 turns
fn atan2 y:i64 x:i64 -> i64
  ax = call iabs x
  ay = call iabs y
  if eq ax 0
    if eq ay 0
      ret 0
    end
  end
  mx = ax
  mn = ay
  if gt ay ax
    mx = ay
    mn = ax
  end
  z = mul mn 4096
  z = div z mx
  ; atan(z) in turns*1024 ~ 128 z + 44.5 z (1 - z), z in 1/4096
  a = mul z 128
  oz = sub 4096 z
  b = mul z oz
  b = div b 4096
  b = mul b 178
  b = div b 4
  a = add a b
  a = div a 4096
  if gt ay ax
    a = sub 256 a
  end
  if lt x 0
    a = sub 512 a
  end
  if lt y 0
    a = sub 1024 a
  end
  a = and a 1023
  ret a
endfn

; spectral colour: h from 0 (red) through yellow, green, cyan and blue to 1023 (magenta), full saturation
fn spectrum h:i64 -> i64
  h = call clamp h 0 1023
  seg = mul h 6
  f = and seg 1023
  f = shr f 2
  seg = shr seg 10
  nf = sub 255 f
  r = 255
  g = f
  b = 0
  if eq seg 1
    r = nf
    g = 255
  end
  if eq seg 2
    r = 0
    g = 255
    b = f
  end
  if eq seg 3
    r = 0
    g = nf
    b = 255
  end
  if eq seg 4
    r = f
    g = 0
    b = 255
  end
  if eq seg 5
    r = 255
    g = 0
    b = nf
  end
  r = shl r 16
  g = shl g 8
  r = or r g
  r = or r b
  ret r
endfn

; rainbow rays: light fanning out from the letter, each ray split into a spectrum across its width
fn rays x:i64 y:i64 c:i64 -> i64
  t = call lget L_T
  dx = sub x 525
  dy = sub y 470
  a = call atan2 dy dx
  d2 = mul dx dx
  e = mul dy dy
  d2 = add d2 e
  r = call isqrt d2
  ; two irregular fans of rays that turn slowly
  u = mul a 7
  k = mul a 3
  k = call fx_sin k
  k = sar k 6
  u = add u k
  u = add u t
  s = call fx_sin u
  v = mul a 11
  v = add v 300
  v = sub v t
  s2 = call fx_sin v
  s2 = mul s2 7
  s2 = sar s2 3
  if gt s2 s
    s = s2
    u = v
  end
  if lt s 2600
    ret c
  end
  if lt s 3450
    ; diffuse light around each ray
    if gt r 170
      k = sub s 2600
      k = shr k 5
      q = sub 640 r
      if gt q 0
        k = mul k q
        k = div k 470
        c = call addcol c 0x8fa8ff k
      end
    end
    ret c
  end
  w = sub s 3300
  ; radial falloff: rises at the glass, fades out by r = 560
  if lt r 150
    ret c
  end
  f = 256
  if lt r 230
    f = sub r 150
    f = mul f 256
    f = div f 80
  end
  if gt r 330
    f = sub 560 r
    f = mul f 256
    f = div f 230
  end
  if le f 0
    ret c
  end
  ; spectrum across the ray width
  ; position across the ray (signed), so one edge is red and the other violet, like a prism
  o = sub u 256
  o = add o 512
  o = and o 1023
  o = sub o 512
  h = add o 92
  h = mul h 9
  h = shr h 1
  col = call spectrum h
  k = add w 150
  k = mul k f
  k = div k 1700
  if gt k 256
    k = 256
  end
  r = call addcol c col k
  ; a white-hot core
  if gt w 700
    k = sub w 700
    k = mul k f
    k = div k 400
    if gt k 200
      k = 200
    end
    r = call addcol r 0xffffff k
  end
  ret r
endfn

fn pixel x:i64 y:i64 p:i64 -> i64
  t = call lget L_T
  ; background: near-black blue with a soft vignette
  dx = sub x 512
  dy = sub y 480
  q = mul dx dx
  k = mul dy dy
  q = add q k
  q = shr q 12
  q = call clamp q 0 120
  k = sub 120 q
  k = shr k 3
  c = 0x05060d
  c = call addcol c 0x1a2448 k
  d = call pdist x y
  c = call rays x y c
  if gt d 0
    ; outer glow
    g = add d 48
    g = div 24576 g
    g = sub g 30
    if gt g 0
      if gt g 256
        g = 256
      end
      c = call addcol c 0xdde8ff g
    end
    ret c
  end
  ; inside the glass: dark, clear, full of caustic light
  c = call mix c 0x0b1022 140
  xx = mul x 3
  xx = div xx 4
  yy = mul y 3
  yy = div yy 4
  l = call caustic xx yy p t
  l = mul l 2
  q = mul y 3
  k = mul t 5
  q = add q k
  q = add q 200
  q = call fx_sin q
  xx = add x 77
  l2 = call caustic xx y q t
  l = add l l2
  if gt l 256
    l = 256
  end
  if gt l 0
    h = call caustic_hue x y t
    h = call mix h 0xffffff 120
    c = call addcol c h l
  end
  ; light gathers at the rim (the glass is thick there)
  e = sub 0 d
  if lt e 320
    k = sub 320 e
    k = mul k k
    k = div k 900
    c = call addcol c 0xd8e6ff k
  end
  if lt e 40
    k = sub 40 e
    k = mul k 6
    c = call addcol c 0xffffff k
  end
  ret c
endfn

fn main -> i64 !os
  img = static IMG
  o = static OUTP
  s = static INB
  n = syscall 0 0 s
  t = 0
  if gt n 0
    for i 0 n
      ch = ld8 s i
      if uge ch 48
        if ule ch 57
          t = mul t 10
          ch = sub ch 48
          t = add t ch
        end
      end
    end
  end
  call fx_init N N
  call fxset FX_LIGHT 420
  call lset L_T t
  for y 0 N
    yy = mul y 3
    yy = div yy 4
    p = mul yy 3
    k = mul t 5
    p = add p k
    p = call fx_sin p
    row = mul y N
    for x 0 N
      c = call pixel x y p
      i = add row x
      st32 img i c
    end
  end
  ; PPM header "P6\n1024 1024\n255\n" (17 bytes)
  st64 o 0 0x20343230310a3650
  st64 o 1 0x3535320a34323031
  st8 o 16 10
  k = 17
  m = mul N N
  for i 0 m
    c = ld32 img i
    r = shr c 16
    r = and r 255
    st8 o k r
    k = add k 1
    g = shr c 8
    g = and g 255
    st8 o k g
    k = add k 1
    b = and c 255
    st8 o k b
    k = add k 1
  end
  p = 0
  while lt p k
    r = sub k p
    s = slice o p r
    r = syscall 1 1 s
    if le r 0
      ret 1
    end
    p = add p r
  end
  ret 0
endfn
