; std.mem: byte-buffer helpers. All accesses are bounds-checked by the language.
fn fill dst:buf v:i64
  n = len dst
  for i 0 n
    st8 dst i v
  end
endfn

fn zero dst:buf
  n = len dst
  for i 0 n
    st8 dst i 0
  end
endfn

; copy min(len dst, len src) bytes, return the count
fn copy dst:buf src:buf -> i64
  a = len dst
  b = len src
  n = umin a b
  for i 0 n
    v = ld8 src i
    st8 dst i v
  end
  ret n
endfn

; 1 when both buffers have the same length and bytes
fn eq a:buf b:buf -> i64
  n = len a
  m = len b
  if ne n m
    ret 0
  end
  d = 0
  for i 0 n
    x = ld8 a i
    y = ld8 b i
    z = xor x y
    d = or d z
  end
  r = 0
  if eq d 0
    r = 1
  end
  ret r
endfn

; index of the first byte equal to v, or -1
fn find s:buf v:i64 -> i64
  n = len s
  for i 0 n
    x = ld8 s i
    if eq x v
      ret i
    end
  end
  ret -1
endfn

; sum of all bytes
fn sum s:buf -> i64
  n = len s
  t = 0
  for i 0 n
    x = ld8 s i
    t = add t x
  end
  ret t
endfn
