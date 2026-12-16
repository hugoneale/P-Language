; mP (Media P-Type): sound synthesis in integer P-Type. 16-bit samples, any rate, no FPU.
; Voices are sine partials with a linear attack and an exponential decay (MP_DECAY is the per-sample factor in
; units of 2^-24, so 16776899 is a time constant of about 1.2 s at 44.1 kHz); mixing saturates; mp_wav writes the header.
; Compiles with the self-hosted compiler: examples/family/chime.p builds the NeOS boot chime from it.
const MP_RATE 0
const MP_ATTACK 1
const MP_DECAY 2
const MP_AMP 3
static MPV 256
static MPSIN 8192

fn mpget k:i64 -> i64
  v = static MPV
  r = ld64 v k
  ret r
endfn

fn mpset k:i64 x:i64
  v = static MPV
  st64 v k x
endfn

; a 1024-entry sine table scaled to +-32767 (Bhaskara approximation, integer only)
fn mp_init rate:i64
  call mpset MP_RATE rate
  call mpset MP_ATTACK 220
  call mpset MP_DECAY 16776000
  call mpset MP_AMP 9000
  s = static MPSIN
  for i 0 513
    a = sub 512 i
    a = mul a i
    n = mul a 524280
    d = mul a 4
    d = sub 1310720 d
    v = div n d
    st64 s i v
    j = add i 512
    j = and j 1023
    m = sub 0 v
    if ne i 512
      if ne i 0
        st64 s j m
      end
    end
  end
endfn

; add a decaying sine of freq (in 1/100 Hz) to the 32-bit mix buffer acc, from sample `at` for n samples
fn mp_voice acc:buf at:i64 n:i64 freq:i64
  s = static MPSIN
  rate = call mpget MP_RATE
  atk = call mpget MP_ATTACK
  dec = call mpget MP_DECAY
  amp = call mpget MP_AMP
  ; phase in 1/2^32 turn; increment = freq/100 * 2^32 / rate
  inc = shl freq 26
  k = mul rate 100
  inc = div inc k
  inc = shl inc 6
  ph = 0
  env = 0
  m = len acc
  m = shr m 2
  e = add at n
  if gt e m
    e = m
  end
  for i at e
    j = sub i at
    if lt j atk
      env = mul amp j
      env = div env atk
      env = shl env 16
    else
      env = mul env dec
      env = shr env 24
    end
    p = shr ph 22
    p = and p 1023
    v = ld64 s p
    e16 = shr env 16
    v = mul v e16
    v = sar v 15
    o = ld32 acc i
    o = shl o 32
    o = sar o 32
    o = add o v
    st32 acc i o
    ph = add ph inc
    ph = and ph 0xffffffff
  end
endfn

; feedback echo over the mix: acc[i] += acc[i - delay] * fb / 256
fn mp_echo acc:buf delay:i64 fb:i64
  m = len acc
  m = shr m 2
  for i delay m
    j = sub i delay
    a = ld32 acc j
    a = shl a 32
    a = sar a 32
    a = mul a fb
    a = sar a 8
    o = ld32 acc i
    o = shl o 32
    o = sar o 32
    o = add o a
    st32 acc i o
  end
endfn

; 32-bit mix -> 16-bit samples with saturation, scaled by gain/256
fn mp_render acc:buf out:buf gain:i64
  m = len acc
  m = shr m 2
  for i 0 m
    o = ld32 acc i
    o = shl o 32
    o = sar o 32
    o = mul o gain
    o = sar o 8
    if gt o 32767
      o = 32767
    end
    if lt o -32767
      o = -32767
    end
    st16 out i o
  end
endfn

; 44-byte RIFF/WAVE header for n mono 16-bit samples
fn mp_wav h:buf n:i64
  rate = call mpget MP_RATE
  st32 h 0 0x46464952
  d = mul n 2
  t = add d 36
  st32 h 1 t
  st32 h 2 0x45564157
  st32 h 3 0x20746d66
  st32 h 4 16
  st16 h 10 1
  st16 h 11 1
  st32 h 6 rate
  b = mul rate 2
  st32 h 7 b
  st16 h 16 2
  st16 h 17 16
  st32 h 9 0x61746164
  st32 h 10 d
endfn
