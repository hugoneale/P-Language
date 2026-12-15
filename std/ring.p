; std.ring: byte ring buffer. Bytes 0..23 hold head, tail, count as three words; data follows.
fn init r:buf
  st64 r 0 0
  st64 r 1 0
  st64 r 2 0
endfn

fn cap r:buf -> i64
  n = len r
  c = sub n 24
  ret c
endfn

fn count r:buf -> i64
  n = ld64 r 2
  ret n
endfn

; 0 on success, -28 when full
fn push r:buf x:i64 -> i64
  n = ld64 r 2
  c = call cap r
  if uge n c
    ret -28
  end
  t = ld64 r 1
  p = add t 24
  st8 r p x
  t = add t 1
  if eq t c
    t = 0
  end
  st64 r 1 t
  n = add n 1
  st64 r 2 n
  ret 0
endfn

; next byte, or -1 when empty
fn pop r:buf -> i64
  n = ld64 r 2
  if eq n 0
    ret -1
  end
  c = call cap r
  h = ld64 r 0
  p = add h 24
  x = ld8 r p
  h = add h 1
  if eq h c
    h = 0
  end
  st64 r 0 h
  n = sub n 1
  st64 r 2 n
  ret x
endfn
