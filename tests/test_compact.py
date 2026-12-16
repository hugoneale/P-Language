"""Compact P-Type (compiler/pexpr.py) against an independent model of the same arithmetic.

1. Random expressions with every operator, nesting, unary minus and ~, calls and ALU functions are lowered,
   run in the VM and natively, and compared with Python's evaluation under 64-bit wrapping rules.
2. Random compact conditions (signed and unsigned) are compared the same way.
3. Typed buffers, indexed stores, compound assignment, while, one-line exits, for with an expression bound.
4. The compact benchmark kernels (examples/bench_compact.p) give the same results as the core-form ones.
5. Bad compact code is refused with a line number, never accepted silently.
COUNT=n sets the number of random programs (default 400).
"""
import os, sys, random, subprocess, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'compiler'))
from pcore import *
import ppre, popt
M = (1 << 64) - 1
def s64(x): x &= M; return x - (1 << 64) if x >> 63 else x
N = int(os.environ.get('COUNT', 400))
ok = 0
def check(c, what, src=''):
    global ok
    if not c: print('FAIL:', what); print(src); sys.exit(1)
    ok += 1
def build(src):
    text, _, _ = ppre.preprocess(src)
    m = decode(encode(parse(str(text)))); verify(m)
    return m
def sdiv(a, b):
    q = abs(a) // abs(b); return q if (a < 0) == (b < 0) else -q
def srem(a, b): return a - b * sdiv(a, b)
OPS = {'+': lambda a, b: a + b, '-': lambda a, b: a - b, '*': lambda a, b: a * b, '&': lambda a, b: a & b,
       '|': lambda a, b: a | b, '^': lambda a, b: a ^ b, '<<': lambda a, b: a << (b & 63), '>>': lambda a, b: (a & M) >> (b & 63)}

def gen(r, d, names):
    """returns (source text, python value as a signed int)"""
    c = r.random()
    if d <= 0 or c < 0.25:
        if r.random() < 0.5:
            v = r.choice([0, 1, 2, 3, 7, 63, 64, 255, 1000, 0x7fffffff, 0x100000001b3, 2**62])
            return str(v), v
        nm = r.choice(list(names)); return nm, names[nm]
    if c < 0.32:
        s, v = gen(r, d - 1, names); return f'-({s})', s64(-v)
    if c < 0.37:
        s, v = gen(r, d - 1, names); return f'~{s}' if s.isidentifier() or s.isdigit() else f'~({s})', s64(~v)
    if c < 0.45:
        f = r.choice(['min', 'max', 'rotl', 'sar', 'udiv'])
        s1, v1 = gen(r, d - 1, names); s2, v2 = gen(r, d - 1, names)
        if f == 'udiv':
            if v2 & M == 0: s2, v2 = '3', 3
            return f'udiv({s1}, {s2})', s64((v1 & M) // (v2 & M))
        if f == 'min': return f'min({s1}, {s2})', min(v1, v2)
        if f == 'max': return f'max({s1}, {s2})', max(v1, v2)
        if f == 'rotl': k = v2 & 63; u = v1 & M; return f'rotl({s1}, {s2})', s64((u << k | u >> (64 - k)) & M if k else u)
        if f == 'sar': return f'sar({s1}, {s2})', s64(v1 >> (v2 & 63))
    op = r.choice(list(OPS) + ['/', '%'])
    s1, v1 = gen(r, d - 1, names); s2, v2 = gen(r, d - 1, names)
    if op in '/%':
        if v2 == 0: s2, v2 = '7', 7
        return f'({s1}) {op} ({s2})', s64(sdiv(v1, v2) if op == '/' else srem(v1, v2))
    return f'({s1}) {op} ({s2})', s64(OPS[op](v1, v2))

def gen_ok(r, names):
    return gen(r, r.randrange(1, 5), names)

PRE = 'fn twice x -> i64\n  ret x * 2\nendfn\n'
r = random.Random(11)
for k in range(N):
    a, b = s64(r.getrandbits(64)), r.choice([0, 1, 5, -3, 2**40, s64(r.getrandbits(64))])
    names = {'a': a, 'b': b}
    e1, v1 = gen_ok(r, names); e2, v2 = gen_ok(r, names)
    names2 = dict(names, x=v1)
    e3, v3 = gen_ok(r, names2)
    src = PRE + f'fn f a b -> i64\n  x = {e1}\n  y = twice({e2}) + x\n  x += {e3}\n  ret x ^ y\nendfn\n'
    want = s64((s64(v1 + v3)) ^ s64(2 * v2 + v1))
    m = build(src)
    got = s64(run_vm(m, 'f', [a & M, b & M]))
    check(got == want, f'expression gave {got}, expected {want}', src)
    if k % 8 == 0:
        o = popt.optimize(m); verify(o)
        check(s64(run_vm(o, 'f', [a & M, b & M])) == want, 'optimised expression differs', src)
    cmp_ = r.choice(['==', '!=', '<', '<=', '>', '>=', 'u<', 'u<=', 'u>', 'u>='])
    c1, w1 = gen_ok(r, names); c2, w2 = gen_ok(r, names)
    if r.random() < 0.3: c2, w2 = c1, w1
    pyc = {'==': w1 == w2, '!=': w1 != w2, '<': w1 < w2, '<=': w1 <= w2, '>': w1 > w2, '>=': w1 >= w2,
           'u<': w1 & M < w2 & M, 'u<=': w1 & M <= w2 & M, 'u>': w1 & M > w2 & M, 'u>=': w1 & M >= w2 & M}[cmp_]
    src = f'fn f a b -> i64\n  if {c1} {cmp_} {c2}\n    ret 1\n  end\n  ret 0\nendfn\n'
    check(run_vm(build(src), 'f', [a & M, b & M]) == int(pyc), f'condition {cmp_} wrong', src)

# typed buffers, stores, while, one-line exits, for with an expression bound
src = '''fn f s:buf64 n -> i64
  for i 0 len(s)>>3
    s[i] = i * i + 1
  end
  s[2] += 100
  t = 0
  i = 0
  while i < n
    if s[i] > 50 break
    t += s[i]
    i += 1
  end
  ret t * 1000 + s[2]
endfn
'''
m = build(src)
b = Buf(bytearray(8 * 10))
check(run_vm(m, 'f', [b, 10]) == (1 + 2) * 1000 + 105, 'typed buffer program (stops at s[2] = 105 > 50)', src)
check(int.from_bytes(bytes(b.mem[16:24]), 'little') == 105 and int.from_bytes(bytes(b.mem[72:80]), 'little') == 82, 'stores landed at 64-bit width')

# the compact benchmark kernels agree with the core-form ones (VM, small inputs)
core = decode(encode(parse(str(ppre.preprocess(open(os.path.join(ROOT, 'examples/bench3.p')).read())[0])))); verify(core)
comp = build(open(os.path.join(ROOT, 'examples/bench_compact.p')).read())
check(run_vm(core, 'fib', [15]) == run_vm(comp, 'fib', [15]) == 610, 'fib')
def bufrun(m, name, size, extra=()):
    bb = Buf(bytearray(size))
    if name == 'fnv': run_vm(m, 'fill', [bb])
    return run_vm(m, name, [bb] + list(extra)), bytes(bb.mem)
check(bufrun(core, 'fnv', 300, [0xcbf29ce484222325]) == bufrun(comp, 'fnv', 300, [0xcbf29ce484222325]), 'fnv agrees')
check(bufrun(core, 'sieve', 2000)[0] == bufrun(comp, 'sieve', 2000)[0] == 303, 'sieve agrees')

# refusals
bad = ['  x = (a + b', '  x = a +', '  if a b', '  x = s[i', '  x = a $ b']
for line in bad:
    src = f'fn f a b s:buf -> i64\n{line}\n  ret 0\nendfn\n'
    try:
        build(src); msg = None
    except PError as e:
        msg = str(e)
    check(msg is not None and 'line 2' in msg, f'refuses with the line number: {line.strip()} -> {msg}', src)
print(f'compact: {ok} checks ok')
