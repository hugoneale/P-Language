; aP demo: a two-layer ReLU network that computes XOR exactly, in Q16.16 fixed point.
;   cat lib/ap.p examples/family/xor.p | bin/pc > xor && ./xor
; h = relu(x W1 + b1), y = h W2 with W1 = [[1,1],[1,1]], b1 = [0,-1], W2 = [[1],[-2]].
static X 128
static W1 128
static B1 128
static W2 128
static H 128
static Y 128
static OUT 64

fn build
  x = static X
  w1 = static W1
  b1 = static B1
  w2 = static W2
  call ap_shape x 4 2
  call ap_shape w1 2 2
  call ap_shape b1 1 2
  call ap_shape w2 2 1
  for i 0 4
    a = and i 1
    a = mul a AP_ONE
    b = shr i 1
    b = mul b AP_ONE
    call ap_set x i 0 a
    call ap_set x i 1 b
  end
  call ap_set w1 0 0 AP_ONE
  call ap_set w1 0 1 AP_ONE
  call ap_set w1 1 0 AP_ONE
  call ap_set w1 1 1 AP_ONE
  m = sub 0 AP_ONE
  call ap_set b1 0 1 m
  call ap_set w2 0 0 AP_ONE
  m = mul m 2
  call ap_set w2 1 0 m
endfn

fn layer1
  x = static X
  w1 = static W1
  b1 = static B1
  h = static H
  call ap_matmul x w1 h
  call ap_bias h b1
  call ap_relu h
endfn

fn layer2
  h = static H
  w2 = static W2
  y = static Y
  call ap_matmul h w2 y
endfn

fn main -> i64 !os
  y = static Y
  o = static OUT
  call build
  call layer1
  call layer2
  ; print "a b -> y" for the four inputs
  for i 0 4
    a = and i 1
    b = shr i 1
    v = call ap_get y i 0
    v = sar v 16
    a = add a 48
    b = add b 48
    v = add v 48
    st8 o 0 a
    st8 o 1 32
    st8 o 2 b
    st8 o 3 32
    st8 o 4 45
    st8 o 5 62
    st8 o 6 32
    st8 o 7 v
    st8 o 8 10
    w = slice o 0 9
    syscall 1 1 w
  end
  ret 0
endfn
