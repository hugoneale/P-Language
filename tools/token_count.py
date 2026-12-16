#!/usr/bin/env python3
"""Source size of the six benchmark kernels in each language, two ways:
  tokens  the lexical count used by bench/run_shootout.py (every name, number and symbol is one token)
  chars   characters without indentation, a stand-in for BPE model tokens (roughly chars / 3.5 for code)
No model tokenizer is used: this machine cannot download one. python3 tools/token_count.py [--json]"""
import json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); H = os.path.join(ROOT, 'bench')
def tok(s): return len(re.findall(r"[A-Za-z_][A-Za-z_0-9.]*|0x[0-9a-fA-F]+|\d+|[^\sA-Za-z_0-9]", s))
def chars(s): return sum(len(l.strip()) for l in s.splitlines() if l.strip())
p = lambda f: open(os.path.join(H, f)).read()
cut = lambda t, s, e: t[t.index(s):t.index(e)]
drop = lambda t: '\n'.join(l for l in t.splitlines() if not re.search(r'[KH]256\s*(\[[^\]]*\])?\s*=', l))
nocom = lambda t, c: re.sub(c, '', t)
K = {
    'C': nocom(drop(cut(p('c/bench.c'), 'static void fill(', 'static uint8_t get(') + cut(p('c/bench.c'), 'static const uint32_t K256', '/* ---- harness')), r'/\*.*?\*/|//[^\n]*'),
    'C++': nocom(drop(cut(p('cpp/bench.cpp'), 'static void fill(', 'static volatile int64_t sink')), r'/\*.*?\*/|//[^\n]*'),
    'Rust': nocom(drop(cut(p('rust/bench.rs'), 'fn fill', 'fn rec')), r'//[^\n]*'),
    'Java': nocom(drop(cut(p('java/Bench.java'), '  static void fill', '  static volatile long sink')), r'/\*.*?\*/|//[^\n]*'),
    'C#': nocom(drop(cut(p('cs/Program.cs'), '  static void Fill(', '  static volatile int sink')), r'/\*.*?\*/|//[^\n]*'),
    'P-Type (core form)': nocom(cut(p('../examples/bench3.p'), 'fn fill', '; ---- below'), r';[^\n]*'),
    'P-Type (compact)': nocom(cut(p('../examples/bench_compact.p'), 'fn fill', '; ---- below'), r';[^\n]*'),
}
R = {k: {'tokens': tok(v), 'chars': chars(v), 'lines': len([l for l in v.splitlines() if l.strip()])} for k, v in K.items()}
if '--json' in sys.argv:
    print(json.dumps(R, indent=1))
else:
    c = R['C']
    for k, v in R.items():
        print(f"{k:20} tokens {v['tokens']:5}  ({100 * v['tokens'] / c['tokens']:5.1f}% of C)   chars {v['chars']:5}  ({100 * v['chars'] / c['chars']:5.1f}% of C)   lines {v['lines']}")
