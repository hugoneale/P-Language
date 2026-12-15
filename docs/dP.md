# P-Type (dP): the design language

dP is the design language of P-Type. It gives you what CSS and JavaScript give a web page, inside the same language and the same toolchain as your systems code, and it is small enough for an AI to hold in its head (about 700 tokens, see the end).

One dP source produces:
1. a **self-contained HTML page** (real CSS, real JavaScript, no framework, no network),
2. a **static SVG snapshot** laid out by dP's own layout engine (useful for tests, docs and for a kernel with no browser),
3. a **runtime** you can drive from tests (`Runtime.fire`, `Runtime.find`).

```text
p dp app.dp -o app.html            # web page
p dp app.dp -o app.svg --width 480 # snapshot;  --set count=7 sets state;  --hover ID
p dp app.p  -o app.html            # dP block embedded in a P file (between design and enddesign)
```

## A complete example
```dp
:root { --bg: #F7F8FA; --fg: #1B2230; --primary: #FF7A1A; --secondary: #1B2230; }

state count = 0
fn bump(n) { count += n }

.card  { bg: #FFFFFF; radius: 16; padding: 20; gap: 12 }
.title { size: 24; weight: 700; color: var(--primary) }
.btn   { bg: var(--primary); color: var(--bg); padding: 10 20; radius: 10 }
.btn:hover { opacity: 0.85 }
@media (max-width: 400) { .card { padding: 12 } }

view {
  col.card {
    text.title "Clicked {count} times"
    progress value=(count) max=10
    row s="gap: 8" {
      button.btn "+1" on click { bump(1) }
      button.btn "Reset" on click { count = 0 }
    }
    if count >= 5 { text "That is a lot of clicking" }
  }
}
```

## Top-level items
| item | meaning |
|---|---|
| `:root { --name: value; }` | theme variables; use as `var(--name)` in any value |
| `state NAME = EXPR` | reactive state. Any assignment re-renders the view |
| `fn NAME(a, b) { ... }` | script function; may `return`; assigns to state by name |
| `link "file.p"` | make the P-Type functions of a file callable (not needed inside a `.p` file) |
| `SELECTOR { prop: value; ... }` | style rule |
| `@media (max-width: N) { rules }` | also `min-width` |
| `view { nodes }` | the UI tree |

## Elements
`box` `col` (column) `row` `text` `button` `input` `progress` `divider` `spacer`. Write `tag.class1.class2#id`. After the tag, in any order: attributes `name=value` (value is a string, a number, or `(expression)`), a text string or `(expression)`, `on EVENT { statements }` handlers (`click input change hover focus blur key`), and `{ children }`. `if EXPR { nodes } else { nodes }` and `for i in 0..N { nodes }` (or `for i in N`) are nodes too. Strings interpolate: `"Hello {name}, {count * 2}"`.

`input bind=NAME` two-way binds a state variable. `progress value=(x) max=N` draws a bar.

## Selectors and cascade
`tag`, `.class`, `#id`, `:hover`, `:active`, descendant `a b`, child `a > b`, lists `a, b`. Specificity is the CSS rule (id 100, class and pseudo 10, tag 1); later rules win ties; an element's `s="prop: value; ..."` beats all rules.

## Properties (short and CSS names both work)
| property | values |
|---|---|
| `direction` (`flex-direction`) | `row` or `column` |
| `gap`, `padding`, `margin` | numbers (px); padding and margin take 1 to 4 values like CSS |
| `width`, `height` | number, `NN%`, or `auto` |
| `grow` (`flex-grow`) | share of free space |
| `align` (`align-items`) | `stretch` (default), `start`, `center`, `end` |
| `justify` (`justify-content`) | `start`, `center`, `end`, `between`, `around` |
| `bg` (`background`) | colour |
| `color` | text colour, inherited |
| `radius` (`border-radius`) | number |
| `border` | `WIDTH COLOUR` |
| `size` (`font-size`), `weight`, `text-align`, `opacity` | as CSS |
| `display: none` | hides |

In the HTML output unknown properties pass straight through to CSS, so the whole of CSS is still available there; the SVG snapshot understands the table above.

## Script
Expressions: numbers, strings, `true false`, `+ - * / %`, comparisons, `&& || !`, `a ? b : c`, calls. Builtins: `min max abs floor ceil round sqrt str len int clamp pad`. Statements: `x = e`, `x += e` (also `-= *= /=`), `if e { } else { }`, `return e`, and calls. A name is state if declared with `state`, otherwise a local.

Numbers are doubles (like JavaScript). `+` with a string concatenates.

## Calling P-Type from dP
Any P-Type function with integer parameters can be called from a handler or an expression. In a browser it runs as **compiled JavaScript produced from the P-Type function itself** (BigInt arithmetic, identical results to the P-Type VM; tested on 440 random calls). Functions named `*_f64` receive and return real numbers. Functions that take a `buf`, use host calls or hold capabilities are not available in dP and are reported at build time.

```text
fn collatz n:i64 -> i64 ... endfn           ; in app.p
design
state n = 27
view { text "collatz({n}) takes {collatz(n)} steps" }
enddesign
```

## What dP does not do (yet)
No text wrapping or fonts metrics in the SVG snapshot (text width is an estimate; the browser output is exact), no images, no animation or transitions, no grid layout, no accessibility tree beyond what the browser derives from the elements, no scripting beyond the language above. These are listed in `EVOLVING.md`.

## Telling an AI to write dP (about 700 tokens)
```text
You write dP. Structure: :root vars, `state x = v`, `fn f(a){...}`, rules `sel { prop: value; }`, then `view { ... }`.
Elements: box col row text button input progress divider spacer. Syntax: tag.class#id attr=value "text {expr}" on click { stmts } { children }.
Control: if EXPR { } else { }   for i in 0..N { }.  Style props: direction gap padding margin width height grow align justify bg color radius border size weight text-align opacity.
Colours only through var(--bg) var(--fg) var(--primary) var(--secondary). State changes by assignment; the view re-renders itself.
P functions can be called by name. One primary action per view. Output only dP.
```
