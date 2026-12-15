#!/usr/bin/env python3
"""plearn: the learned side of the compiler.

Each function has a genome (6 genes: simplify, prop, dce, elide, wbase, pref). `tune_fn` searches it with a genetic algorithm
scored by measured run time (candidates run in a forked child, wrong answers are disqualified). Results go into profiles.json keyed by
a content hash of the function's IR plus a small feature vector. At build time `genes_for` reuses an exact hash hit, or, for an unseen
function, the nearest recorded neighbour when that neighbour gained at least MIN_GAIN percent (k-nearest-neighbour on the features).
It is a small model trained on the few kernels measured so far; it is honest to call it a learned heuristic, not a deep model."""
import os, sys, json, math, time, random, hashlib, ctypes, mmap
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from pcore import *
import px86, popt

PROFILES = os.environ.get('P_PROFILES', os.path.join(HERE, 'profiles.json'))
GENES = dict(simplify=[True, False], prop=[True, False], dce=[True, False], elide=[True, False], wbase=[4, 10, 50], pref=['auto', 'caller', 'callee'])
DEFAULT = dict(simplify=True, prop=True, dce=True, elide=True, wbase=10, pref='auto')
OPT_KEYS, BACK_KEYS = ('simplify', 'prop', 'dce'), ('elide', 'wbase', 'pref')
MIN_GAIN, MAX_DIST = 5.0, 0.35
I = ctypes.c_int64


def ir_hash(f):
    return hashlib.sha256(repr((f.params, f.ret, f.body)).encode()).hexdigest()[:16]


def features(f):
    n = len(f.body); depth = mx = 0; c = dict(loops=0, calls=0, mem=0, mul=0, shift=0, div=0, flt=0)
    for i in f.body:
        k = i[0]
        if k == 'loop': depth += 1; mx = max(mx, depth); c['loops'] += 1
        elif k == 'if': depth += 1
        elif k == 'end': depth -= 1
        elif k in ('call', 'callh'): c['calls'] += 1
        elif k in ('ld', 'st'): c['mem'] += 1
        elif k == 'alu':
            op = i[1]
            c['mul'] += op == 'mul'; c['div'] += op in ('div', 'rem', 'udiv', 'urem')
            c['shift'] += op in ('shl', 'shr', 'sar', 'rotl', 'rotr', 'rotl32', 'rotr32'); c['flt'] += op.startswith('f') or op == 'itof'
    v = [n, mx, c['loops'], c['calls'], c['mem'], c['mul'], c['shift'], c['div'], c['flt']]
    return [round(math.log1p(x), 3) for x in v]


def load():
    try: return json.load(open(PROFILES))
    except (OSError, ValueError): return []


def save(db): json.dump(db, open(PROFILES, 'w'), indent=1)


def dist(a, b): return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


def genes_for(f, db=None):
    """-> (genes dict, source) where source is 'exact', 'neighbour:<name>' or 'default'"""
    db = load() if db is None else db
    h = ir_hash(f)
    for e in db:
        if e['hash'] == h: return dict(DEFAULT, **e['genes']), 'exact'
    ft = features(f); best = None
    for e in db:
        if e['gain'] >= MIN_GAIN and e['genes']:
            d = dist(ft, e['features'])
            if d <= MAX_DIST and (best is None or d < best[0]): best = (d, e)
    if best: return dict(DEFAULT, **best[1]['genes']), f"neighbour:{best[1]['name']}"
    return dict(DEFAULT), 'default'


def plan(mod, db=None, use=True):
    """per-function (optimiser flags, backend opts, source) for a whole module"""
    flags, back, src = {}, {}, {}
    db = load() if db is None else db
    for f in mod.funcs:
        g, s = genes_for(f, db) if use else (dict(DEFAULT), 'default')
        flags[f.name] = {k: g[k] for k in OPT_KEYS}; back[f.name] = {k: g[k] for k in BACK_KEYS}; src[f.name] = s
    return flags, back, src


# ------------------------------------------------------------- generic tuning
_sp = mmap.mmap(-1, 4096, prot=7); _sp[:4] = b'\x48\x89\xE0\xC3'
CUR = ctypes.CFUNCTYPE(I)(ctypes.addressof(ctypes.c_char.from_buffer(_sp)))()


def make_args(spec, seed=7):
    r = random.Random(seed); out = []
    for a in spec:
        kind, _, rest = a.partition(':')
        if kind == 'i': out.append(('i', int(rest, 0)))
        else:
            n = int(rest.split(':')[0], 0); mode = rest.split(':')[1] if ':' in rest else 'random'
            out.append(('b', bytes(r.randrange(256) for _ in range(n)) if mode == 'random' else bytes(n)))
    return out


def _run_child(mod, fname, args, genes, reps, w):
    try:
        flags = {f.name: {k: genes[k] for k in OPT_KEYS} for f in mod.funcs}
        back = {f.name: {k: genes[k] for k in BACK_KEYS} for f in mod.funcs}
        m = popt.optimize(mod, per_fn=flags); info = verify(m)
        code, offs = px86.compile_module(m, info, {}, CUR - 200_000, back)
        mm = mmap.mmap(-1, (len(code) + 4095) // 4096 * 4096, prot=7); mm[:len(code)] = code
        base = ctypes.addressof(ctypes.c_char.from_buffer(mm))
        best, res = 1e9, 0
        for _ in range(reps):
            keep, cargs = [], []
            for kind, v in args:
                if kind == 'i': cargs.append(v & M64)
                else:
                    arr = (ctypes.c_char * max(len(v), 1))(); arr.raw = v + b'\0' * (max(len(v), 1) - len(v)); keep.append(arr)
                    cargs += [ctypes.addressof(arr), len(v)]
            f = ctypes.CFUNCTYPE(ctypes.c_uint64, *([ctypes.c_uint64] * len(cargs)))(base + offs[fname])
            t = time.perf_counter(); r = f(*cargs); best = min(best, time.perf_counter() - t)
            res = hashlib.sha256(repr((r, [a.raw for a in keep])).encode()).hexdigest()[:12]
        os.write(w, f'{best} {res}'.encode()); os._exit(0)
    except BaseException:
        os._exit(1)


def measure(mod, fname, args, genes, reps=2, timeout=60):
    r, w = os.pipe(); pid = os.fork()
    if pid == 0: _run_child(mod, fname, args, genes, reps, w)
    os.close(w); _, st = os.waitpid(pid, 0); data = os.read(r, 100); os.close(r)
    if not data: return None, None
    t, res = data.decode().split(); return float(t), res


def tune_fn(mod, fname, spec, gens=4, pop=8, seed=1, log=print):
    r = random.Random(seed); args = make_args(spec)
    f = mod.funcs[mod.func(fname)]
    t0, ref = measure(mod, fname, args, DEFAULT, 3)
    if t0 is None: raise PError(f"{fname} traps or cannot run with those arguments")
    mut = lambda g: {k: (r.choice(v) if r.random() < .25 else g[k]) for k, v in GENES.items()}
    cross = lambda a, b: {k: (a if r.random() < .5 else b)[k] for k in GENES}
    P, seen = [dict(DEFAULT)] + [mut(DEFAULT) for _ in range(pop - 1)], {}
    key = lambda g: tuple(sorted(g.items()))
    for gen in range(gens):
        for g in P:
            if key(g) not in seen:
                t, res = measure(mod, fname, args, g, 2)
                seen[key(g)] = t if (t is not None and res == ref) else 1e9
        P.sort(key=lambda g: seen[key(g)])
        elite = P[:max(2, pop // 4)]
        P = elite + [mut(cross(r.choice(elite), r.choice(elite))) for _ in range(pop - len(elite))]
        log(f'  generation {gen + 1}: best {seen[key(P[0])] * 1000:.1f} ms')
    best = P[0]; d = b = 1e9
    for _ in range(5):
        d = min(d, measure(mod, fname, args, DEFAULT, 1)[0] or 1e9); b = min(b, measure(mod, fname, args, best, 1)[0] or 1e9)
    gain = (d / b - 1) * 100 if key(best) != key(DEFAULT) else 0.0
    diff = {k: v for k, v in best.items() if v != DEFAULT[k]} if gain >= MIN_GAIN else {}
    return dict(hash=ir_hash(f), name=fname, features=features(f), genes=diff, gain=round(gain, 1), default_ms=round(d * 1000, 2), tuned_ms=round(b * 1000, 2), candidates=len(seen))
