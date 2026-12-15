#!/usr/bin/env python3
"""dP tests: parser, cascade, runtime, layout, SVG, HTML in headless Chrome (if present), and P->JS equivalence under node (if present)."""
import os, sys, re, random, subprocess, shutil, tempfile, xml.etree.ElementTree as ET
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'compiler'))
import dp, pjs, ppre
from pcore import *
fails = 0
def check(name, ok, extra=''):
    global fails
    print(('PASS ' if ok else 'FAIL ') + name + (' ' + str(extra) if extra and not ok else '')); fails += (not ok)
def raises(src):
    try: dp.Parser(src).program(); return None
    except dp.DPError as e: return str(e)

SRC = '''
:root { --a: #111111; --b: #222222; }
state n = 0
state name = "x"
fn inc(k) { n += k }
fn twice(k) { if k > 2 { return k * 2 } return k + 100 }
box { bg: var(--a) }
.c { bg: var(--b) }
#special { bg: #abcdef }
box.c { color: #ff0000 }
view {
  box.c#special { text "hi {n}" }
  col { text.c "t"  button "go" on click { inc(2) } input bind=name }
  if n >= 4 { text "big" } else { text "small" }
  for i in 0..n { text "row {i}" }
}'''
prog = dp.Parser(SRC).program()
rt = dp.Runtime(prog)
tree = rt.build()
check('parse: states, fns, rules, vars', len(prog.states) == 2 and 'inc' in prog.fns and len(prog.rules) == 4 and prog.vars['--a'] == '#111111')
node = rt.find(tree, id='special')[0]
st = dp.computed(node, [tree], prog, 480)
check('cascade: id beats class beats tag; var() resolved', st['bg'] == '#abcdef' and st['color'] == '#ff0000')
t_node = rt.find(tree, text='t')[0]
check('cascade: class rule applies to text.c', dp.computed(t_node, [tree], prog, 480)['bg'] == '#222222')
check('runtime: if/else renders "small" at n=0', rt.find(tree, text='small') and not rt.find(tree, text='big'))
btn = rt.find(tree, text='go')[0]
rt.fire(btn, 'click'); rt.fire(btn, 'click'); rt.fire(btn, 'click')
tree = rt.build()
check('runtime: click handler calls dP fn, state becomes 6', rt.S['n'] == 6.0)
check('runtime: if flips to "big"; for 0..6 gives 6 rows', rt.find(tree, text='big') and len(rt.find(tree, text='row 5')) == 1 and len(rt.find(tree, text='row 6')) == 0)
check('runtime: string interpolation of numbers prints integers', rt.find(tree, text='hi 6'))
inp = rt.find(tree, tag='input')[0]; rt.fire(inp, 'input', 'bob')
check('runtime: input bind writes state', rt.S['name'] == 'bob')
check('runtime: fn with return and early branch', rt.callfn('twice', [5.0]) == 10.0 and rt.callfn('twice', [1.0]) == 101.0)
for bad, frag in [('state = 3', 'expected'), ('view { box { text "a {1 +}" } }', 'expression'), ('box { bg red }', 'expected'), ('view { box ', 'expected')]:
    e = raises(bad); check(f'error with line number: {bad[:22]!r}', e is not None and e.startswith('line '), e)
try: dp.Runtime(dp.Parser('view { text "{nope}" }').program()).build(); ok = False
except dp.DPError as e: ok = 'unknown name' in str(e)
check('unknown name is reported with a fix hint', ok)

# layout
LS = '''.row { direction: row; width: 400; gap: 10; padding: 10; justify: between }
.g { grow: 1; height: 20; bg: #ff0000 }
.f { width: 50; height: 20; bg: #00ff00 }
view { row.row { box.f box.g box.g } }'''
p2 = dp.Parser(LS).program(); r2 = dp.Runtime(p2); svg = dp.to_svg(p2, r2, 400)
rects = [(float(r.get('x') or 0), float(r.get('width')), r.get('fill')) for r in ET.fromstring(svg).iter('{http://www.w3.org/2000/svg}rect')]
fixed = [r for r in rects if r[2] == '#00ff00'][0]; grows = [r for r in rects if r[2] == '#ff0000']
check('layout: row with two grow children splits free space equally', len(grows) == 2 and abs(grows[0][1] - grows[1][1]) < 0.01 and abs(fixed[1] + 2 * grows[0][1] + 2 * 10 + 2 * 10 - 400) < 0.5, (fixed, grows))
check('layout: children stay inside the parent', all(r[0] >= 10 - 1e-6 and r[0] + r[1] <= 390 + 1e-6 for r in rects if r[2] in ('#00ff00', '#ff0000')))
p3 = dp.Parser('.r{direction:row;width:300;justify:between} .b{width:40;height:10;bg:#123456} view{box.r{box.b box.b box.b}}').program()
xs = sorted(float(r.get('x')) for r in ET.fromstring(dp.to_svg(p3, dp.Runtime(p3), 300)).iter('{http://www.w3.org/2000/svg}rect') if r.get('fill') == '#123456')
check('layout: justify between puts first at 0 and last flush right', abs(xs[0]) < 1e-6 and abs(xs[2] + 40 - 300) < 1e-6 and abs((xs[1] - xs[0]) - (xs[2] - xs[1])) < 1e-6, xs)
p4 = dp.Parser('.x { bg: #ff0000; width: 10; height: 10 } @media (max-width: 400) { .x { bg: #00ff00 } } view { box.x }').program()
fill = lambda w: [r.get('fill') for r in ET.fromstring(dp.to_svg(p4, dp.Runtime(p4), w)).iter('{http://www.w3.org/2000/svg}rect')][1]
check('@media (max-width) switches rules by width', fill(300) == '#00ff00' and fill(800) == '#ff0000')
for f in ('counter.dp', 'steps.p'):
    prog, pmod = dp.load(os.path.join(ROOT, 'examples/dp', f)); s = dp.to_svg(prog, dp.Runtime(prog, pmod), 480)
    ET.fromstring(s); check(f'examples/dp/{f}: SVG is well-formed XML and non-trivial', len(s) > 800)

# P -> JS equivalence under node
if shutil.which('node'):
    src = open(os.path.join(ROOT, 'std/math.p')).read() + '''
fn mix a:i64 b:i64 -> i64
  x = mul a 2654435761
  y = rotl32 b 7
  z = xor x y
  w = popcnt z
  v = sar a 3
  u = add w v
  t = udiv u 7
  r = rem a 13
  s = sub t r
  ret s
endfn
fn fl_f64 x:i64 -> i64
  a = fmul x 1.5
  b = fadd a 0.25
  c = fsqrt b
  ret c
endfn
'''
    m = decode(encode(parse(src))); verify(m)
    R = random.Random(3); calls = []
    for _ in range(80):
        calls += [('gcd', [R.randrange(1, 10**9), R.randrange(1, 10**9)]), ('isqrt', [R.randrange(0, 10**12)]), ('mix', [R.randrange(0, 2**40), R.randrange(0, 2**40)]),
                  ('powmod', [R.randrange(2**30), R.randrange(2**30), R.randrange(1, 2**31)]), ('mix', [R.randrange(-2**40, 0), R.randrange(0, 5)])]
    fl = [R.uniform(0, 1e6) for _ in range(40)]
    js = pjs.module_js(m) + '\nconst out=[];\n' + ''.join(f'out.push(P.{n}({",".join(map(str, a))}));\n' for n, a in calls) + ''.join(f'out.push(P.fl_f64({x!r}));\n' for x in fl) + 'console.log(JSON.stringify(out))'
    tmp = tempfile.mkdtemp(); open(tmp + '/t.js', 'w').write(js)
    res = eval(subprocess.check_output(['node', tmp + '/t.js']).decode())
    import struct
    bad = 0
    for (n, a), v in zip(calls, res):
        exp = s64(run_vm(m, n, [x & M64 for x in a]))
        if abs(v - exp) > abs(exp) * 1e-12 + 1: bad += 1
    for x, v in zip(fl, res[len(calls):]):
        exp = struct.unpack('<d', struct.pack('<Q', run_vm(m, 'fl_f64', [struct.unpack('<Q', struct.pack('<d', x))[0]])))[0]
        if v != exp: bad += 1
    check(f'P compiled to JS agrees with the P VM on {len(calls) + len(fl)} calls (ints, signed ops, rotates, popcnt, f64)', bad == 0, bad)
    shutil.rmtree(tmp)
else: print('SKIP node not installed')

# the whole page in a real browser
chrome = shutil.which('google-chrome') or shutil.which('chromium') or shutil.which('chromium-browser')
if chrome:
    prog, pmod = dp.load(os.path.join(ROOT, 'examples/dp/steps.p'))
    page = dp.to_html(prog, pmod).replace('update();\n</script>', 'update();\ndocument.querySelectorAll("button")[0].click();const i=document.querySelector("input");i.value="abc";i.dispatchEvent(new Event("input"));\n</script>')
    tmp = tempfile.mkdtemp(); open(tmp + '/a.html', 'w').write(page)
    out = subprocess.run([chrome, '--headless=new', '--no-sandbox', '--disable-gpu', '--dump-dom', f'file://{tmp}/a.html'], capture_output=True, text=True, timeout=60).stdout
    body = re.sub(r'<script>.*?</script>|<style>.*?</style>', '', out, flags=re.S)
    check('browser: P function collatz(28)=18 shown after a click', 'collatz(28) takes 18 steps' in body)
    check('browser: f64 P function square_f64(28)=784', '28 squared is 784' in body)
    check('browser: input binding updates text', 'you typed: abc' in body)
    shutil.rmtree(tmp)
else: print('SKIP chrome not installed')
print('\nfailures:', fails); sys.exit(1 if fails else 0)
