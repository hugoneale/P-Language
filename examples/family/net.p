; nP demo: build an IPv4/UDP packet, check it, CRC it. Writes the 48-byte packet, then payload length and CRC-32 as two i64.
;   cat lib/np.p examples/family/net.p | bin/pc > net && ./net | xxd
static PK 128
static MSG 16
fn main -> i64 !os
  p = static PK
  for i 0 12
    c = add i 97
    j = add i 28
    st8 p j c
  end
  call np_ipv4 p 0x0a000001 0x0a000002 17 20
  call np_udp p 4000 53 20
  q = slice p 0 48
  syscall 1 1 q
  r = call np_ipv4_check q
  c = call np_crc32 q 0 48
  m = static MSG
  st64 m 0 r
  st64 m 1 c
  syscall 1 1 m
  ret 0
endfn
