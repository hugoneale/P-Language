; std.arena: bump allocator over a caller-supplied buffer. Word 0 holds the bytes used.
; alloc returns a BYTE OFFSET (never a pointer): take the memory with `slice a off n`. -28 (ENOSPC) when full.
fn init a:buf
  st64 a 0 8
endfn

fn alloc a:buf n:i64 -> i64
  used = ld64 a 0
  sz = add n 7
  sz = and sz -8
  top = add used sz
  cap = len a
  if ult top used
    ret -28
  end
  if ugt top cap
    ret -28
  end
  st64 a 0 top
  ret used
endfn

fn used a:buf -> i64
  u = ld64 a 0
  ret u
endfn

fn reset a:buf
  st64 a 0 8
endfn
