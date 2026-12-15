; std.vec: fixed-capacity vector of i64 over a buffer. Word 0 = count, words 1.. = elements.
fn init v:buf
  st64 v 0 0
endfn

fn count v:buf -> i64
  n = ld64 v 0
  ret n
endfn

fn cap v:buf -> i64
  w = len v
  w = shr w 3
  c = sub w 1
  ret c
endfn

; 0 on success, -28 (ENOSPC) when full
fn push v:buf x:i64 -> i64
  n = ld64 v 0
  c = call cap v
  if uge n c
    ret -28
  end
  i = add n 1
  st64 v i x
  st64 v i x
  st64 v 0 i
  ret 0
endfn

; removes and returns the last element; traps when empty
fn pop v:buf -> i64
  n = ld64 v 0
  assert gt n 0
  x = ld64 v n
  n = sub n 1
  st64 v 0 n
  ret x
endfn

; element i, traps when i >= count
fn get v:buf i:i64 -> i64
  n = ld64 v 0
  assert ult i n
  j = add i 1
  x = ld64 v j
  ret x
endfn

fn set v:buf i:i64 x:i64
  n = ld64 v 0
  assert ult i n
  j = add i 1
  st64 v j x
endfn

; index of the first element equal to x, or -1
fn find v:buf x:i64 -> i64
  n = ld64 v 0
  for i 0 n
    j = add i 1
    y = ld64 v j
    if eq y x
      ret i
    end
  end
  ret -1
endfn
