; oP (Motion P-Type): fluid animation in a few lines. Build and test: bin/p test examples/family/op.p
use motion

slot cell[4]
spring snappy stiffness 220 damping 26
spring soft stiffness 120 damping 22
motion glide ease out_quint 320

anim open_window y0
  track win_y from y0 to 0 spring snappy
  track win_a from 0 to 255 ease out_cubic 220
  track icon[4] from 0 to 255 motion glide after 60 stagger 40
endanim

fn win_y_at ms:i64 -> i64
  call mo_init
  play open_window 0 80
  for t 0 ms
    tick t
  end
  y = value win_y
  ret y
endfn

test starts_where_asked
  y = call win_y_at 0
  expect eq y 80
endtest
test lands_exactly
  y = call win_y_at 3000
  expect eq y 0
  a = value win_a
  expect eq a 255
  last = value icon[3]
  expect eq last 255
  m = moving
  expect eq m 0
endtest
test stagger_orders_icons
  y = call win_y_at 140
  i0 = value icon[0]
  i3 = value icon[3]
  expect gt i0 i3
endtest
test retarget_keeps_moving
  y = call win_y_at 100
  moving_now = moving win_y
  expect eq moving_now 1
  v = call mo_vel mo.win_y
  expect lt v 0
endtest
test ease_endpoints
  for k 0 31
    if ne k 29
      a = call mo_ease k 0
      expect eq a 0
      b = call mo_ease k 65536
      expect eq b 65536
    end
  end
endtest
test out_cubic_midpoint
  v = call mo_ease 9 32768
  expect eq v 57344
endtest
test spring_settles_alone
  call mo_init
  call mo_set 3 0
  call mo_spring 3 6553600 170 26 0 0
  for t 0 2000
    call mo_tick t
  end
  p = call mo_px 3
  expect eq p 100
  b = call mo_busy 3
  expect eq b 0
endtest

anim pick i
  track cell[i] from 0 to 100 ease out_cubic 100
endanim
test element_track_moves_one_slot
  call mo_init
  play pick 0 2
  for t 0 150
    tick t
  end
  a = value cell[2]
  b = value cell[1]
  expect eq a 100
  expect eq b 0
endtest
test follow_chases_without_jumping
  call mo_init
  call mo_set 5 0
  call mo_follow 5 100 170 26 0
  for t 0 60
    call mo_tick t
  end
  mid = call mo_px 5
  expect gt mid 0
  expect lt mid 100
  call mo_follow 5 0 170 26 60
  v = call mo_vel 5
  expect gt v 0
  for t 60 3000
    call mo_tick t
  end
  end_ = call mo_px 5
  expect eq end_ 0
endtest
