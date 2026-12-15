; P7 features: globals, function pointers, atomics, threads, small types, f32, bulk vector ops, hardware access
static COUNTERS 64
mmio UART 0x10000000 256
sig unop i64 -> i64
sig task i64 buf -> i64

fn inc x:i64 -> i64
  r = add x 1
  ret r
endfn
fn dbl x:i64 -> i64
  r = mul x 2
  ret r
endfn
fn apply h:i64 x:i64 -> i64        ; indirect call through a verified table
  r = icall unop h x
  ret r
endfn
fn pick k:i64 -> i64
  h = fnref unop inc
  if eq k 1
    h = fnref unop dbl
  end
  ret h
endfn
fn bump n:i64 -> i64                 ; global state: survives between calls
  g = static COUNTERS
  v = ld64 g 0
  v = add v n
  st64 g 0 v
  ret v
endfn
fn worker id:i64 s:buf -> i64
  for i 0 1000
    x = aadd s 0 1
  end
  ret id
endfn
fn par s:buf -> i64 !thread
  h = fnref task worker
  t1 = spawn h 1 s
  t2 = spawn h 2 s
  a = join t1
  b = join t2
  c = add a b
  v = aload s 0
  r = add c v
  ret r
endfn
fn wrap8 a:u8 b:u8 -> u8             ; small types wrap like C uint8_t
  c:u8 = add a b
  ret c
endfn
fn sx x:i64 -> i64
  y:i8 = x
  ret y
endfn
fn f32mix a:i64 -> i64
  x = itof a
  y = ftof32 x
  z = f32mul y 1.5f32
  z = f32add z 0.25f32
  w = f32tof z
  r = ftoi w
  ret r
endfn
fn vsum d:buf a:buf b:buf -> i64
  vadd8 d a b
  s = vsum8 d
  ret s
endfn
fn cas s:buf -> i64
  o = acas s 1 0 42
  p = acas s 1 0 43
  v = aload s 1
  r = add o p
  r = add r v
  ret r
endfn
fn uart_put c:i64 -> i64 !hw
  u = mmio UART
  st8 u 0 c
  v = ld8 u 0
  ret v
endfn
