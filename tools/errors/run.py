#!/usr/bin/env python3
"""Same four mistakes in C (gcc), Rust (rustc), Java (javac) and P. Measures how much text the toolchain prints (tokens by the benchmark tokenizer, and bytes)."""
import subprocess, re, os, json, sys, tempfile
H = os.path.dirname(os.path.abspath(__file__)); P = os.path.join(H, '..', '..', 'bin', 'p')
tok = lambda s: len(re.findall(r"[A-Za-z_][A-Za-z_0-9.]*|0x[0-9a-fA-F]+|\d+|[^\sA-Za-z_0-9]", s))
env = dict(os.environ, JAVA_TOOL_OPTIONS='', _JAVA_OPTIONS='', RUSTFLAGS='', NO_COLOR='1')
tmp = tempfile.mkdtemp()
def sh(cmd, **k):
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=tmp, env=env, **k); return (r.stdout + r.stderr).strip()
names = {1: 'undeclared name', 2: 'wrong argument count', 3: 'type mismatch (buffer used as number)', 4: 'missing return on a path'}
rows = []
for i in range(1, 5):
    out = {
        'C (gcc)': sh(['gcc', '-c', '-o', '/dev/null', f'{H}/e{i}.c']),
        'Rust': sh(['rustc', '--crate-type', 'lib', '--emit', 'metadata', '-o', f'{tmp}/x', f'{H}/e{i}.rs']),
        'Java': sh(['javac', '-d', tmp, f'{H}/e{i}.java']),
        'P': sh([P, 'check', f'{H}/e{i}.p']),
        'P --json': sh([P, 'check', f'{H}/e{i}.p', '--json']),
    }
    out = {k: '\n'.join(l for l in v.splitlines() if not l.startswith('Picked up')) for k, v in out.items()}
    rows.append(dict(case=names[i], **{k: dict(tokens=tok(v), bytes=len(v), text=v) for k, v in out.items()}))
json.dump(rows, open(os.path.join(H, 'results.json'), 'w'), indent=1)
for r in rows:
    print(r['case'], {k: v['tokens'] for k, v in r.items() if k != 'case'})
