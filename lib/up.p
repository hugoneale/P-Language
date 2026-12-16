; uP (User P-Type): the life of a NeOS app as a checked state machine. An app moves
; NEW -> READY -> RUNNING <-> PAUSED -> STOPPED, and any other move traps, so a bad
; transition shows up as a crash in testing instead of a half-started app in front of the user.
; Each app is one i64 cell in a table: state in the low byte, launch count above it.
const UP_NEW 0
const UP_READY 1
const UP_RUNNING 2
const UP_PAUSED 3
const UP_STOPPED 4

fn up_state t:buf app:i64 -> i64
  v = ld64 t app
  s = and v 255
  ret s
endfn

fn up_allowed from:i64 to:i64 -> i64
  if eq from UP_NEW
    if eq to UP_READY
      ret 1
    end
  end
  if eq from UP_READY
    if eq to UP_RUNNING
      ret 1
    end
    if eq to UP_STOPPED
      ret 1
    end
  end
  if eq from UP_RUNNING
    if eq to UP_PAUSED
      ret 1
    end
    if eq to UP_STOPPED
      ret 1
    end
  end
  if eq from UP_PAUSED
    if eq to UP_RUNNING
      ret 1
    end
    if eq to UP_STOPPED
      ret 1
    end
  end
  ret 0
endfn

; move app to state `to`; traps on a transition the lifecycle does not allow
fn up_move t:buf app:i64 to:i64
  v = ld64 t app
  s = and v 255
  ok = call up_allowed s to
  assert ne ok 0
  v = sub v s
  v = add v to
  if eq to UP_RUNNING
    if eq s UP_READY
      v = add v 256
    end
  end
  st64 t app v
endfn

fn up_launches t:buf app:i64 -> i64
  v = ld64 t app
  v = shr v 8
  ret v
endfn
