; Native test driver for lib/rx.p: stdin = n ticks of 8 i64 words (Q16); prints, per tick, class, alert, score, quantum, prefetch, governor
static OB 4096
static IN 65536

fn put_num n:i64 pos:i64 -> i64
  o = static OB
  if lt n 0
    st8 o pos 45
    pos = add pos 1
    n = sub 0 n
  end
  d = 1
  while ge n d
    nd = mul d 10
    if gt nd n
      break
    end
    d = nd
  end
  while gt d 0
    q = udiv n d
    q = urem q 10
    q = add q 48
    st8 o pos q
    pos = add pos 1
    d = udiv d 10
  end
  ret pos
endfn

fn main -> i64 !os
  inb = static IN
  o = static OB
  call rx_init
  k = 0
  loop
    s = slice inb k 4096
    r = syscall 0 0 s
    if le r 0
      break
    end
    k = add k r
    if ge k 65000
      break
    end
  end
  n = udiv k 64
  tick = static RXTMP
  for t 0 n
    for j 0 8
      i = mul t 8
      i = add i j
      v = ld64 inb i
      st64 tick j v
    end
    call rx_tick tick
    p = 0
    for f 0 6
      v = call rx_get f
      p = call put_num v p
      st8 o p 32
      p = add p 1
    end
    for f 0 3
      i = add 160 f
      v = call rx_dbg i
      p = call put_num v p
      st8 o p 32
      p = add p 1
    end
    st8 o p 10
    p = add p 1
    s = slice o 0 p
    r = syscall 1 1 s
  end
  ret 0
endfn
static RXTMP 64
