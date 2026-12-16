#!/usr/bin/env python3
"""P-Type against C on the six benchmark kernels, measured in one interleaved session so both face the same
machine load. Writes bench/c_gap.json. Needs gcc. python3 tools/bench_c.py [runs]   (default 11, best taken)"""
import json, os, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNS = int(sys.argv[1]) if len(sys.argv) > 1 else 11
T = tempfile.mkdtemp()
sh = lambda *a, **k: subprocess.run(a, check=True, capture_output=True, text=True, **k)
sh('gcc', '-O2', '-o', f'{T}/c', f'{ROOT}/bench/c/bench.c')
sh('gcc', '-O2', '-o', f'{T}/loader', f'{ROOT}/bench/pith/loader.c')
progs = {'P-Type': 'examples/bench3.p', 'P-Type compact': 'examples/bench_compact.p'}
VARIANTS = json.loads(os.environ.get('VARIANTS', '{}'))   # name -> PTYPE_X86 settings, for experiments
for vn, vo in VARIANTS.items(): progs[vn] = ('examples/bench3.p', vo)
BEFORE = os.environ.get('BEFORE')                         # a checkout of an earlier release, measured alongside
if BEFORE: progs['before'] = ('examples/bench3.p', None, BEFORE)
dirs = {}
for name, src in progs.items():
    d = f'{T}/{len(dirs)}'; os.makedirs(d)
    env, tree = dict(os.environ), ROOT
    env.pop('PTYPE_X86', None)
    if isinstance(src, tuple):
        if len(src) == 3: src, _, tree = src
        else:
            src, vo = src; env['PTYPE_X86'] = json.dumps(vo)
    subprocess.run([sys.executable, f'{tree}/bin/p', 'build', f'{tree}/{src}', '--target', 'x86_64', '-o', f'{d}/bench.bin'], check=True, capture_output=True, env=env)
    os.symlink(f'{T}/loader', f'{d}/loader'); dirs[name] = d
def run(cmd, cwd):
    out = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=True).stdout.split()
    return out[1], float(out[2])
R = {}
for k in ('hash', 'fib', 'sieve', 'sha', 'qsort', 'matmul'):
    best = {n: 1e9 for n in ['C'] + list(dirs)}; sums = {}
    for _ in range(RUNS):
        s, t = run([f'{T}/c', k], T); best['C'] = min(best['C'], t); sums['C'] = s
        for n, d in dirs.items():
            s, t = run(['./loader', k], d); best[n] = min(best[n], t); sums[n] = s
    assert len(set(sums.values())) == 1, f'{k}: checksums differ {sums}'
    R[k] = {n: round(v, 1) for n, v in best.items()}
    print(k, R[k], flush=True)
if not VARIANTS: json.dump({'runs': RUNS, 'ms': R}, open(f'{ROOT}/bench/c_gap.json', 'w'), indent=1)
import math
for n in ['C'] + list(dirs): print(n, 'geomean vs C', round(math.exp(sum(math.log(R[k][n] / R[k]['C']) for k in R) / len(R)), 3))
