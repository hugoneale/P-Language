; std.hash: checksums and hashes
fn fnv1a s:buf -> i64
  h = 0xcbf29ce484222325
  n = len s
  for i 0 n
    c = ld8 s i
    h = xor h c
    h = mul h 0x100000001b3
  end
  ret h
endfn

; CRC-32 (IEEE, bitwise)
fn crc32 s:buf -> i64
  c = 0xffffffff
  n = len s
  for i 0 n
    b = ld8 s i
    c = xor c b
    for k 0 8
      lsb = and c 1
      c = shr c 1
      if eq lsb 1
        c = xor c 0xedb88320
      end
    end
  end
  c = xor c 0xffffffff
  ret c
endfn

fn adler32 s:buf -> i64
  a = 1
  b = 0
  n = len s
  for i 0 n
    c = ld8 s i
    a = add a c
    a = urem a 65521
    b = add b a
    b = urem b 65521
  end
  b = shl b 16
  r = or b a
  ret r
endfn
