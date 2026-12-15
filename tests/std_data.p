use std.arena
use std.vec
use std.hashmap
use std.ring
use std.bitset
fn a1 a:buf -> i64
  call arena.init a
  x = call arena.alloc a 10
  y = call arena.alloc a 1
  z = call arena.alloc a 5000
  r = mul x 1000000
  q = mul y 1000
  r = add r q
  r = add r z
  ret r
endfn
fn v1 v:buf -> i64
  call vec.init v
  for i 0 100
    r = call vec.push v i
  end
  t = call vec.count v
  p = call vec.pop v
  g = call vec.get v 3
  f = call vec.find v 7
  o = mul t 1000000
  p = mul p 1000
  o = add o p
  o = add o g
  o = add o f
  ret o
endfn
fn h1 m:buf -> i64
  call hashmap.init m
  for i 0 30
    k = mul i 7919
    v = mul i 3
    r = call hashmap.put m k v
  end
  s = 0
  for i 0 30
    k = mul i 7919
    v = call hashmap.get m k
    s = add s v
  end
  h = call hashmap.has m 5
  n = call hashmap.count m
  s = mul s 100
  s = add s n
  s = mul s 10
  s = add s h
  ret s
endfn
fn r1 r:buf -> i64
  call ring.init r
  s = 0
  for i 0 40
    x = call ring.push r i
    s = add s x
  end
  for i 0 10
    y = call ring.pop r
    s = add s y
  end
  for i 0 5
    x = call ring.push r 200
    s = add s x
  end
  n = call ring.count r
  s = mul s 1000
  s = add s n
  ret s
endfn
fn b1 b:buf -> i64
  for i 0 100
    call bitset.set b i
  end
  call bitset.clear b 3
  t = call bitset.test b 3
  u = call bitset.test b 4
  c = call bitset.count b
  c = mul c 100
  t = mul t 10
  c = add c t
  c = add c u
  ret c
endfn
