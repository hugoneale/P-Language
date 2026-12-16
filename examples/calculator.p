; P-Type Calculator — arithmetic is implemented in P-Type, UI in dP.
; Build: bin/p dp examples/calculator.p -o calculator.html
; Tests: bin/p test examples/calculator.p

fn calc_add_f64 a:i64 b:i64 -> i64
  r = fadd a b
  ret r
endfn

fn calc_sub_f64 a:i64 b:i64 -> i64
  r = fsub a b
  ret r
endfn

fn calc_mul_f64 a:i64 b:i64 -> i64
  r = fmul a b
  ret r
endfn

fn calc_div_f64 a:i64 b:i64 -> i64
  r = fdiv a b
  ret r
endfn

fn calc_sqrt_f64 a:i64 -> i64
  r = fsqrt a
  ret r
endfn

fn calc_neg_f64 a:i64 -> i64
  r = fsub 0.0 a
  ret r
endfn

fn calc_abs_f64 a:i64 -> i64
  r = and a 0x7fffffffffffffff
  ret r
endfn

fn calc_percent_f64 a:i64 -> i64
  r = fdiv a 100.0
  ret r
endfn

fn calc_recip_f64 a:i64 -> i64
  r = fdiv 1.0 a
  ret r
endfn

fn calc_square_f64 a:i64 -> i64
  r = fmul a a
  ret r
endfn

test calculator_add
  r = call calc_add_f64 2.5 3.5
  expect eq r 0x4018000000000000
endtest

test calculator_subtract
  r = call calc_sub_f64 9.0 4.0
  expect eq r 0x4014000000000000
endtest

test calculator_multiply
  r = call calc_mul_f64 1.5 4.0
  expect eq r 0x4018000000000000
endtest

test calculator_divide
  r = call calc_div_f64 9.0 3.0
  expect eq r 0x4008000000000000
endtest

test calculator_square_root
  r = call calc_sqrt_f64 81.0
  expect eq r 0x4022000000000000
endtest

test calculator_percent
  r = call calc_percent_f64 25.0
  expect eq r 0x3fd0000000000000
endtest

test calculator_reciprocal
  r = call calc_recip_f64 4.0
  expect eq r 0x3fd0000000000000
endtest

test calculator_square
  r = call calc_square_f64 3.0
  expect eq r 0x4022000000000000
endtest

design
:root {
  --bg: #090F1C;
  --fg: #EEF2FF;
  --primary: #7FDCFF;
  --secondary: #18253A;
}

col.page { width: 100%; min-height: 100vh; align: center; justify: center; padding: 24; bg: var(--bg); color: var(--fg); }
col.calculator { width: 360; max-width: 100%; padding: 20; gap: 14; bg: #111B2D; radius: 24; border: 1 #263954; }
.row.brand { direction: row; align: center; justify: between; gap: 8; }
.brand-name { size: 13; weight: 700; color: #7FDCFF; }
.brand-version { size: 11; color: #8293AD; }
.col.screen { width: 100%; min-height: 112; padding: 14; gap: 8; bg: #0A1220; radius: 16; border: 1 #263954; justify: end; }
.expression { size: 13; color: #8FA3C0; text-align: right; }
.display { size: 36; weight: 600; color: #F4F7FF; text-align: right; }
.error { size: 13; color: #FF8E8E; text-align: right; }
.keypad { gap: 8; }
.key-row { direction: row; gap: 8; }
.key { grow: 1; height: 54; radius: 13; bg: #1B2940; color: #EAF0FF; size: 18; weight: 600; }
.key:hover { opacity: 0.82; }
.key.utility { bg: #263750; color: #BFD0E8; size: 15; }
.key.operator { bg: #183A58; color: #8DDBFF; }
.key.equals { bg: #FF9F43; color: #111827; weight: 800; }
.footer { size: 10; color: #71839D; text-align: center; }

state display = "0"
state stored = 0
state pending = ""
state expression = ""
state fresh = true
state has_dot = false
state error = ""

fn input_digit(k) {
  if error != "" { display = "0"; error = "" }
  if fresh {
    display = k
    fresh = false
    has_dot = false
  } else {
    if display == "0" { display = k }
    else { display = display + k }
  }
}

fn input_dot() {
  if error != "" { display = "0"; error = "" }
  if fresh { display = "0."; fresh = false; has_dot = true }
  else { if !has_dot { display = display + "."; has_dot = true } }
}

fn clear_all() {
  display = "0"
  stored = 0
  pending = ""
  expression = ""
  fresh = true
  has_dot = false
  error = ""
}

fn clear_entry() {
  display = "0"
  fresh = true
  has_dot = false
  error = ""
}

fn backspace() {
  if error != "" { clear_entry() }
  else {
    if !fresh {
      if len(display) <= 1 { display = "0"; fresh = true }
      else { display = "0"; fresh = true }
    }
  }
}

fn choose(op) {
  if pending != "" && !fresh { calculate() }
  stored = display * 1
  pending = op
  expression = display + " " + op
  fresh = true
  has_dot = false
  error = ""
}

fn calculate() {
  current = display * 1
  if pending == "/" && current == 0 {
    display = "Cannot divide by zero"
    error = "Math error"
  } else {
    if pending == "+" { result = calc_add_f64(stored, current) }
    else {
      if pending == "-" { result = calc_sub_f64(stored, current) }
      else {
        if pending == "×" { result = calc_mul_f64(stored, current) }
        else { if pending == "/" { result = calc_div_f64(stored, current) } else { result = current } }
      }
    }
    expression = str(stored) + " " + pending + " " + str(current) + " ="
    display = str(result)
    stored = result
    pending = ""
    fresh = true
    has_dot = false
  }
}

fn unary(op) {
  x = display * 1
  if op == "√" { result = calc_sqrt_f64(x) }
  else {
    if op == "x²" { result = calc_square_f64(x) }
    else {
      if op == "1/x" { result = calc_recip_f64(x) }
      else {
        if op == "%" { result = calc_percent_f64(x) }
        else { result = calc_neg_f64(x) }
      }
    }
  }
  expression = op + "(" + display + ")"
  display = str(result)
  fresh = true
  has_dot = false
  error = ""
}

view {
  col.page {
    col.calculator {
      row.brand {
        text.brand-name "P / TYPE"
        text.brand-version "CALCULATOR  ·  0.1"
      }
      col.screen {
        text.expression "{expression}"
        text.display "{display}"
        if error != "" { text.error "{error}" }
      }
      col.keypad {
        row.key-row {
          button.key.utility "AC" on click { clear_all() }
          button.key.utility "CE" on click { clear_entry() }
          button.key.operator "%" on click { unary("%") }
          button.key.operator "÷" on click { choose("/") }
        }
        row.key-row {
          button.key "7" on click { input_digit("7") }
          button.key "8" on click { input_digit("8") }
          button.key "9" on click { input_digit("9") }
          button.key.operator "×" on click { choose("×") }
        }
        row.key-row {
          button.key "4" on click { input_digit("4") }
          button.key "5" on click { input_digit("5") }
          button.key "6" on click { input_digit("6") }
          button.key.operator "−" on click { choose("-") }
        }
        row.key-row {
          button.key "1" on click { input_digit("1") }
          button.key "2" on click { input_digit("2") }
          button.key "3" on click { input_digit("3") }
          button.key.operator "+" on click { choose("+") }
        }
        row.key-row {
          button.key.utility "√" on click { unary("√") }
          button.key "0" on click { input_digit("0") }
          button.key "·" on click { input_dot() }
          button.key.equals "=" on click { calculate() }
        }
        row.key-row {
          button.key.utility "x²" on click { unary("x²") }
          button.key.utility "1/x" on click { unary("1/x") }
          button.key.utility "±" on click { unary("±") }
          button.key.utility "DEL" on click { backspace() }
        }
      }
      text.footer "Arithmetic runs in verified P-Type · Interface rendered by dP"
    }
  }
}
enddesign
