; std.str: decimal text <-> integers
; parse unsigned decimal; -1 when empty, non-digit or overflowing 62 bits
fn parse_dec s:buf -> i64
  n = len s
  if eq n 0
    ret -1
  end
  v = 0
  for i 0 n
    c = ld8 s i
    d = sub c 48
    if ugt d 9
      ret -1
    end
    if ugt v 460000000000000000
      ret -1
    end
    v = mul v 10
    v = add v d
  end
  ret v
endfn

; write unsigned decimal of v at the start of dst, return the digit count (traps if dst is too small)
fn write_dec dst:buf v:i64 -> i64
  n = 0
  t = v
  loop
    n = add n 1
    t = udiv t 10
    if eq t 0
      break
    end
  end
  cap = len dst
  assert ule n cap
  i = n
  loop
    i = sub i 1
    d = urem v 10
    d = add d 48
    st8 dst i d
    v = udiv v 10
    if eq i 0
      break
    end
  end
  ret n
endfn
