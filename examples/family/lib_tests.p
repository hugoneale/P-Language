; tP tests for the cP, wP, uP, nP and aP libraries. Run them with the libraries in front:
;   cat lib/cp.p lib/wp.p lib/up.p lib/np.p lib/ap.p examples/family/lib_tests.p > /tmp/t.p && bin/p test /tmp/t.p
static TA 256
static TB 256
static TC 256
static REQ 128
static RES 64
static APPS 64
static PKT 64
static T1 128
static T2 128
static T3 128

test cp_dot_axpy_scan
  a = static TA
  b = static TB
  for i 0 16
    x = shl i 16
    st32 a i x
    st32 b i 131072
  end
  d = call cp_dot a b 16
  ; sum(i) * 2.0 = 240.0 in Q16.16
  expect eq d 15728640
  call cp_axpy a b 32768 16
  v = ld32s a 3
  expect eq v 262144
  s = call cp_scan b 16
  expect eq s 2097152
  v = ld32s b 15
  expect eq v 2097152
endtest

test cp_smooth_edges
  a = static TA
  o = static TC
  for i 0 8
    st32 a i 0
  end
  st32 a 4 400
  call cp_smooth o a 8
  v = ld32s o 4
  expect eq v 200
  v = ld32s o 3
  expect eq v 100
  v = ld32s o 0
  expect eq v 0
endtest

test wp_parse_get
  q = static REQ
  r = static RES
  ; "GET /apps HTTP/1.1\r\nHost: neos\r\n\r\n"
  st64 q 0 0x7070612f20544547
  st64 q 1 0x312f505454482073
  st64 q 2 0x74736f480a0d312e
  st64 q 3 0x0a0d736f656e203a
  st16 q 16 0x0a0d
  w = slice q 0 34
  k = call wp_parse w r
  expect eq k 0
  m = ld64 r WR_METHOD
  expect eq m WP_GET
  p = ld64 r WR_PATH
  expect eq p 4
  l = ld64 r WR_PLEN
  expect eq l 5
  h = ld64 r WR_BODY
  expect eq h 34
  ; a cut-off request asks for more bytes, a bad method is refused
  w = slice q 0 20
  k = call wp_parse w r
  expect eq k 1
  st8 q 0 88
  w = slice q 0 34
  k = call wp_parse w r
  expect eq k -1
endtest

test wp_status_line
  o = static REQ
  n = call wp_status o 200 1234
  ; "HTTP/1.1 200 \r\nContent-Length: 1234\r\n\r\n" is 39 bytes
  expect eq n 39
  c = ld8 o 9
  expect eq c 50
  c = ld8 o 34
  expect eq c 52
endtest

test up_lifecycle
  t = static APPS
  st64 t 0 0
  call up_move t 0 UP_READY
  call up_move t 0 UP_RUNNING
  call up_move t 0 UP_PAUSED
  call up_move t 0 UP_RUNNING
  s = call up_state t 0
  expect eq s UP_RUNNING
  n = call up_launches t 0
  expect eq n 1
  ok = call up_allowed UP_NEW UP_RUNNING
  expect eq ok 0
  ok = call up_allowed UP_STOPPED UP_READY
  expect eq ok 0
endtest

test np_checksum_crc
  p = static PKT
  for i 0 8
    st8 p i i
  end
  ; RFC 1071 example words 0x0001 0x0203 0x0405 0x0607 -> sum 0x0c10
  w = slice p 0 8
  c = call np_csum w 0 8
  expect eq c 0xf3ef
  ; crc32 of "123456789" is 0xcbf43926
  for i 0 9
    d = add i 49
    st8 p i d
  end
  c = call np_crc32 p 0 9
  expect eq c 0xcbf43926
endtest

test np_ipv4_roundtrip
  p = static PKT
  call np_ipv4 p 0xc0a80001 0xc0a80002 17 12
  call np_udp p 5353 5353 12
  w = slice p 0 32
  r = call np_ipv4_check w
  expect eq r 12
  ; flip one bit: the checksum catches it
  b = ld8 p 15
  b = xor b 1
  st8 p 15 b
  r = call np_ipv4_check w
  expect eq r -1
endtest

test ap_matmul_relu
  a = static T1
  b = static T2
  c = static T3
  call ap_shape a 2 3
  call ap_shape b 3 2
  for i 0 2
    for j 0 3
      v = mul i 3
      v = add v j
      v = sub v 2
      v = shl v 16
      call ap_set a i j v
      call ap_set b j i v
    end
  end
  call ap_matmul a b c
  ; a = [[-2,-1,0],[1,2,3]], b = a^T, so c = a a^T = [[5,-4],[-4,14]]
  v = call ap_get c 0 0
  expect eq v 327680
  v = call ap_get c 0 1
  expect eq v -262144
  v = call ap_get c 1 1
  expect eq v 917504
  call ap_relu c
  v = call ap_get c 1 0
  expect eq v 0
  k = call ap_argmax c 1
  expect eq k 1
endtest
