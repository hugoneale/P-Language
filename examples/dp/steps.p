; A P program with its UI in the same file: the design block can call P functions.
fn collatz n:i64 -> i64
  s = 0
  while ne n 1
    m = and n 1
    if eq m 1
      n = mul n 3
      n = add n 1
    else
      n = shr n 1
    end
    s = add s 1
  end
  ret s
endfn

fn square_f64 x:i64 -> i64
  r = fmul x x
  ret r
endfn

design
:root { --bg: #0D1117; --fg: #E6EDF3; --primary: #3DF2C8; --secondary: #FF6B4A; }
state n = 27
state text = "hello"
.card { padding: 16; gap: 10; bg: #161B22; radius: 14; width: 100% }
.big { size: 28; weight: 700; color: var(--primary) }
view {
  col.card {
    text.big "collatz({n}) takes {collatz(n)} steps"
    text "{n} squared is {square_f64(n)}"
    input bind=text placeholder="type here"
    text "you typed: {text}"
    row s="gap: 8" {
      button "n + 1" on click { n += 1 }
      button "n * 2" on click { n = n * 2 }
    }
  }
}
enddesign
