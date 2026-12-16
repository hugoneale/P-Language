; nP (Network P-Type): packet building and checking in integer P-Type, no allocation, no OS.
; Byte-exact big-endian fields, the internet checksum (RFC 1071), CRC-32 (IEEE 802.3), IPv4 and UDP.
; Every routine bounds-checks through the buf it is given: a short packet traps, it never over-reads.
static NPCRC 2048
static NPV 64

fn np_put16 b:buf off:i64 v:i64
  h = shr v 8
  h = and h 255
  st8 b off h
  o = add off 1
  l = and v 255
  st8 b o l
endfn

fn np_get16 b:buf off:i64 -> i64
  h = ld8 b off
  o = add off 1
  l = ld8 b o
  h = shl h 8
  h = or h l
  ret h
endfn

fn np_put32 b:buf off:i64 v:i64
  h = shr v 16
  call np_put16 b off h
  o = add off 2
  call np_put16 b o v
endfn

fn np_get32 b:buf off:i64 -> i64
  h = call np_get16 b off
  o = add off 2
  l = call np_get16 b o
  h = shl h 16
  h = or h l
  ret h
endfn

; ones'-complement sum of n bytes from off, folded to 16 bits, starting from seed (not inverted)
fn np_sum b:buf off:i64 n:i64 seed:i64 -> i64
  s = seed
  e = add off n
  i = off
  while lt i e
    h = ld8 b i
    h = shl h 8
    j = add i 1
    if lt j e
      l = ld8 b j
      h = or h l
    end
    s = add s h
    i = add i 2
  end
  while ugt s 0xffff
    c = shr s 16
    s = and s 0xffff
    s = add s c
  end
  ret s
endfn

; the internet checksum of n bytes from off
fn np_csum b:buf off:i64 n:i64 -> i64
  s = call np_sum b off n 0
  s = xor s 0xffff
  ret s
endfn

fn np_crc_init
  t = static NPCRC
  v = static NPV
  k = ld64 v 0
  if eq k 0
    for i 0 256
      c = i
      for j 0 8
        lo = and c 1
        c = shr c 1
        if ne lo 0
          c = xor c 0xedb88320
        end
      end
      st64 t i c
    end
    st64 v 0 1
  end
endfn

; CRC-32 of n bytes from off (same value as zlib.crc32)
fn np_crc32 b:buf off:i64 n:i64 -> i64
  call np_crc_init
  t = static NPCRC
  c = 0xffffffff
  e = add off n
  for i off e
    x = ld8 b i
    x = xor x c
    x = and x 255
    y = ld64 t x
    c = shr c 8
    c = xor c y
  end
  c = xor c 0xffffffff
  ret c
endfn

; a 20-byte IPv4 header at byte 0 of h for a payload of plen bytes; ID 0 with DF set (RFC 6864); checksum filled in
fn np_ipv4 h:buf src:i64 dst:i64 proto:i64 plen:i64
  st8 h 0 0x45
  st8 h 1 0
  t = add plen 20
  call np_put16 h 2 t
  call np_put16 h 4 0
  call np_put16 h 6 0x4000
  st8 h 8 64
  st8 h 9 proto
  call np_put16 h 10 0
  call np_put32 h 12 src
  call np_put32 h 16 dst
  c = call np_csum h 0 20
  call np_put16 h 10 c
endfn

; a UDP header at byte 20 of p (after np_ipv4) over the plen-8 payload bytes that follow it; checksum with pseudo-header
fn np_udp p:buf sport:i64 dport:i64 plen:i64
  call np_put16 p 20 sport
  call np_put16 p 22 dport
  call np_put16 p 24 plen
  call np_put16 p 26 0
  s = call np_sum p 12 8 0
  s = add s 17
  s = add s plen
  s = call np_sum p 20 plen s
  s = xor s 0xffff
  if eq s 0
    s = 0xffff
  end
  call np_put16 p 26 s
endfn

; check an IPv4 packet: version 4, header length >= 20, checksum, total length within the buf.
; Returns the payload length, or -1 for a packet to drop.
fn np_ipv4_check p:buf -> i64
  m = len p
  if lt m 20
    ret -1
  end
  v = ld8 p 0
  ver = shr v 4
  if ne ver 4
    ret -1
  end
  ihl = and v 15
  ihl = shl ihl 2
  if lt ihl 20
    ret -1
  end
  if gt ihl m
    ret -1
  end
  c = call np_sum p 0 ihl 0
  if ne c 0xffff
    ret -1
  end
  t = call np_get16 p 2
  if gt t m
    ret -1
  end
  if lt t ihl
    ret -1
  end
  r = sub t ihl
  ret r
endfn
