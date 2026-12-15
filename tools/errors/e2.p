fn g a:i64 b:i64 -> i64
  r = mul a b
  ret r
endfn
fn f a:i64 -> i64
  r = call g a
  ret r
endfn
