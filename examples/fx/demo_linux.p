; ---------------------------------------------------------------- Linux demo: frame number on stdin, PPM image on stdout
static FB 2621440
static PPM 1966200
static IN 64

fn readnum -> i64 !os
  b = static IN
  n = syscall 0 0 b
  r = 0
  if gt n 0
    for i 0 n
      c = ld8 b i
      if uge c 48
        if ule c 57
          r = mul r 10
          c = sub c 48
          r = add r c
        end
      end
    end
  end
  ret r
endfn

fn main -> i64 !os
  fb = static FB
  o = static PPM
  s = static IN
  t = call readnum
  call scene fb t
  h = static TXT
  n = call text T_PPM
  for i 0 n
    c = ld8 h i
    st8 o i c
  end
  k = n
  m = mul SW SH
  for i 0 m
    c = ld32 fb i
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
