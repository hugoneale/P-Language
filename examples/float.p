fn area r:i64 -> i64
  pi = 3.141592653589793
  r2 = fmul r r
  a = fmul pi r2
  ret a
endfn
fn conv n:i64 -> i64
  f = itof n
  g = fdiv f 3.0
  h = fsqrt g
  k = fmul h 1000.0
  i = ftoi k
  ret i
endfn
fn cmp a:i64 b:i64 -> i64
  x = flt a b
  y = fle a b
  z = feq a b
  x = shl x 2
  y = shl y 1
  r = or x y
  r = or r z
  ret r
endfn
fn fops a:i64 b:i64 -> i64
  x = fadd a b
  y = fsub a b
  z = fmul x y
  w = fdiv z b
  s = fsqrt w
  ret s
endfn
fn trunc a:i64 -> i64
  r = ftoi a
  ret r
endfn
