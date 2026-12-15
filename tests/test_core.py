#!/usr/bin/env python3
"""Run:  python3 test_core.py   (needs Linux x86-64 for the native half)"""
import os, sys, ctypes, mmap, random, signal
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'compiler'))
from pcore import *
import px86

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE) if os.path.basename(HERE) == 'tests' else HERE
I = ctypes.c_int64
fails = 0

def check(name, ok, extra=''):
    global fails
    print(('PASS ' if ok else 'FAIL ') + name + (' ' + extra if extra else ''))
    fails += (not ok)

class Native:
    def __init__(self, mod, host=None, grant=None):
        info = verify(mod, grant)
        self.mod = mod
        self.keep = {n: ctypes.CFUNCTYPE(I, ctypes.c_void_p, I)(f) for n, f in (host or {}).items()}
        addrs = {n: ctypes.cast(c, ctypes.c_void_p).value for n, c in self.keep.items()}
        sp = mmap.mmap(-1, 4096, prot=7); sp[:4] = b'\x48\x89\xE0\xC3'
        cur = ctypes.CFUNCTYPE(I)(ctypes.addressof(ctypes.c_char.from_buffer(sp)))()
        self.code, self.offs = px86.compile_module(mod, info, addrs, cur - 200_000)
        self.mm = mmap.mmap(-1, (len(self.code) + 4095) // 4096 * 4096, prot=7)
        self.mm[:len(self.code)] = self.code
        self.base = ctypes.addressof(ctypes.c_char.from_buffer(self.mm))
    def fn(self, name):
        f = self.mod.funcs[self.mod.func(name)]
        at = []
        for t in f.params:
            at += [ctypes.c_void_p, I] if t == 'b' else [I]
        return ctypes.CFUNCTYPE(I, *at)(self.base + self.offs[name])
    def call(self, name, *args):
        flat = []
        for a in args:
            if isinstance(a, bytearray):
                self.hold = (ctypes.c_char * len(a)).from_buffer(a)
                flat += [ctypes.addressof(self.hold), len(a)]
            else:
                flat.append(a)
        return self.fn(name)(*flat)

def trapped(fn, *a):
    pid = os.fork()
    if pid == 0:
        try:
            fn(*a)
        finally:
            os._exit(0)
    _, status = os.waitpid(pid, 0)
    return os.WIFSIGNALED(status) and os.WTERMSIG(status) == signal.SIGILL

core_src = open(os.path.join(ROOT, 'examples/core.p')).read()
mod = parse(core_src)
verify(mod)
blob = encode(mod)
mod2 = decode(blob)
check('binary round-trips to identical IR', all(a.body == b.body and a.params == b.params for a, b in zip(mod.funcs, mod2.funcs)))
verify(mod2)
nat = Native(mod2)

# ---- differential: VM vs native
rnd = random.Random(7)
data = bytearray(rnd.randrange(256) for _ in range(64))
def both(name, *a):
    vm_args = [Buf(x) if isinstance(x, bytearray) else x for x in a]
    v = run_vm(mod2, name, vm_args)
    n = nat.call(name, *a)
    return v, n & M64
cases = [('fib', (10,)), ('fib', (60,)), ('fact', (10,)), ('fact', (20,)), ('gcd', (1071, 462)), ('gcd', (2**40, 2**20 * 3)),
         ('fnv1a', (data,)), ('fnv1a', (bytearray(),)), ('sum64', (data,)), ('sum_sub', (data, 5, 20)), ('sum_sub', (data, 0, 64)),
         ('calls_in_loop', (20,)), ('sdiv', (-7, 2)), ('sdiv', (7, -2)), ('sdiv', (-2**63, -1)), ('srem', (-7, 2)), ('srem', (7, -2)), ('srem', (-2**63, -1)),
         ('sar_mix', (-12345, 3)), ('sar_mix', (12345, 63))]
for _ in range(300):
    cases.append(('sdiv', (rnd.randrange(-2**63, 2**63), rnd.choice([rnd.randrange(-2**63, 2**63), rnd.randrange(1, 100), -1]) or 1)))
    cases.append(('sar_mix', (rnd.randrange(-2**63, 2**63), rnd.randrange(0, 200))))
    cases.append(('gcd', (rnd.randrange(1, 2**62), rnd.randrange(1, 2**62))))
bad = [(n, a) for n, a in cases if (lambda r: r[0] != r[1])(both(n, *[x if not isinstance(x, int) else s64(x) for x in a]))]
check(f'VM and native agree on {len(cases)} cases', not bad, str(bad[:2]))
check('fib(60) = 1548008755920', nat.call('fib', 60) == 1548008755920)
check('fact(20) = 2432902008176640000 (recursive native calls)', nat.call('fact', 20) == 2432902008176640000)
check('fnv1a("a") = 0xaf63dc4c8601ec8c', nat.call('fnv1a', bytearray(b'a')) & M64 == 0xaf63dc4c8601ec8c)
buf = bytearray(16); nat.call('fill', buf, 7)
check('fill writes only inside the buf', buf == bytearray([7]*16))

# ---- traps
check('native: out-of-bounds load traps', trapped(nat.call, 'oob', bytearray(10)))
check('native: in-range access does not trap', not trapped(nat.call, 'oob', bytearray(101)))
check('native: slice past the end traps', trapped(nat.call, 'sum_sub', data, 60, 10))
check('native: stale bounds fact does not skip a check (tricky)', trapped(nat.call, 'tricky', bytearray(10)))
check('native: slice invalidates bounds fact (tricky2)', trapped(nat.call, 'tricky2', bytearray(10)))
check('native: divide by zero traps', trapped(nat.call, 'sdiv', 1, 0))
check('native: runaway recursion traps (no stack smash)', trapped(nat.call, 'forever', 1))
for name, a in [('oob', (Buf(bytearray(10)),)), ('sum_sub', (Buf(data), 60, 10)), ('sdiv', (1, 0)), ('forever', (1,))]:
    try:
        run_vm(mod2, name, list(a)); ok = False
    except PTrap:
        ok = True
    check(f'vm: {name} traps', ok)

# ---- verifier rejects bad programs
def rejects(label, src, grant=None):
    try:
        verify(parse(src), grant); check('verifier rejects ' + label, False)
    except PError as e:
        check('verifier rejects ' + label, True, f'({e})')
rejects('use of undefined value', 'fn f -> i64\n  x = add y 1\n  ret x\nendfn')
rejects('value used after its block ended', 'fn f n:i64 -> i64\n  if gt n 0\n    t = 5\n  end\n  ret t\nendfn')
rejects('buf used as integer', 'fn f s:buf -> i64\n  x = add s 1\n  ret x\nendfn')
rejects('integer used as buf', 'fn f n:i64 -> i64\n  x = ld8 n 0\n  ret x\nendfn')
rejects('buf copy', 'fn f s:buf -> i64\n  t = s\n  ret 0\nendfn')
rejects('missing final ret', 'fn f n:i64 -> i64\n  x = add n 1\nendfn')
rejects('wrong arg count', 'fn g a:i64 -> i64\n  ret a\nendfn\nfn f -> i64\n  x = call g 1 2\n  ret x\nendfn')
rejects('break outside loop', 'fn f\n  break\nendfn')
rejects('too many live values (25)', 'fn f\n' + ''.join(f'  v{i} = {i}\n' for i in range(25)) + 'endfn')
rejects('a buf that would sit in a spilled slot', 'fn f s:buf\n' + ''.join(f'  v{i} = {i}\n' for i in range(9)) + '  t = slice s 0 1\nendfn')
caps = open(os.path.join(ROOT, 'examples/caps.p')).read()
rejects('calling a host fn without declaring its capability',
        'import log.print buf -> i64 !io.log\nfn f s:buf -> i64\n  r = call @log.print s\n  ret r\nendfn')
rejects('granting nothing to a module that needs io.log', caps, grant=set())
verify(parse(caps), grant={'io.log'}); check('verifier accepts caps module when io.log is granted', True)
try:
    decode(blob[:-5]); check('truncated binary rejected', False)
except PError:
    check('truncated binary rejected', True)
bad_bin = bytearray(blob); bad_bin[4] = 0xFF
try:
    decode(bytes(bad_bin)); check('corrupt binary rejected', False)
except Exception:
    check('corrupt binary rejected', True)

# ---- capabilities end to end, native
seen = []
def log_print(p, n):
    seen.append(ctypes.string_at(p, n)); return n
cmod = decode(encode(parse(caps)))
cn = Native(cmod, host={'log.print': log_print}, grant={'io.log'})
r = cn.call('greet', bytearray(b'hello from pith'))
check('host call through capability works natively', seen == [b'hello from pith'] and r == 15)
cn.call('pure_len', bytearray(b'abc')); check('cap-free fn cannot reach host', len(seen) == 1)
vm_seen = []
run_vm(cmod, 'greet', [Buf(bytearray(b'hi'))], host={'log.print': lambda b: vm_seen.append(bytes(b.mem[b.off:b.off + b.n])) or b.n})
check('host call works in VM', vm_seen == [b'hi'])

# ---- fuzz: random programs with up to 23 live values (forces spills), VM vs native
def gen_prog(r, nv):
    ops2 = ['add', 'sub', 'mul', 'and', 'or', 'xor', 'shl', 'shr', 'sar', 'rotl', 'rotr', 'rotl32', 'rotr32', 'fadd', 'fsub', 'fmul', 'fdiv', 'feq', 'flt', 'fle']
    L = ['fn helper a:i64 b:i64 -> i64', '  t = mul a 31', '  t = add t b', '  t = rotl t 7', '  ret t', 'endfn',
         'fn f p:i64 q:i64 -> i64']
    names = [f'v{i}' for i in range(nv)]
    L += [f'  v0 = xor p 0x9e3779b97f4a7c15', '  v1 = add q 12345']
    for i in range(2, nv):
        L.append(f'  v{i} = add v{r.randrange(i)} {r.randrange(1, 1000)}')
    def operand(depth_names):
        return r.choice([r.choice(depth_names), str(r.randrange(-300, 300)), r.choice(depth_names)])
    def stmt(ind, depth):
        k = r.random()
        d = r.choice(names); a = r.choice(names)
        if k < 0.55:
            op = r.choice(ops2); b = operand(names)
            if op in ('shl', 'shr', 'sar', 'rotl', 'rotr', 'rotl32', 'rotr32') and r.random() < 0.5:
                b = str(r.randrange(0, 70))
            L.append(f'{ind}{d} = {op} {a} {b}')
        elif k < 0.65:
            L.append(f'{ind}{d} = {r.choice(["bswap32", "bswap64", "popcnt", "fsqrt", "itof"])} {a}')
        elif k < 0.75:
            z = r.choice(names)
            L.append(f'{ind}dv = or {z} 1')
            L.append(f'{ind}{d} = {r.choice(["udiv", "urem", "div", "rem"])} {a} dv')
        elif k < 0.82:
            L.append(f'{ind}{d} = call helper {a} {r.choice(names)}')
        elif k < 0.92 and depth < 2:
            cc = r.choice(['eq', 'ne', 'lt', 'le', 'gt', 'ge', 'ult', 'ule', 'ugt', 'uge'])
            L.append(f'{ind}if {cc} {a} {operand(names)}')
            for _ in range(r.randrange(1, 4)): stmt(ind + '  ', depth + 1)
            if r.random() < 0.5:
                L.append(f'{ind}else')
                for _ in range(r.randrange(1, 3)): stmt(ind + '  ', depth + 1)
            L.append(f'{ind}end')
        elif depth < 2:
            L.append(f'{ind}for it{depth} 0 {r.randrange(1, 5)}')
            for _ in range(r.randrange(1, 4)): stmt(ind + '  ', depth + 1)
            L.append(f'{ind}end')
    for _ in range(r.randrange(10, 30)):
        stmt('  ', 0)
    L.append('  r = 0')
    for n in names: L.append(f'  r = xor r {n}')
    L += ['  ret r', 'endfn']
    return '\n'.join(L)

fr = random.Random(2024); bad = 0; nprog = 0
for _ in range(150):
    src = gen_prog(fr, fr.randrange(6, 18))
    try:
        m = decode(encode(parse(src))); verify(m)
    except PError as e:
        print('GENERATOR PRODUCED INVALID PROGRAM', e); bad += 1; continue
    n = Native(m)
    for _ in range(4):
        a = (fr.randrange(-2**63, 2**63), fr.randrange(-2**63, 2**63))
        v = run_vm(m, 'f', list(a)); w = n.call('f', *a) & M64
        nprog += 1
        if v != w:
            bad += 1; print('MISMATCH', a, hex(v), hex(w)); open('/tmp/fuzz_fail.pith', 'w').write(src); break
check(f'fuzz: {nprog} random-program runs with up to 23 live values agree (VM vs native)', bad == 0)
# known-answer: rotates, byte swaps, popcount
km = decode(encode(parse('fn f x:i64 -> i64\n  y = rotr32 x 8\n  z = bswap32 y\n  w = popcnt z\n  ret w\nendfn')))
check('rotr32/bswap32/popcnt known answer', Native(km).call('f', 0x12345678) == 13)

# ---- real-world kernels: SHA-256 known answer, quicksort, matmul against Python
import struct
bm = decode(encode(parse(open(os.path.join(ROOT, 'examples/bench3.p')).read()))); verify(bm)
bn = Native(bm)
Kc = [int(x, 16) for x in open(os.path.join(ROOT, 'examples/sha256_k.txt')).read().split(',')] if os.path.exists(os.path.join(ROOT, 'examples/sha256_k.txt')) else None
if Kc:
    Hc = [int(x, 16) for x in open(os.path.join(ROOT, 'examples/sha256_h.txt')).read().split(',')]
    ctx = bytearray(struct.pack('<136I', *(Hc + [0] * 64 + Kc)))
    blk = bytearray(b'abc' + b'\x80' + b'\0' * 52 + struct.pack('>Q', 24))
    bn.call('sha256', ctx, blk)
    dig = struct.unpack('<8I', bytes(ctx[:32]))
    check('SHA-256("abc") known answer (native)', ''.join(f'{x:08x}' for x in dig) == 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad')
    ctx2 = bytearray(struct.pack('<136I', *(Hc + [0] * 64 + Kc)))
    run_vm(bm, 'sha256', [Buf(ctx2), Buf(bytearray(blk))])
    check('SHA-256("abc") VM agrees with native', ctx2[:32] == ctx[:32])
rr = random.Random(5)
arr = bytearray(struct.pack('<5000Q', *[rr.randrange(2**40) for _ in range(5000)]))
ref = sorted(struct.unpack('<5000Q', bytes(arr)))
bn.call('qsort', arr, 0, 4999)
check('quicksort sorts 5000 u64 (native)', list(struct.unpack('<5000Q', bytes(arr))) == ref)
n = 12; vals = [rr.randrange(1000) for _ in range(2 * n * n)] + [0] * (n * n)
mm = bytearray(struct.pack(f'<{3*n*n}Q', *vals)); bn.call('matmul', mm, n)
got = struct.unpack(f'<{3*n*n}Q', bytes(mm))[2 * n * n:]
exp = [sum(vals[i * n + k] * vals[n * n + k * n + j] for k in range(n)) & M64 for i in range(n) for j in range(n)]
check('matmul 12x12 matches Python (native)', list(got) == exp)

# ---- size report
print('\n-- size report (core.pith, 12 functions) --')
print(f'source text   : {len(core_src):5d} bytes, {len(core_src.split()):5d} whitespace tokens')
print(f'PTH1 binary   : {len(blob):5d} bytes (includes names and signatures)')
print(f'x86-64 native : {len(nat.code):5d} bytes')
bodies = sum(1 for f in mod.funcs for _ in f.body)
print(f'instructions  : {bodies}')
print('\nfailures:', fails)
sys.exit(1 if fails else 0)
