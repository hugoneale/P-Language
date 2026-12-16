; qP (Query P-Type): typed queries over arrays of structs. Each query compiles to one bounds-checked loop.
;   x = query count|sum|min|max|first BUF Struct[.field] [where Struct.field CC VALUE [and ...]]

struct App
  id:4
  ram_mb:4
  cpu:2
  flags:2
end

; fill a table of n apps with made-up but deterministic values
fn seed t:buf n:i64
  for i 0 n
    b = mul i App.size
    put t App.id b i
    r = mul i 37
    r = urem r 900
    r = add r 40
    put t App.ram_mb b r
    c = mul i 13
    c = urem c 100
    put t App.cpu b c
    f = and i 3
    put t App.flags b f
  end
endfn

; how much memory do busy background apps use?
fn busy_ram t:buf -> i64
  x = query sum t App.ram_mb where App.cpu ge 50 and App.flags eq 1
  ret x
endfn

fn heavy t:buf -> i64
  x = query count t App where App.ram_mb gt 500
  ret x
endfn

fn biggest t:buf -> i64
  x = query max t App.ram_mb
  ret x
endfn

fn first_idle t:buf -> i64
  x = query first t App where App.cpu lt 5
  ret x
endfn

test queries
  ; 64 apps of 12 bytes
  ; (tests have no parameters, so the table lives in a static region)
  t = static APPS
  call seed t 64
  a = call busy_ram t
  b = call heavy t
  c = call biggest t
  d = call first_idle t
  ; the same answers computed by hand-written loops
  s = 0
  k = 0
  m = 0
  f = -1
  for i 0 64
    o = mul i App.size
    r = get t App.ram_mb o
    u = get t App.cpu o
    g = get t App.flags o
    if ge u 50
      if eq g 1
        s = add s r
      end
    end
    if gt r 500
      k = add k 1
    end
    if gt r m
      m = r
    end
    if lt u 5
      if lt f 0
        f = i
      end
    end
  end
  expect eq a s
  expect eq b k
  expect eq c m
  expect eq d f
endtest

static APPS 768
