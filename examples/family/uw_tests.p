; tP tests for uW (lib/uw.p). Run with the library in front:
;   cat lib/uw.p examples/family/uw_tests.p > /tmp/t.p && bin/p test /tmp/t.p
static UB 128
static UC 128

test uw_hits_topmost_wins
  call uw_hits_clear
  call uw_hit_add 1 0 0 100 100
  call uw_hit_add 2 10 10 20 20
  a = call uw_hit_at 15 15
  expect eq a 2
  a = call uw_hit_at 50 50
  expect eq a 1
  a = call uw_hit_at 150 50
  expect eq a 0
  a = call uw_hit_at -1 5
  expect eq a 0
endtest

test uw_edit_line
  b = static UB
  n = 0
  n = call uw_edit b n 4 104
  n = call uw_edit b n 4 105
  expect eq n 2
  n = call uw_edit b n 4 8
  expect eq n 1
  n = call uw_edit b n 4 8
  n = call uw_edit b n 4 8
  expect eq n 0
  for i 0 6
    n = call uw_edit b n 4 120
  end
  expect eq n 4
  n = call uw_edit b n 4 200
  expect eq n 4
endtest

test uw_list_and_scroll
  s = call uw_list_key 0 5 203
  expect eq s 1
  s = call uw_list_key 4 5 203
  expect eq s 4
  s = call uw_list_key 0 5 202
  expect eq s 0
  s = call uw_list_key 3 0 203
  expect eq s 0
  t = call uw_scroll_to 0 7 4 20
  expect eq t 4
  t = call uw_scroll_to 6 2 4 20
  expect eq t 2
  t = call uw_scroll_to 0 3 10 5
  expect eq t 0
endtest

test uw_numbers
  b = static UB
  n = call uw_utoa b 0 0
  expect eq n 1
  n = call uw_utoa b 0 4096
  expect eq n 4
  c = ld8 b 0
  expect eq c 52
  n = call uw_itoa b 0 -305
  expect eq n 4
  c = ld8 b 0
  expect eq c 45
  n = call uw_qtoa b 0 1250 2
  expect eq n 5
  c = ld8 b 2
  expect eq c 46
  n = call uw_qtoa b 0 5 2
  expect eq n 4
  c = ld8 b 2
  expect eq c 48
  v = call uw_atoi b 1
  expect eq v 0
endtest

test uw_text
  a = static UB
  b = static UC
  for i 0 5
    c = add 72 i
    st8 a i c
  end
  call uw_copy b 0 a 5
  e = call uw_eq a 5 b 5
  expect eq e 1
  st8 b 4 90
  e = call uw_eq a 5 b 5
  expect eq e 0
  m = static UC
  st8 m 0 106
  st8 m 1 107
  f = call uw_find a 5 m 2
  expect eq f 1
  st8 m 1 33
  f = call uw_find a 5 m 2
  expect eq f 0
  f = call uw_find a 5 m 0
  expect eq f 1
endtest
