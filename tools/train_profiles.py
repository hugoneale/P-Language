#!/usr/bin/env python3
"""Train compiler/profiles.json from the benchmark kernels (genetic search on this machine). python3 tools/train_profiles.py [gens] [pop]"""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, 'compiler'))
from pcore import *
import plearn
gens = int(sys.argv[1]) if len(sys.argv) > 1 else 4; pop = int(sys.argv[2]) if len(sys.argv) > 2 else 8
m = decode(encode(parse(open(os.path.join(ROOT, 'examples/bench3.p')).read()))); verify(m)
n = 192
KERNELS = [('fnv', ['b:4000000', 'i:0']), ('sieve', ['b:3000000']), ('sha256', ['b:544', 'b:2000000']), ('qsort', ['b:1200000', 'i:0', 'i:149999']),
           ('matmul', [f'b:{3*n*n*8}', f'i:{n}']), ('fib', ['i:32'])]
db = []
for fn, spec in KERNELS:
    e = plearn.tune_fn(m, fn, spec, gens, pop, log=lambda *a: None)
    print(f"{fn:7s} default {e['default_ms']:8.2f} ms  tuned {e['tuned_ms']:8.2f} ms  gain {e['gain']:+5.1f}%  genes {e['genes'] or 'default'}", flush=True)
    db.append(e)
plearn.save(db)
