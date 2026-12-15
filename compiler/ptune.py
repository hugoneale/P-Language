#!/usr/bin/env python3
"""P benchmark self-tuner (see plearn.py for the general one): a genetic search over per-function compiler settings (the "genome"), scored by measured run time.
Genome (7 genes): simplify, prop, dce, bounds-check elision, register weight base (4/10/50), register preference (auto/caller/callee).
Every candidate is re-verified and its answer is compared with the default build before it may win.
python3 tune4.py [generations] [population]"""
import os, sys, time, random, ctypes, mmap, struct
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, HERE)
from pcore import *
import px86, popt
I = ctypes.c_int64
GENES = dict(simplify=[True, False], prop=[True, False], dce=[True, False], elide=[True, False], wbase=[4, 10, 50], pref=['auto', 'caller', 'callee'])
DEFAULT = dict(simplify=True, prop=True, dce=True, elide=True, wbase=10, pref='auto')

mod0 = decode(encode(parse(open(os.path.join(ROOT, 'examples/bench3.p')).read())))
sp = mmap.mmap(-1, 4096, prot=7); sp[:4] = b'\x48\x89\xE0\xC3'
CUR = ctypes.CFUNCTYPE(I)(ctypes.addressof(ctypes.c_char.from_buffer(sp)))()

def build(genome_by_fn):
    flags = {n: {k: g[k] for k in ('simplify', 'prop', 'dce')} for n, g in genome_by_fn.items()}
    m = popt.optimize(mod0, per_fn=flags); info = verify(m)
    code, offs = px86.compile_module(m, info, {}, CUR - 200_000, {n: {k: g[k] for k in ('elide', 'wbase', 'pref')} for n, g in genome_by_fn.items()})
    mm = mmap.mmap(-1, (len(code) + 4095) // 4096 * 4096, prot=7); mm[:len(code)] = code
    return mm, ctypes.addressof(ctypes.c_char.from_buffer(mm)), offs, len(code)

rnd = random.Random(99)
DATA = bytes(rnd.randrange(256) for _ in range(1 << 21))
ARR = [rnd.randrange(1 << 40) for _ in range(150000)]
def workload(name):
    """returns (callable(base, offs) -> result, label)"""
    def f(base, offs):
        if name == 'fnv':
            b = (ctypes.c_char * len(DATA)).from_buffer_copy(DATA)
            fn = ctypes.CFUNCTYPE(I, ctypes.c_void_p, I, I)(base + offs['fnv'])
            h = 0
            for _ in range(3): h = fn(ctypes.addressof(b), len(DATA), h)
            return h
        if name == 'sieve':
            b = (ctypes.c_char * 3000000)()
            return ctypes.CFUNCTYPE(I, ctypes.c_void_p, I)(base + offs['sieve'])(ctypes.addressof(b), len(b))
        if name == 'sha256':
            ctx = (ctypes.c_uint32 * 136)(*([int(x, 16) for x in open(os.path.join(ROOT, 'examples/sha256_h.txt')).read().split(',')] + [0] * 64 + [int(x, 16) for x in open(os.path.join(ROOT, 'examples/sha256_k.txt')).read().split(',')]))
            d = (ctypes.c_char * (1 << 20)).from_buffer_copy(DATA[:1 << 20])
            ctypes.CFUNCTYPE(None, ctypes.c_void_p, I, ctypes.c_void_p, I)(base + offs['sha256'])(ctypes.addressof(ctx), 544, ctypes.addressof(d), 1 << 20)
            return ctx[0] << 32 | ctx[1]
        if name == 'qsort':
            a = (ctypes.c_uint64 * len(ARR))(*ARR)
            ctypes.CFUNCTYPE(None, ctypes.c_void_p, I, I, I)(base + offs['qsort'])(ctypes.addressof(a), len(ARR) * 8, 0, len(ARR) - 1)
            return a[0] + a[len(ARR) // 2] * 3 + a[-1] * 7
        if name == 'matmul':
            n = 96; vals = (ctypes.c_uint64 * (3 * n * n))(*[rnd2.randrange(1000) for _ in range(2 * n * n)])
            ctypes.CFUNCTYPE(None, ctypes.c_void_p, I, I)(base + offs['matmul'])(ctypes.addressof(vals), 3 * n * n * 8, n)
            return sum(vals[2 * n * n:]) & M64
        if name == 'fib':
            return ctypes.CFUNCTYPE(I, I)(base + offs['fib'])(29)
    return f
rnd2 = random.Random(5)

def measure(name, genome, reps=3, ref=None):
    g = {name: genome}
    mm, base, offs, size = build(g)
    best, res = 1e9, None
    w = workload(name)
    for _ in range(reps):
        rnd2.seed(5); t = time.perf_counter(); res = w(base, offs); best = min(best, time.perf_counter() - t)
    if ref is not None and res != ref: return None, res, size      # wrong answer: disqualified
    return best, res, size

def mutate(g, r):
    g = dict(g)
    for k, v in GENES.items():
        if r.random() < 0.25: g[k] = r.choice(v)
    return g
def cross(a, b, r): return {k: (a if r.random() < .5 else b)[k] for k in GENES}

def tune(name, gens, pop, r):
    t0, ref, _ = measure(name, DEFAULT, 3)
    P = [dict(DEFAULT)] + [mutate(DEFAULT, r) for _ in range(pop - 1)]
    scored, seen = {}, {}
    for gen in range(gens):
        for g in P:
            key = tuple(sorted(g.items()))
            if key not in seen:
                tm, res, size = measure(name, g, 2, ref)
                seen[key] = (tm if tm is not None else 1e9, size)
        P.sort(key=lambda g: seen[tuple(sorted(g.items()))][0])
        elite = P[:max(2, pop // 4)]
        P = elite + [mutate(cross(r.choice(elite), r.choice(elite), r), r) for _ in range(pop - len(elite))]
    best = P[0]
    # fair final comparison: interleave default and best, take the minimum of 7 each
    d_t = b_t = 1e9
    for _ in range(7):
        d_t = min(d_t, measure(name, DEFAULT, 1, ref)[0] or 1e9); b_t = min(b_t, measure(name, best, 1, ref)[0] or 1e9)
    return best, d_t, b_t, len(seen)

if __name__ == '__main__':
    gens = int(sys.argv[1]) if len(sys.argv) > 1 else 4
    pop = int(sys.argv[2]) if len(sys.argv) > 2 else 8
    r = random.Random(2026); rows = []
    for name in ('fnv', 'sieve', 'sha256', 'qsort', 'matmul', 'fib'):
        best, d, b, n = tune(name, gens, pop, r)
        diff = {k: v for k, v in best.items() if v != DEFAULT[k]}
        rows.append((name, d * 1000, b * 1000, n, diff))
        print(f'{name:7s} default {d*1000:7.1f} ms   tuned {b*1000:7.1f} ms   ({(d/b-1)*100:+5.1f}%)   {n} candidates   changed genes: {diff or "none"}', flush=True)
