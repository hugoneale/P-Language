#!/usr/bin/env python3
"""AArch64 backend tests under QEMU user-mode: same programs, same answers as the portable VM.
Needs: qemu-user, gcc-aarch64-linux-gnu.   Run: python3 test_a64.py"""
import os, sys, subprocess, random, struct, tempfile, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE) if os.path.basename(HERE) == 'tests' else HERE
sys.path.insert(0, os.path.join(HERE, '..', 'compiler'))
from pcore import *
import pa64
TMP = tempfile.mkdtemp()
subprocess.check_call(['aarch64-linux-gnu-gcc', '-O1', '-static', '-o', f'{TMP}/h', f'{ROOT}/compiler/a64/harness.c'])
fails = 0
def check(name, ok, extra=''):
    global fails
    print(('PASS ' if ok else 'FAIL ') + name + (' ' + extra if extra else '')); fails += (not ok)

class A64:
    def __init__(self, mod):
        info = verify(mod)
        self.mod = mod
        self.code, self.offs = pa64.compile_module(mod, info, stack_limit=0)
        self.patches = list(pa64.compile_module.patches)
        open(f'{TMP}/m.bin', 'wb').write(self.code)
    def call(self, name, *args):
        a = [('@' + bytes(x).hex()) if isinstance(x, (bytes, bytearray)) else str(x) for x in args]
        env = dict(os.environ, PITH_PATCH=','.join(map(str, self.patches)))
        r = subprocess.run(['qemu-aarch64', f'{TMP}/h', f'{TMP}/m.bin', str(self.offs[name])] + a, capture_output=True, text=True, env=env)
        if 'RET' not in r.stdout:
            return None, None, r.returncode, r.stderr
        lines = r.stdout.split('\n')
        ret = int(lines[0].split()[1]); bufs = [bytes.fromhex(l.split()[1]) if len(l.split()) > 1 else b'' for l in lines[1:] if l.startswith('BUF')]
        return ret, bufs, 0, ''

def vm(mod, name, *args):
    vargs = [Buf(bytearray(x)) if isinstance(x, (bytes, bytearray)) else x & M64 for x in args]
    r = run_vm(mod, name, vargs)
    return (r or 0) & M64, [bytes(v.mem) for v in vargs if isinstance(v, Buf)]

core = decode(encode(parse(open(f'{ROOT}/examples/core.p').read()))); verify(core)
a = A64(core)
rnd = random.Random(11); data = bytearray(rnd.randrange(256) for _ in range(64))
cases = [('fib', (10,)), ('fib', (60,)), ('fact', (15,)), ('gcd', (1071, 462)), ('fnv1a', (data,)), ('sum64', (data,)),
         ('sum_sub', (data, 5, 20)), ('calls_in_loop', (18,)), ('sdiv', (-7, 2)), ('sdiv', (7, -2)), ('sdiv', (-2**63, -1)),
         ('srem', (-7, 2)), ('srem', (-2**63, -1)), ('sar_mix', (-12345, 3)), ('sar_mix', (12345, 63)), ('fill', (bytearray(16), 7))]
bad = []
for n, args in cases:
    args = tuple(s64(x) if isinstance(x, int) else x for x in args)
    ret, bufs, rc, err = a.call(n, *args)
    exp, ebufs = vm(core, n, *args)
    if ret is None or (core.funcs[core.func(n)].ret == 'i' and ret != exp) or bufs != ebufs: bad.append((n, args, ret, exp, rc))
check(f'AArch64 vs VM on {len(cases)} core cases (recursion, loops, bufs, signed division edge cases)', not bad, str(bad[:2]))
def traps(name, *args):
    ret, _, rc, err = a.call(name, *args); return ret is None
check('aarch64: out-of-bounds load traps', traps('oob', bytearray(10)))
check('aarch64: in-range access does not trap', not traps('oob', bytearray(101)))
check('aarch64: slice past the end traps', traps('sum_sub', bytes(data), 60, 10))
check('aarch64: divide by zero traps', traps('sdiv', 1, 0))
check('aarch64: stale bounds fact does not skip a check', traps('tricky', bytearray(10)))
check('aarch64: runaway recursion traps at the stack limit', traps('forever', 1))

# fuzz: random programs (ints only), VM vs AArch64
sys.path.insert(0, os.path.join(HERE, '..', 'compiler'))
src = open(f'{HERE}/test_core.py').read()
ns = {}
exec(src[src.index('def gen_prog'):src.index('fr = random.Random(2024)')], {'random': random}, ns)
fr = random.Random(77); bad = n = 0
for _ in range(25):
    s = ns['gen_prog'](fr, fr.randrange(6, 18))
    m = decode(encode(parse(s))); verify(m)
    A = A64(m)
    for _ in range(3):
        x = (fr.randrange(-2**63, 2**63), fr.randrange(-2**63, 2**63))
        ret, _, rc, err = A.call('f', *x); exp, _ = vm(m, 'f', *x); n += 1
        if ret != exp: bad += 1; print('MISMATCH', x, ret, exp, err[:100]); break
check(f'aarch64 fuzz: {n} random-program runs (up to 23 live values, all ops) agree with the VM', bad == 0)

# real-world kernels
bm = decode(encode(parse(open(f'{ROOT}/examples/bench3.p').read()))); verify(bm)
b = A64(bm)
Kc = [int(x, 16) for x in open(f'{ROOT}/examples/sha256_k.txt').read().split(',')]
Hc = [int(x, 16) for x in open(f'{ROOT}/examples/sha256_h.txt').read().split(',')]
ctx = bytearray(struct.pack('<136I', *(Hc + [0] * 64 + Kc)))
blk = bytearray(b'abc' + b'\x80' + b'\0' * 52 + struct.pack('>Q', 24))
_, bufs, _, _ = b.call('sha256', ctx, blk)
dig = ''.join(f'{x:08x}' for x in struct.unpack('<8I', bufs[0][:32]))
check('aarch64: SHA-256("abc") known answer', dig == 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad')
arr = bytearray(struct.pack('<2000Q', *[rnd.randrange(2**40) for _ in range(2000)]))
ref = sorted(struct.unpack('<2000Q', bytes(arr)))
_, bufs, _, _ = b.call('qsort', arr, 0, 1999)
check('aarch64: quicksort sorts 2000 u64', list(struct.unpack('<2000Q', bufs[0])) == ref)
n = 8; vals = [rnd.randrange(1000) for _ in range(2 * n * n)] + [0] * (n * n)
_, bufs, _, _ = b.call('matmul', bytearray(struct.pack(f'<{3*n*n}Q', *vals)), n)
got = struct.unpack(f'<{3*n*n}Q', bufs[0])[2 * n * n:]
exp = [sum(vals[i * n + k] * vals[n * n + k * n + j] for k in range(n)) & M64 for i in range(n) for j in range(n)]
check('aarch64: matmul 8x8 matches Python', list(got) == exp)
fm = decode(encode(parse(open(f'{ROOT}/examples/float.p').read()))); verify(fm)
fa = A64(fm)
fb = lambda x: struct.unpack('<Q', struct.pack('<d', x))[0]
fbad = []
fvals = [0.0, -0.0, 1.0, -1.5, 2.5, 1e300, -1e300, 5e-324, float('inf'), float('-inf'), 2.0**63, 2.0**62, 7.25] + [rnd.uniform(-1e5, 1e5) for _ in range(12)]
for fn, na in (('fops', 2), ('area', 1), ('cmp', 2), ('trunc', 1)):
    for _ in range(40):
        args = [fb(rnd.choice(fvals)) for _ in range(na)]
        ret, _, rc, _e = fa.call(fn, *[s64(x) for x in args])
        try: exp = run_vm(fm, fn, args) & M64; trapped = False
        except PTrap: trapped = True
        if trapped != (ret is None) or (not trapped and (ret & M64) != exp): fbad.append((fn, args, ret, exp if not trapped else 'trap'))
for n_ in (0, 1, 300, 123456):
    ret, *_r = fa.call('conv', n_); 
    if ret != run_vm(fm, 'conv', [n_]): fbad.append(('conv', n_))
check('aarch64: f64 ops (add/sub/mul/div/sqrt/itof/ftoi/compare) match VM incl. traps', not fbad, str(fbad[:2]))
print('size: aarch64', len(b.code), 'bytes for the 10 benchmark functions')
shutil.rmtree(TMP)
print('\nfailures:', fails); sys.exit(1 if fails else 0)
