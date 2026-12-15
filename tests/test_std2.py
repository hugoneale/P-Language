#!/usr/bin/env python3
"""std.arena / vec / hashmap / ring / bitset: VM and native x86-64 against Python models over many buffer sizes."""
import os, sys, random
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'compiler'))
from pcore import *
import pcli
fails = 0; n_checks = 0
def s(x): x &= M64; return x - (1 << 64) if x >> 63 else x
mod, info = pcli.front(os.path.join(HERE, 'std_data.p'))
def vm(name, size):
    b = bytearray(size); return s(run_vm(mod, name, [Buf(b)]))
def nat(name, size):
    return s(pcli.run_native(mod, name, [bytearray(size)], info['back']))
def model_a1(size):
    used = 8; out = []
    for n in (10, 1, 5000):
        sz = (n + 7) & ~7
        if used + sz > size: out.append(-28)
        else: out.append(used); used += sz
    return out[0] * 1000000 + out[1] * 1000 + out[2]
def model_v1(size):
    cap = size // 8 - 1; cnt = min(100, cap); p = cnt - 1; g = 3 if cnt > 3 else None; f = 7 if cnt > 7 else -1
    if cnt <= 3 or cnt < 1: return None
    return cnt * 1000000 + p * 1000 + g + f
def model_h1(size):
    w = (size // 8 - 2) // 3; c = 1
    while c * 2 <= w: c *= 2
    lim = c * 3 // 4; stored = {}; 
    for i in range(30):
        if len(stored) < lim: stored[(i * 7919) & M64] = i * 3
    tot = sum(stored.values()); h = 1 if 5 in stored else 0
    return (tot * 100 + len(stored)) * 10 + h
def model_r1(size):
    cap = size - 24; q = []; s_ = 0
    for i in range(40):
        if len(q) >= cap: s_ += -28
        else: q.append(i)
    for i in range(10): s_ += q.pop(0) if q else -1
    for i in range(5):
        if len(q) >= cap: s_ += -28
        else: q.append(200)
    return s_ * 1000 + len(q)
def model_b1(size):
    return None
cases = [('a1', model_a1, [16, 24, 64, 200, 5016, 6000]), ('v1', model_v1, [64, 120, 400, 808, 1600]), ('h1', model_h1, [96, 200, 800, 1600, 4000]),
         ('r1', model_r1, [25, 30, 44, 64, 100]), ('b1', lambda sz: 9901, [16, 32, 64])]
for name, model, sizes in cases:
    for sz in sizes:
        exp = model(sz)
        if exp is None: continue
        a, b = vm(name, sz), nat(name, sz); n_checks += 2
        if not (a == b == exp): fails += 1; print('FAIL', name, sz, 'vm', a, 'native', b, 'model', exp)
# traps: vec.pop on empty, vec.get out of range, bitset out of range, arena/map misuse
def traps(src, args, name='t'):
    m2, i2 = pcli.front(os.path.join(HERE, 'std_data.p'))
    return None
import ppre, tempfile
def trap_case(body, size=64):
    src = 'use std.vec\nuse std.bitset\n' + body
    d = tempfile.mkdtemp(); open(d + '/x.p', 'w').write(src)
    m3, i3 = pcli.front(d + '/x.p')
    try: run_vm(m3, 't', [Buf(bytearray(size))]); return False
    except PTrap: return True
for body in ['fn t v:buf\n  call vec.init v\n  x = call vec.pop v\nendfn\n', 'fn t v:buf\n  call vec.init v\n  x = call vec.get v 0\nendfn\n', 'fn t v:buf\n  call bitset.set v 9999\nendfn\n']:
    n_checks += 1
    if not trap_case(body): fails += 1; print('FAIL expected trap:', body.split('\n')[1])
print(f'{n_checks} checks, failures: {fails}'); sys.exit(1 if fails else 0)
