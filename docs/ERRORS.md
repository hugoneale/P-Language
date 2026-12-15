# Error and bug reporting modes

P-Type reports every problem, at compile time and at run time, with a stable error code, the original file and line, and as much extra detail as you ask for. You pick the detail with one setting, so an AI tool loop can ask for a lot, a CI log for a little, and a release build for almost nothing.

## Levels

| level | you get | typical use |
|---|---|---|
| `off` | nothing printed, exit code only | scripts, release |
| `min` | one line: `CODE file:line message` | CI logs, release default |
| `normal` | + the source line, hint ("did you mean"), the usual fixes for this code | humans |
| `verbose` | + the values of every variable the failing statement used, the buffer bounds, the call stack with source lines, grammar of the statement, surrounding lines (dev and test default) | AI debugging loop |
| `forensic` | + every local of every frame, the last 25 executed lines, the IR around the fault, a hex window around the buffer index | hard bugs, bug bundles |

## Formats
`text` (default), `json` (indented), `ai` (one compact JSON object on one line; stable keys: `ok code file line fn message source fixes values bounds stack`). Use `ai` for tools.

## Modes
`--mode dev|test|release`. `dev` and `test` default to `verbose` and keep `dassert`; `release` defaults to `min` and removes `dassert` lines.

## How to configure (strongest first)
1. command line: `--report LEVEL --format FMT --mode MODE`
2. environment: `P_REPORT`, `P_FORMAT`, `P_MODE`
3. in the source: `pragma report forensic`
4. `p.toml`: `[build] mode = "release"` and `[report] level = "normal"`
5. the mode default

## Compile-time example
```text
$ p check bad.p --report verbose
error[E-UNKNOWN-NAME]: unknown value 'xx' (did you mean 'x'?)
  --> bad.p:2
   |
  2| ret xx
   |
  hint: did you mean 'x'?
  statement form: ret VALUE
  context: ...
```
Errors inside preprocessed code (modules, macros, structs, switch) are mapped back to the file and line you wrote.

## Run-time example
```text
$ p run t.p dv 7 0 --report verbose
trap[E-DIV0]: divide by zero
  --> t.p:6  in fn dv
 6| y = udiv a b
  why: divisor is 0
  values: a=7, b=0
  call stack (innermost first):
    dv  t.p:6   y = udiv a b
```
Native code runs in a separate process. If it traps (the CPU stops it with an illegal instruction), the same call is replayed in the checked VM, which knows the exact cause, and that report is printed. You get the same report on every target, and the CLI never dies with the program.

## Tools
- `p explain E-BOUNDS-LOAD` : what it means and the usual fixes. `p codes` lists all.
- `p bundle FILE FN ARGS... -o bug.json` : source, arguments, forensic report and the command to replay it. Attach it to a bug report; an AI can reproduce it exactly.

## Codes
`E-BOUNDS-LOAD E-BOUNDS-STORE E-SLICE E-DIV0 E-ASSERT E-TRAP E-STACK E-FTOI E-FUEL E-NATIVE-TRAP E-NESTED E-UNKNOWN-NAME E-TYPE-BUF E-ARITY E-CAPS E-NO-RET E-SLOTS E-BUF-SLOT E-SYNTAX E-MODULE E-GENERIC`.

## Honest limits
Names of locals are recovered from declarations by line, so a slot reused in two scopes can show the later name. Native trap replay needs the function to be deterministic and its host imports available (programs that use host imports are run on the VM). The checked VM is slow (it is a reference interpreter), so replays of long runs are limited by a 10-million-instruction budget (E-FUEL).
