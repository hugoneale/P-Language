; The NeOS boot chime, synthesised by P-Type (mP). Linux build: WAV on stdout.
;   cat lib/mp.p examples/family/chime.p | bin/pc > chime && ./chime > boot-chime.wav
; A soft rising major-ninth (C5 E5 G5 B5 D6), each note with a shimmer partial an octave and a fifth up,
; then a long echo tail, like light spreading across water.
const RATE 44100
const SECS 4
static ACC 705600
static PCM 352844

fn note acc:buf at:i64 f:i64
  n = mul RATE 3
  call mp_voice acc at n f
  g = mul f 3
  call mpset MP_AMP 1800
  call mp_voice acc at n g
  g = mul f 2
  g = add g 7
  call mpset MP_AMP 2600
  call mp_voice acc at n g
  call mpset MP_AMP 7000
endfn

fn main -> i64 !os
  acc = static ACC
  pcm = static PCM
  call mp_init RATE
  call mpset MP_DECAY 16776899
  call mpset MP_AMP 7000
  step = div RATE 7
  call note acc 0 52325
  t = step
  call note acc t 65926
  t = add t step
  call note acc t 78399
  t = add t step
  call note acc t 98777
  t = add t step
  call note acc t 117466
  d = div RATE 5
  call mp_echo acc d 90
  n = mul RATE SECS
  call mp_wav pcm n
  ; samples go after the 44-byte header
  w = slice pcm 44 352800
  call mp_render acc w 200
  syscall 1 1 pcm
  ret 0
endfn
