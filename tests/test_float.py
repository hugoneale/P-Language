#!/usr/bin/env python3
"""f64 ops: VM vs native x86-64 on random and edge values (exact bits, NaN included: every NaN result is canonical)."""
import os, sys, struct, random, ctypes, mmap
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'compiler'))
from pcore import *
import px86
m = decode(encode(parse(open(os.path.join(ROOT, 'examples/float.p')).read()))); info = verify(m)
code, offs = px86.compile_module(m, info, {}, 0)
mm = mmap.mmap(-1, 4096 * ((len(code) + 4095) // 4096), prot=7); mm[:len(code)] = code
base = ctypes.addressof(ctypes.c_char.from_buffer(mm))
b = lambda x: struct.unpack('<Q', struct.pack('<d', x))[0]
fl = lambda u: struct.unpack('<d', struct.pack('<Q', u))[0]
r = random.Random(5)
edge = [0.0, -0.0, 1.0, -1.0, 0.5, 1e308, -1e308, 5e-324, float('inf'), float('-inf'), float('nan'), 2.0**63, -2.0**63, 2.0**62, 123456.789]
vals = [b(x) for x in edge] + [b(r.uniform(-1e6, 1e6)) for _ in range(40)] + [r.getrandbits(64) for _ in range(40)]
bad = n = 0
def same(x, y):
    fx, fy = fl(x), fl(y)
    return (fx != fx and fy != fy) or x == y
for fn, nargs in (('fops', 2), ('area', 1), ('cmp', 2), ('conv', 1), ('trunc', 1)):
    f = ctypes.CFUNCTYPE(ctypes.c_uint64, *([ctypes.c_uint64] * nargs))(base + offs[fn])
    for _ in range(600):
        args = [r.choice(vals) for _ in range(nargs)]
        if fn == 'conv': args = [r.randrange(0, 10**9)]
        try:
            v = run_vm(m, fn, args); vt = False
        except PTrap:
            vt = True
        pid = os.fork()
        if pid == 0:
            os.write(1, b'') ; res = f(*args); os.write(3, str(res).encode()) if False else None
            os._exit(0 if (not vt and (res & M64 == (v or 0) & M64)) else 1)
        _, st = os.waitpid(pid, 0); n += 1
        crashed = os.WIFSIGNALED(st)
        if vt != crashed or (not vt and os.WEXITSTATUS(st) != 0):
            bad += 1
            if bad < 5: print('MISMATCH', fn, [fl(a) for a in args], 'vm trap' if vt else v, 'native crashed' if crashed else 'differs')
print(f'{n} comparisons, mismatches: {bad}')
sys.exit(1 if bad else 0)
