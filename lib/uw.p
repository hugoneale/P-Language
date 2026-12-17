; uW (User Widgets, part of the uP library sister): the logic of a NeOS app window, with no drawing.
; An app is a few handlers (draw, click, key) around state kept in i64 cells. Everything an app needs
; that is not pixels lives here so every app behaves the same way and can be tested with tP:
;   hit regions   an app registers a rectangle with an id while it draws; a click asks which id is on top
;   line editor   printable bytes and backspace into a buf with a capacity
;   list state    selection and scroll for a column of rows, driven by the arrow keys
;   number text   decimal writing into a buf, and a Q-decimal writer for calculators
;   text helpers  compare, find, copy
; Key codes are the NeOS shell's: ASCII, 8 backspace, 13 enter, 27 esc, 200 left, 201 right, 202 up, 203 down.
; Every routine bounds-checks through the buf it is given; nothing allocates.
const UW_MAXHIT 120
const UW_UP 202
const UW_DOWN 203
static UWH 5056

; ---------------------------------------------------------------- hit regions
; table layout (i64 cells): [0] count, then 5 cells per region: id x y w h
fn uw_hits_clear
  t = static UWH
  st64 t 0 0
endfn

fn uw_hit_add id:i64 x:i64 y:i64 w:i64 h:i64
  t = static UWH
  n = ld64 t 0
  if ge n UW_MAXHIT
    ret
  end
  o = mul n 5
  o = add o 1
  st64 t o id
  o = add o 1
  st64 t o x
  o = add o 1
  st64 t o y
  o = add o 1
  st64 t o w
  o = add o 1
  st64 t o h
  n = add n 1
  st64 t 0 n
endfn

; the id of the region drawn last (topmost) that contains the point, or 0
fn uw_hit_at x:i64 y:i64 -> i64
  t = static UWH
  n = ld64 t 0
  r = 0
  for i 0 n
    o = mul i 5
    o = add o 1
    id = ld64 t o
    o = add o 1
    rx = ld64 t o
    o = add o 1
    ry = ld64 t o
    o = add o 1
    rw = ld64 t o
    o = add o 1
    rh = ld64 t o
    dx = sub x rx
    dy = sub y ry
    if ult dx rw
      if ult dy rh
        r = id
      end
    end
  end
  ret r
endfn

; ---------------------------------------------------------------- line editor
; append printable c (32..126) to b[0..n) while n < cap, backspace removes; returns the new length
fn uw_edit b:buf n:i64 cap:i64 c:i64 -> i64
  if eq c 8
    if gt n 0
      n = sub n 1
    end
    ret n
  end
  if ge c 32
    if le c 126
      if lt n cap
        st8 b n c
        n = add n 1
      end
    end
  end
  ret n
endfn

; ---------------------------------------------------------------- list state
; selection after an arrow key in a list of count rows (-1 never happens: an empty list keeps 0)
fn uw_list_key sel:i64 count:i64 c:i64 -> i64
  if eq count 0
    ret 0
  end
  if eq c UW_UP
    if gt sel 0
      sel = sub sel 1
    end
  end
  if eq c UW_DOWN
    m = sub count 1
    if lt sel m
      sel = add sel 1
    end
  end
  if ge sel count
    sel = sub count 1
  end
  ret sel
endfn

; first visible row so the selected row stays inside a window of vis rows
fn uw_scroll_to top:i64 sel:i64 vis:i64 count:i64 -> i64
  if lt sel top
    top = sel
  end
  e = add top vis
  if ge sel e
    top = sub sel vis
    top = add top 1
  end
  m = sub count vis
  if lt m 0
    m = 0
  end
  if gt top m
    top = m
  end
  if lt top 0
    top = 0
  end
  ret top
endfn

; ---------------------------------------------------------------- number text
; write v as decimal at b[off..), return the new offset
fn uw_utoa b:buf off:i64 v:i64 -> i64
  if eq v 0
    st8 b off 48
    o = add off 1
    ret o
  end
  n = 0
  t = v
  while ne t 0
    t = udiv t 10
    n = add n 1
  end
  o = add off n
  e = o
  while ne v 0
    o = sub o 1
    d = urem v 10
    d = add d 48
    st8 b o d
    v = udiv v 10
  end
  ret e
endfn

fn uw_itoa b:buf off:i64 v:i64 -> i64
  if lt v 0
    st8 b off 45
    off = add off 1
    v = sub 0 v
  end
  r = call uw_utoa b off v
  ret r
endfn

; v / 10^dec with exactly dec decimals ("12.50"), trailing zeros kept; for money and sizes
fn uw_qtoa b:buf off:i64 v:i64 dec:i64 -> i64
  if lt v 0
    st8 b off 45
    off = add off 1
    v = sub 0 v
  end
  p = 1
  for i 0 dec
    p = mul p 10
  end
  ip = udiv v p
  fp = urem v p
  off = call uw_utoa b off ip
  if eq dec 0
    ret off
  end
  st8 b off 46
  off = add off 1
  ; leading zeros of the fraction
  q = udiv p 10
  while gt q 1
    if lt fp q
      st8 b off 48
      off = add off 1
    end
    q = udiv q 10
  end
  off = call uw_utoa b off fp
  ret off
endfn

; parse decimal digits b[0..n) into a number; stops at the first non-digit
fn uw_atoi b:buf n:i64 -> i64
  v = 0
  for i 0 n
    c = ld8 b i
    if lt c 48
      break
    end
    if gt c 57
      break
    end
    v = mul v 10
    c = sub c 48
    v = add v c
  end
  ret v
endfn

; ---------------------------------------------------------------- text helpers
; 1 when a[0..n) and b[0..m) are the same bytes
fn uw_eq a:buf n:i64 b:buf m:i64 -> i64
  if ne n m
    ret 0
  end
  for i 0 n
    x = ld8 a i
    y = ld8 b i
    if ne x y
      ret 0
    end
  end
  ret 1
endfn

; copy src[0..n) to dst[d..); slice src to copy from the middle
fn uw_copy dst:buf d:i64 src:buf n:i64
  for i 0 n
    c = ld8 src i
    st8 dst d c
    d = add d 1
  end
endfn

; 1 when hay[0..n) contains needle[0..m) ignoring ASCII case, 0 otherwise (an empty needle matches)
fn uw_find a:buf n:i64 b:buf m:i64 -> i64
  if eq m 0
    ret 1
  end
  if lt n m
    ret 0
  end
  e = sub n m
  e = add e 1
  for i 0 e
    ok = 1
    for j 0 m
      k = add i j
      x = ld8 a k
      y = ld8 b j
      if ge x 65
        if le x 90
          x = add x 32
        end
      end
      if ge y 65
        if le y 90
          y = add y 32
        end
      end
      if ne x y
        ok = 0
        break
      end
    end
    if ne ok 0
      ret 1
    end
  end
  ret 0
endfn
