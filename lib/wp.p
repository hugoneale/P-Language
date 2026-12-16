; wP (Web P-Type): HTTP/1.1 at the byte level, with no allocation. Parses a request line and
; headers in place and writes responses; dP pages compile to HTML/CSS with `bin/p dp`.
; Fields are returned as offsets into the request buf, so nothing is copied.
const WP_GET 1
const WP_POST 2
const WP_PUT 3
const WP_DELETE 4
const WP_HEAD 5
; parse results (i64 cells in a caller-given buf r): method, path offset, path length, header end offset
const WR_METHOD 0
const WR_PATH 1
const WR_PLEN 2
const WR_BODY 3

; does b[off..] start with the 4 bytes w (little-endian packed)?
fn wp_at4 b:buf off:i64 w:i64 -> i64
  n = len b
  e = add off 4
  if gt e n
    ret 0
  end
  x = ld8 b off
  o = add off 1
  y = ld8 b o
  y = shl y 8
  x = or x y
  o = add off 2
  y = ld8 b o
  y = shl y 16
  x = or x y
  o = add off 3
  y = ld8 b o
  y = shl y 24
  x = or x y
  if eq x w
    ret 1
  end
  ret 0
endfn

; parse "METHOD /path HTTP/1.x\r\n...\r\n\r\n". Returns 0 when complete, 1 when more bytes are needed,
; -1 for a malformed request (the caller answers 400).
fn wp_parse b:buf r:buf -> i64
  n = len b
  m = 0
  sp = 0
  k = call wp_at4 b 0 0x20544547
  if ne k 0
    m = WP_GET
    sp = 3
  end
  k = call wp_at4 b 0 0x54534f50
  if ne k 0
    m = WP_POST
    sp = 4
  end
  k = call wp_at4 b 0 0x20545550
  if ne k 0
    m = WP_PUT
    sp = 3
  end
  k = call wp_at4 b 0 0x44414548
  if ne k 0
    m = WP_HEAD
    sp = 4
  end
  k = call wp_at4 b 0 0x454c4544
  if ne k 0
    m = WP_DELETE
    sp = 6
  end
  if eq m 0
    if lt n 4
      ret 1
    end
    ret -1
  end
  if ge sp n
    ret 1
  end
  c = ld8 b sp
  if ne c 32
    ret -1
  end
  p = add sp 1
  if ge p n
    ret 1
  end
  c = ld8 b p
  if ne c 47
    ret -1
  end
  q = p
  e = -1
  while lt q n
    c = ld8 b q
    if eq c 32
      e = q
      break
    end
    if lt c 33
      ret -1
    end
    q = add q 1
  end
  if lt e 0
    ret 1
  end
  ; find the blank line that ends the headers
  h = -1
  i = e
  while lt i n
    k = call wp_at4 b i 0x0a0d0a0d
    if ne k 0
      h = add i 4
      break
    end
    i = add i 1
  end
  if lt h 0
    ret 1
  end
  st64 r WR_METHOD m
  st64 r WR_PATH p
  l = sub e p
  st64 r WR_PLEN l
  st64 r WR_BODY h
  ret 0
endfn

; write "HTTP/1.1 CODE OK\r\nContent-Length: N\r\n\r\n" into o; returns the bytes written
fn wp_status o:buf code:i64 clen:i64 -> i64
  st64 o 0 0x312e312f50545448
  st8 o 8 32
  d = div code 100
  d = add d 48
  st8 o 9 d
  d = div code 10
  d = rem d 10
  d = add d 48
  st8 o 10 d
  d = rem code 10
  d = add d 48
  st8 o 11 d
  ; " \r\nContent-Length: "
  st8 o 12 32
  st8 o 13 13
  st8 o 14 10
  w = slice o 15 16
  st64 w 0 0x2d746e65746e6f43
  st64 w 1 0x203a6874676e654c
  ; decimal length
  t = clen
  nd = 1
  while ge t 10
    t = div t 10
    nd = add nd 1
  end
  i = add 31 nd
  t = clen
  for k 0 nd
    i = sub i 1
    d = rem t 10
    d = add d 48
    st8 o i d
    t = div t 10
  end
  i = add 31 nd
  st8 o i 13
  i = add i 1
  st8 o i 10
  i = add i 1
  st8 o i 13
  i = add i 1
  st8 o i 10
  i = add i 1
  ret i
endfn
