; tP (Test P-Type): tests, fuzz targets and benchmarks written next to the code they check.
;   bin/p test examples/family/tp.p --bench

fn gcd a:i64 b:i64 -> i64
  while ne b 0
    t = urem a b
    a = b
    b = t
  end
  ret a
endfn

fn mix a:i64 b:i64 -> i64
  x = xor a 0x9e3779b97f4a7c15
  x = mul x b
  x = rotl x 31
  y = shr x 29
  x = xor x y
  ret x
endfn

test gcd_known
  g = call gcd 48 18
  expect eq g 6
  g = call gcd 17 5
  expect eq g 1
  g = call gcd 0 9
  expect eq g 9
endtest

test gcd_divides
  for i 1 200
    j = mul i 7
    j = add j 3
    g = call gcd j i
    r = urem i g
    expect eq r 0
    r = urem j g
    expect eq r 0
  end
endtest

fuzz mix 2000
fuzz gcd 500

bench mix_1m
  s = 0
  for i 0 1000000
    s = call mix s i
  end
  expect ne s 1          ; keeps the result live, so the optimiser cannot drop the work
endbench
