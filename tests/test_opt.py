"""The new optimisations against the reference VM, on programs written to hit them.

1. Accumulator recursion (popt.accumulate): random recursive functions of the shape it rewrites, with
   early returns, several ops (add mul xor or and) and both operand orders. The rewritten code must give the
   same result as the unoptimised program in the VM, and natively.
2. Register sharing (px86 liveness): random loop nests with many short-lived temporaries and reused names,
   so registers are shared; native code must match the VM bit for bit.
3. Fused loop exits and aligned functions are covered by both, since every loop exits through them.
COUNT=n sets the number of programs per part (default 300).
"""
import os, sys, random
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'compiler')); sys.path.insert(0, HERE)
from pcore import *
import popt
import importlib.util
spec = importlib.util.spec_from_file_location('stress_h', os.path.join(HERE, 'stress.py'))
src = open(os.path.join(HERE, 'stress.py')).read()
helpers = src[:src.index('# ---- A')] if '# ---- A' in src else src[:src.index('def int_only')]
ns = {'__file__': os.path.join(HERE, 'stress.py')}
exec(compile(helpers.replace('SECS = float(sys.argv[1]) if len(sys.argv) > 1 else 40', 'SECS = 0'), 'stress_helpers', 'exec'), ns)
run_native_forked = ns['run_native_forked']
N = int(os.environ.get('COUNT', 300))
OPS = ['add', 'sub', 'mul', 'xor', 'or', 'and', 'shl', 'shr', 'sar']
ok = rewritten = 0

def check(c, what, s=''):
    global ok
    if not c:
        print('FAIL:', what); print(s); sys.exit(1)
    ok += 1

def gen_accum(r):
    op = r.choice(list(popt.ACC_OPS))
    K = r.randrange(1, 4)
    L = []
    L.append('fn f a:i64 b:i64 -> i64')
    L.append(f'  if {r.choice(["lt", "le"])} a {K}')
    L.append(f'    r = {r.choice(OPS)} b {r.randrange(-9, 9)}')
    L.append('    ret r')
    L.append('  end')
    if r.random() < 0.4:
        L += [f'  if eq b {r.randrange(0, 5)}', f'    q = {r.choice(OPS)} a {r.randrange(1, 9)}', '    ret q', '  end']
    L.append(f'  t = {r.choice(OPS)} a b')
    L.append(f'  u = sub a {r.randrange(1, 3)}')
    if r.random() < 0.6:
        L.append(f'  y = call f u t')
    else:
        L.append(f'  y = {r.choice(OPS)} t {r.randrange(-50, 50)}')
    L.append(f'  w = sub a {r.randrange(1, 4)}')
    L.append(f'  v = {r.choice(OPS)} b {r.randrange(1, 7)}')
    L.append('  x = call f w v')
    L.append(f'  z = {op} ' + ('y x' if r.random() < 0.5 else 'x y'))
    L.append('  ret z')
    L.append('endfn')
    return '\n'.join(L) + '\n'

def gen_loops(r):
    nv = r.randrange(8, 15)
    V = [f'v{i}' for i in range(nv)]
    L = ['fn f a:i64 b:i64 -> i64']
    for i, v in enumerate(V):
        L.append(f'  {v} = {r.choice(["a", "b", str(r.randrange(-100, 100))])}')
    depth = 0
    def stmt(ind):
        d = r.choice(V); op = r.choice(OPS)
        x = r.choice(V + ['a', 'b']); y = r.choice(V + [str(r.randrange(-64, 64))])
        if op in ('shl', 'shr', 'sar'): y = str(r.randrange(0, 63))
        return f'{ind}{d} = {op} {x} {y}'
    def block(ind, d, nest=0):
        out = []
        for _ in range(r.randrange(2, 7)):
            c = r.random()
            if c < 0.18 and d < 3:
                iv = f'i{d}'
                out.append(f'{ind}for {iv} 0 {r.randrange(1, 6)}')
                out.append(f'{ind}  t{d} = add {iv} {r.choice(V)}')
                out.append(f'{ind}  {r.choice(V)} = xor {r.choice(V)} t{d}')
                out += block(ind + '  ', d + 1, nest + 1)
                out.append(f'{ind}end')
            elif c < 0.3 and nest < 4:
                out.append(f'{ind}if {r.choice(["lt", "ne", "ugt", "eq"])} {r.choice(V)} {r.choice(V)}')
                out += block(ind + '  ', d, nest + 1)
                if r.random() < 0.4:
                    out.append(f'{ind}else'); out += block(ind + '  ', d, nest + 1)
                out.append(f'{ind}end')
            elif c < 0.36 and d > 0:
                out.append(f'{ind}if eq {r.choice(V)} {r.randrange(0, 4)}'); out.append(f'{ind}  break'); out.append(f'{ind}end')
            elif c < 0.42:
                tn = f'w{r.randrange(3)}'                        # short-lived temporaries with reused names
                out.append(f'{ind}{tn} = {r.choice(OPS[:6])} {r.choice(V)} {r.randrange(1, 99)}')
                out.append(f'{ind}{r.choice(V)} = add {r.choice(V)} {tn}')
            else:
                out.append(stmt(ind))
        return out
    L += block('  ', 0)
    acc = V[0]
    L += [f'  s = {acc}'] + [f'  s = xor s {v}' for v in V[1:]] + ['  ret s', 'endfn']
    return '\n'.join(L) + '\n'

def compare(s, args_gen, r, tag):
    global rewritten
    try:
        m = decode(encode(parse(s))); verify(m)
    except PError:
        return False
    o = popt.optimize(m)
    if tag == 'accum' and any(i[0] == 'loop' for i in o.funcs[0].body): rewritten += 1
    info = verify(o)
    for _ in range(3):
        a = args_gen(r)
        try: v = run_vm(m, 'f', a, fuel=2_000_000, depth_limit=200)
        except PTrap: continue
        except RecursionError: continue
        res = run_native_forked(o, info, 'f', a, timeout=5)
        check(res == ('ok', v & M64), f'{tag}: native {res} != VM {v & M64} for args {a}', s)
    return True

r = random.Random(77)
done = 0
while done < N:
    if compare(gen_accum(r), lambda r: [r.randrange(0, 16), r.randrange(-2**40, 2**40) & M64], r, 'accum'): done += 1
check(rewritten > N // 2, f'the rewrite applied ({rewritten} of {N})')
done = 0
while done < N:
    if compare(gen_loops(r), lambda r: [r.randrange(-2**63, 2**63) & M64 for _ in range(2)], r, 'loops'): done += 1
print(f'opt: {ok} checks ok ({rewritten} accumulator rewrites, {N} loop nests)')
