#!/usr/bin/env python3
"""std library: every function checked against Python on random inputs, on the VM and on native x86-64."""
import os, sys, random, zlib, math, ctypes, mmap, struct
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'compiler'))
from pcore import *
import ppre, popt, px86
fails = 0
def check(name, ok, extra=''):
    global fails
    print(('PASS ' if ok else 'FAIL ') + name + (' ' + str(extra) if extra and not ok else '')); fails += (not ok)
prog = '''use std.mem
use std.math
use std.str
use std.hash
use std.sort
fn t_fill b:buf v:i64
  call mem.fill b v
endfn
fn t_copy d:buf s:buf -> i64
  r = call mem.copy d s
  ret r
endfn
fn t_eq a:buf b:buf -> i64
  r = call mem.eq a b
  ret r
endfn
fn t_find s:buf v:i64 -> i64
  r = call mem.find s v
  ret r
endfn
fn t_gcd a:i64 b:i64 -> i64
  r = call math.gcd a b
  ret r
endfn
fn t_isqrt a:i64 -> i64
  r = call math.isqrt a
  ret r
endfn
fn t_powmod a:i64 b:i64 c:i64 -> i64
  r = call math.powmod a b c
  ret r
endfn
fn t_ilog2 a:i64 -> i64
  r = call math.ilog2 a
  ret r
endfn
fn t_parse s:buf -> i64
  r = call str.parse_dec s
  ret r
endfn
fn t_write d:buf v:i64 -> i64
  r = call str.write_dec d v
  ret r
endfn
fn t_fnv s:buf -> i64
  r = call hash.fnv1a s
  ret r
endfn
fn t_crc s:buf -> i64
  r = call hash.crc32 s
  ret r
endfn
fn t_adler s:buf -> i64
  r = call hash.adler32 s
  ret r
endfn
fn t_sort a:buf
  call sort.sort_u64 a
endfn
'''
text, designs, deps = ppre.preprocess(prog, ROOT)
mod = ppre.shake(decode(encode(parse(text)))); verify(mod)
opt = popt.optimize(popt.inline(mod)[0]); verify(opt)
info = verify(opt)
code, offs = px86.compile_module(opt, info, {}, 0)
mm = mmap.mmap(-1, 4096 * ((len(code) + 4095) // 4096), prot=7); mm[:len(code)] = code
base = ctypes.addressof(ctypes.c_char.from_buffer(mm))
def native(name, args):
    sig = [ctypes.c_uint64 if not isinstance(a, bytearray) else None for a in args]
    cargs, keep = [], []
    for a in args:
        if isinstance(a, bytearray):
            arr = (ctypes.c_char * max(len(a), 1))(); arr.raw = bytes(a) + b'\0' * (max(len(a), 1) - len(a)); keep.append((arr, a))
            cargs += [ctypes.addressof(arr), len(a)]
        else: cargs.append(a & M64)
    f = ctypes.CFUNCTYPE(ctypes.c_uint64, *([ctypes.c_uint64] * len(cargs)))(base + offs[name])
    r = f(*cargs)
    for arr, a in keep: a[:] = arr.raw[:len(a)]
    return r
def vm(name, args):
    return run_vm(mod, name, [Buf(a) if isinstance(a, bytearray) else a & M64 for a in args])
def both(name, args):
    a1 = [bytearray(x) if isinstance(x, bytearray) else x for x in args]
    a2 = [bytearray(x) if isinstance(x, bytearray) else x for x in args]
    r1 = vm(name, a1); r2 = native(name, a2)
    return r1, r2, a1, a2
R = random.Random(2)
rb = lambda n: bytearray(R.randrange(256) for _ in range(n))
ok = True; 
for _ in range(60):
    n = R.randrange(0, 70); s = rb(n); t = bytearray(s) if R.random() < .5 else rb(n)
    r1, r2, _, _ = both('t_eq', [s, t]); ok &= (r1 == r2 == int(s == t))
check('mem.eq matches ==', ok)
ok = True
for _ in range(60):
    s = rb(R.randrange(0, 60)); v = R.randrange(256)
    exp = s.find(bytes([v]))
    r1, r2, _, _ = both('t_find', [s, v]); ok &= (s64(r1) == exp and s64(r2) == exp)
check('mem.find matches bytes.find', ok)
ok = True
for _ in range(40):
    d = rb(R.randrange(0, 40)); s = rb(R.randrange(0, 40))
    r1, r2, a1, a2 = both('t_copy', [d, s]); k = min(len(d), len(s))
    ok &= (r1 == r2 == k and a1[0][:k] == s[:k] and a2[0][:k] == s[:k] and a1[0][k:] == d[k:] and a2[0][k:] == d[k:])
check('mem.copy copies min(len) bytes and nothing else', ok)
ok = True
for _ in range(20):
    d = rb(R.randrange(1, 50)); v = R.randrange(256)
    _, _, a1, a2 = both('t_fill', [d, v]); ok &= (a1[0] == bytearray([v]) * len(d) and a2[0] == a1[0])
check('mem.fill', ok)
ok = True
for _ in range(80):
    a, b = R.randrange(0, 10**12), R.randrange(0, 10**12)
    r1, r2, _, _ = both('t_gcd', [a, b]); ok &= (r1 == r2 == math.gcd(a, b))
check('math.gcd', ok)
ok = True
for n in [0, 1, 2, 3, 4, 15, 16, 17, 10**12, 2**63 - 1, 2**64 - 1] + [R.randrange(2**64) for _ in range(40)]:
    r1, r2, _, _ = both('t_isqrt', [n]); ok &= (r1 == r2 == math.isqrt(n))
check('math.isqrt incl. 2^64-1', ok)
ok = True
for _ in range(60):
    a, b, m = R.randrange(2**32), R.randrange(2**40), R.randrange(1, 2**32)
    r1, r2, _, _ = both('t_powmod', [a, b, m]); ok &= (r1 == r2 == pow(a, b, m))
check('math.powmod', ok)
ok = all(vm('t_ilog2', [n]) == n.bit_length() - 1 == native('t_ilog2', [n]) for n in [1, 2, 3, 255, 256, 2**63, 2**64 - 1])
try: vm('t_ilog2', [0]); ok = False
except PTrap: pass
check('math.ilog2 (and traps on 0)', ok)
ok = True
for _ in range(60):
    v = R.randrange(10**R.randrange(1, 17)); s = bytearray(str(v).encode())
    r1, r2, _, _ = both('t_parse', [s]); ok &= (r1 == r2 == v)
    d = bytearray(24); r1, r2, a1, a2 = both('t_write', [d, v]); ok &= (r1 == r2 == len(str(v)) and bytes(a1[0][:r1]) == str(v).encode() == bytes(a2[0][:r1]))
for bad in [b'', b'12a', b'-5', b' 7']:
    r1, r2, _, _ = both('t_parse', [bytearray(bad)]); ok &= (s64(r1) == -1 and s64(r2) == -1)
try: vm('t_write', [bytearray(2), 12345]); ok = False
except PTrap: pass
check('str.parse_dec / write_dec (round trip, rejects junk, traps on short buffer)', ok)
ok = True
for _ in range(40):
    s = rb(R.randrange(0, 200))
    f = 0xcbf29ce484222325
    for c in s: f = ((f ^ c) * 0x100000001b3) & M64
    a = zlib.adler32(bytes(s)); c = zlib.crc32(bytes(s))
    r = [both('t_fnv', [s]), both('t_crc', [s]), both('t_adler', [s])]
    ok &= (r[0][0] == r[0][1] == f and r[1][0] == r[1][1] == c and r[2][0] == r[2][1] == a)
check('hash.fnv1a / crc32 / adler32 match Python (zlib)', ok)
ok = True
for n in [0, 1, 2, 3, 10, 100, 1000]:
    vals = [R.randrange(2**64) for _ in range(n)]
    if n > 5: vals[1] = vals[0]; vals[2] = 2**64 - 1
    arr = bytearray(struct.pack(f'<{n}Q', *vals)); r1, r2, a1, a2 = both('t_sort', [arr])
    ok &= (list(struct.unpack(f'<{n}Q', bytes(a1[0]))) == sorted(vals) == list(struct.unpack(f'<{n}Q', bytes(a2[0]))))
check('sort.sort_u64 sorts', ok)
check('tree shaking keeps only reachable module functions', len(mod.funcs) < 40 and mod.func('mem__sum') is None, [f.name for f in mod.funcs])
print('\nfailures:', fails); sys.exit(1 if fails else 0)
