#!/usr/bin/env python3
"""Run: sh build.sh /tmp/shootout-build && python3 run_shootout.py /tmp/shootout-build
Measures per language: compute ms (min of 9), peak RSS (max of 5, whole process), startup, size, kernel source tokens,
and what happens on an out-of-bounds read and on runaway recursion."""
import os, sys, re, subprocess, resource, signal, json, statistics
B = sys.argv[1] if len(sys.argv) > 1 else '/tmp/shootout-build'
H = os.path.dirname(os.path.abspath(__file__))
LANG = {
    'C':        [f'{B}/c'],
    'C++':      [f'{B}/cpp'],
    'Rust':     [f'{B}/rust'],
    'Assembly': [f'{B}/asm'],
    'P':     [f'{B}/pith'],
    'Java':     ['java', '-cp', f'{B}/java', 'Bench'],
    'C#':       ['dotnet', f'{B}/cs/bench.dll'],
}
env = dict(os.environ, JAVA_TOOL_OPTIONS='', _JAVA_OPTIONS='', DOTNET_gcServer='0')

def run(cmd, args, timeout=120):
    p = subprocess.Popen(cmd + args, cwd=B, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill(); return None
    _, status, ru = os.wait4(p.pid, 0) if False else (0, p.returncode, None)
    return p.returncode, out.decode(errors='replace'), err.decode(errors='replace')

def run_rss(cmd, args):
    p = subprocess.Popen(cmd + args, cwd=B, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out = p.stdout.read(); err = p.stderr.read()
    _, status, ru = os.wait4(p.pid, 0)
    p.returncode = 0
    return status, out.decode(errors='replace'), err.decode(errors='replace'), ru.ru_maxrss
results = {}
for lang, cmd in LANG.items():
    r = results[lang] = {}
    for w in ('hash', 'fib', 'sieve', 'sha', 'qsort', 'matmul'):
        if lang == 'Assembly' and w in ('sha', 'qsort', 'matmul'): continue
        ms, rss, val = [], [], None
        for _ in range(9):
            st, out, err, rs = run_rss(cmd, [w])
            m = re.search(r'RESULT (\d+) ([\d.]+)', out)
            if not m: print('NO RESULT', lang, w, repr(out[:200]), repr(err[:300])); sys.exit(1)
            ms.append(float(m.group(2))); rss.append(rs); val = m.group(1)
        r[w] = dict(ms=min(ms), rss_mb=max(rss) / 1024, val=val)
    st = [run_rss(cmd, [''])[3] / 1024 for _ in range(3)]
    import time
    t = []
    for _ in range(5):
        t0 = time.perf_counter(); run_rss(cmd, ['']); t.append((time.perf_counter() - t0) * 1000)
    r['startup_ms'] = min(t); r['base_rss_mb'] = max(st)
    for tag, args in (('oob40', ['oob', '40']), ('oobHuge', ['oob', '300000000']), ('rec', ['rec'])):
        status, out, err, _ = run_rss(cmd, args)
        msg = next((l for l in err.splitlines() if l.strip() and not l.startswith('Picked up')), '')[:90]
        if os.WIFSIGNALED(status):
            what = 'killed by ' + {4:'SIGILL',6:'SIGABRT',7:'SIGBUS',8:'SIGFPE',9:'SIGKILL',11:'SIGSEGV'}.get(os.WTERMSIG(status), str(os.WTERMSIG(status))) + (f' [{msg}]' if msg else '')
        else:
            code = os.WEXITSTATUS(status)
            first = msg
            what = ('printed ' + out.strip() if out.strip() else 'no output') + f' (exit {code})' + (f' [{first}]' if code else '')
        r[tag] = what
    print(lang, 'done', flush=True)

# sizes and kernel source tokens
def tok(s): return len(re.findall(r"[A-Za-z_][A-Za-z_0-9.]*|0x[0-9a-fA-F]+|\d+|[^\sA-Za-z_0-9]", s))
def kernel(lang):
    p = lambda f: open(f'{H}/{f}').read()
    cut = lambda t, s, e: t[t.index(s):t.index(e)]
    drop = lambda t: '\n'.join(l for l in t.splitlines() if not re.search(r'[KH]256\s*(\[[^\]]*\])?\s*=', l))
    if lang == 'C':
        t = p('c/bench.c'); return drop(cut(t, 'static void fill(', 'static uint8_t get(') + cut(t, 'static const uint32_t K256', '/* ---- harness'))
    if lang == 'C++': return drop(cut(p('cpp/bench.cpp'), 'static void fill(', 'static volatile int64_t sink'))
    if lang == 'Java': return drop(cut(p('java/Bench.java'), '  static void fill', '  static volatile long sink'))
    if lang == 'C#': return drop(cut(p('cs/Program.cs'), '  static void Fill(', '  static volatile int sink'))
    if lang == 'Rust': return drop(cut(p('rust/bench.rs'), 'fn fill', 'fn rec'))
    if lang == 'Assembly': return ''
    if lang == 'P': return re.sub(r';.*', '', cut(p('../examples/bench3.p'), 'fn fill', '; ---- below'))
    if lang == 'P (no sugar)': return ''
for lang in list(LANG) + ['P (no sugar)']:
    k = kernel(lang)
    results.setdefault(lang, {})
    results[lang]['tokens'] = tok(k); results[lang]['lines'] = len([l for l in k.splitlines() if l.strip()])
size = {'C': 'c', 'C++': 'cpp', 'Rust': 'rust', 'P': 'pith'}
results['C']['artifact'] = os.path.getsize(f'{B}/c'); results['C++']['artifact'] = os.path.getsize(f'{B}/cpp')
results['Rust']['artifact'] = os.path.getsize(f'{B}/rust'); results['Assembly']['artifact'] = os.path.getsize(f'{B}/kernels.o')
results['P']['artifact'] = os.path.getsize(f'{B}/bench.bin.pbin')
results['P']['native_code'] = os.path.getsize(f'{B}/bench.bin')
json.dump(results, open(f'{H}/shootout3_results.json', 'w'), indent=1)
print(json.dumps(results, indent=1))
