fn f s:buf n:i64 -> i64
  t = 0
  for i 0 n
    t = add t s
  end
  ret t
endfn
