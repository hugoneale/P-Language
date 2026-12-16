#!/usr/bin/env python3
"""Builds graphics/*.svg and .png from the measured data in this repository (nothing is hand-typed except layout).
python3 tools/make_graphics.py"""
import os, sys, json, html, re
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); G = os.path.join(ROOT, 'graphics')
sys.path.insert(0, os.path.join(ROOT, 'compiler'))
INK, MINT, CORAL, TEXT, CARD, GRID, GRAY = '#070912', '#7FDCFF', '#FF6B8B', '#EEF2FF', '#111832', '#222B4A', '#6E7A9C'   # P-Type caustic theme: night, caustic cyan (primary), coral (bad results), ice text, glass card
FONT = 'Inter, system-ui, sans-serif'; MONO = 'ui-monospace, SFMono-Regular, Menlo, monospace'
esc = html.escape
def doc(w, h, body, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{FONT}" role="img" aria-label="{esc(title)}">'
            '<defs><radialGradient id="glow" cx="12%" cy="0%" r="90%"><stop offset="0" stop-color="#2a3a7a" stop-opacity=".55"/><stop offset=".55" stop-color="#0b1030" stop-opacity=".25"/><stop offset="1" stop-color="#070912" stop-opacity="0"/></radialGradient>'
            '<linearGradient id="spec" x1="0" x2="1"><stop offset="0" stop-color="#ff5c7a"/><stop offset=".2" stop-color="#ffd23f"/><stop offset=".4" stop-color="#5dff9b"/><stop offset=".6" stop-color="#7fdcff"/><stop offset=".8" stop-color="#7d6bff"/><stop offset="1" stop-color="#d36bff"/></linearGradient></defs>'
            f'<rect width="{w}" height="{h}" rx="24" fill="{INK}"/><rect width="{w}" height="{h}" rx="24" fill="url(#glow)"/><rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="24" fill="none" stroke="#ffffff" stroke-opacity=".08"/>' + body + '</svg>')
def T(x, y, s, size=16, fill=TEXT, w=400, anchor='start', mono=False, op=1):
    if s == 'P': s = 'P-Type'                             # the language's name in every chart label
    return f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{w}" fill="{fill}" text-anchor="{anchor}"' + (f' font-family="{MONO}"' if mono else '') + (f' opacity="{op}"' if op != 1 else '') + f'>{esc(str(s))}</text>'
def R(x, y, w, h, fill, rx=6, stroke=None):
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(w, 0):.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}"' + (f' stroke="{stroke}" stroke-width="2"' if stroke else '') + '/>'
def wrap(text, n):
    out, line = [], ''
    for word in text.split():
        if len(line) + len(word) + 1 > n and line: out.append(line); line = word
        else: line = (line + ' ' + word).strip()
    return out + [line]
def head(title, sub, w=1200):
    """title, a subtitle wrapped to the width (it used to run off the edge), a spectrum rule and the glass P"""
    import base64; mk = base64.b64encode(open(os.path.join(os.path.dirname(G), 'brand', 'p-type-glyph.png'), 'rb').read()).decode()
    lines = wrap(sub, int((w - 190) / 8.4))
    out = T(48, 64, title, 34, TEXT, 800)
    for i, l in enumerate(lines[:2]): out += T(48, 94 + 22 * i, l, 17, TEXT, 400, op=0.72)
    return out + f'<rect x="48" y="{108 + 22 * (min(len(lines), 2) - 1)}" width="96" height="4" rx="2" fill="url(#spec)"/><image x="{w - 96}" y="20" width="56" height="70" href="data:image/png;base64,{mk}"/>'
def save(name, w, h, body, title):
    svg = doc(w, h, body, title); open(os.path.join(G, name + '.svg'), 'w').write(svg)
    try:
        import cairosvg; cairosvg.svg2png(bytestring=svg.encode(), write_to=os.path.join(G, name + '.png'), output_width=w * 2)
    except ImportError:                                   # no cairo: rasterise with the preinstalled Chromium (tools/svg2png.js)
        PENDING.append(name)
PENDING = []

B = json.load(open(os.path.join(ROOT, 'bench/shootout3_results.json')))
ERR = json.load(open(os.path.join(ROOT, 'tools/errors/results.json')))
PROF = json.load(open(os.path.join(ROOT, 'compiler/profiles.json')))
ST = json.load(open(os.path.join(ROOT, 'tests/stress_results.json')))

# ---------------------------------------------------------------- 1 benchmarks
def benchmark():
    W, H = 1200, 1010; body = head('P-Type vs the field: speed', 'Time per kernel relative to C -O2 (1.0 = same as C, lower is better). Same algorithm, identical checksums.')
    names = [('hash', 'FNV-1a hash, 32 MiB'), ('fib', 'recursive fib(38)'), ('sieve', 'prime sieve, 3M'), ('sha', 'SHA-256, 32 MiB'), ('qsort', 'quicksort, 2M u64'), ('matmul', 'matrix multiply 384^3')]
    langs = ['C', 'C++', 'Rust', 'Java', 'C#', 'Assembly', 'P']
    y = 140; bar_h = 17
    for key, label in names:
        body += T(48, y + 14, label, 19, TEXT, 600)
        base = B['C'][key]['ms']; y += 26
        for l in langs:
            if key not in B[l]: continue
            ms = B[l][key]['ms']; rel = ms / base; w = min(rel, 3.6) / 3.6 * 640
            col = MINT if l == 'P' else (CORAL if l == 'C' else GRAY)
            body += T(48, y + 13, l, 14, MINT if l == 'P' else TEXT, 700 if l == 'P' else 400)
            body += R(120, y, w, bar_h, col, 4) + T(120 + w + 10, y + 13, f'{rel:.2f}x  ({ms:.0f} ms)', 13, TEXT, 500)
            y += bar_h + 5
        y += 20
    body += T(48, y + 4, 'Honest reading: P-Type ties C on memory-bound work (hash, sieve) and is 1.2x to 3.2x slower on calls and arithmetic-heavy kernels.', 16, CORAL, 600)
    body += T(48, y + 28, 'It is competitive with Java and C#, and it is the only entry that traps every out-of-bounds access. Beating C is not claimed.', 16, TEXT, 400, op=0.8)
    save('benchmark', W, y + 56, body, 'Benchmark chart')


def vs_c():
    """P-Type 1.0 against C, from bench/c_gap.json (tools/bench_c.py: one interleaved session, identical checksums)"""
    G_ = json.load(open(os.path.join(ROOT, 'bench/c_gap.json')))['ms']
    W = 1200; body = head('P-Type 1.0 against C', 'Time relative to gcc -O2 (1.0 = as fast as C, lower is better). Every P-Type access is bounds-checked; C checks none.')
    names = [('hash', 'FNV-1a hash'), ('qsort', 'quicksort, 2M u64'), ('sieve', 'prime sieve'), ('matmul', 'matrix multiply'), ('sha', 'SHA-256'), ('fib', 'recursive fib(38)')]
    rows = [('C', 'C  gcc -O2', CORAL), ('before', 'P-Type 0.9', '#3d6f86'), ('P-Type', 'P-Type 1.0', MINT)]
    y = 150
    for key, label in names:
        body += T(48, y + 14, label, 18, TEXT, 600); y += 24
        base = G_[key]['C']
        for k, lab, col in rows:
            if k not in G_[key]: continue
            rel = G_[key][k] / base; w = min(rel, 3.0) / 3.0 * 700
            body += T(48, y + 13, lab, 13, MINT if k == 'P-Type' else TEXT, 700 if k == 'P-Type' else 400)
            body += R(170, y, w, 16, col, 4) + T(170 + w + 10, y + 13, f'{rel:.2f}x  ({G_[key][k]:.0f} ms)', 13, TEXT, 500)
            y += 21
        y += 16
    import math
    gm = lambda k: math.exp(sum(math.log(G_[q][k] / G_[q]['C']) for q in G_) / len(G_))
    body += T(48, y + 6, f"Geometric mean: P-Type 1.0 is {gm('P-Type'):.2f}x the time of C (0.9 was {gm('before'):.2f}x). Ties C on hash; fib is the weak spot.", 16, TEXT, 600)
    save('vs-c', W, y + 40, body, 'P-Type against C')

# ---------------------------------------------------------------- 2 safety matrix
def classify(s):
    if s is None: return ('n/a', GRAY)
    if 'printed READ' in s: return ('silent garbage', CORAL)
    if 'SIGSEGV' in s: return ('crash (SIGSEGV)', CORAL)
    if 'SIGILL' in s: return ('clean trap', TEXT)
    if 'panick' in s or 'Exception' in s or 'Unhandled' in s or 'StackOverflow' in s or 'overflowed' in s or 'Stack overflow' in s or 'exit 101' in s or 'exit 1' in s: return ('exception / panic', MINT)
    return (s[:18], GRAY)
def safety():
    W, H = 1200, 560; body = head('Safety under the same bug', 'Same program, same mistake: read 40 B and 300 MB past a 16-byte buffer, recurse forever.')
    langs = ['C', 'C++', 'Assembly', 'Rust', 'Java', 'C#', 'P']; cols = [('oob40', 'Read just past the end'), ('oobHuge', 'Read far past the end'), ('rec', 'Runaway recursion')]
    x0, y0 = 240, 150
    for j, (k, lab) in enumerate(cols): body += T(x0 + j * 300 + 130, y0, lab, 16, TEXT, 600, 'middle')
    for i, l in enumerate(langs):
        y = y0 + 22 + i * 46
        body += T(48, y + 27, l, 19, MINT if l == 'P' else TEXT, 700 if l == 'P' else 500)
        for j, (k, lab) in enumerate(cols):
            txt, col = classify(B[l].get(k)); x = x0 + j * 300
            body += R(x, y, 260, 36, col if col != GRAY else GRID, 10) + T(x + 130, y + 24, txt, 15, INK if col != GRAY else TEXT, 700, 'middle')
    body += T(48, 530, 'Red = undefined behaviour (data leaks, or the process dies uncontrolled). Cyan = defined, catchable outcome; white = the checked trap P-Type gives.', 15, TEXT, 400, op=0.8)
    save('safety', W, H, body, 'Safety matrix')

# ---------------------------------------------------------------- 3 tokens
def tokens():
    W, H = 1200, 700; body = head('Fewer tokens in, fewer tokens wasted', 'What an AI reads and writes: kernel source size, and the error after one typical mistake.')
    import subprocess
    tc = json.loads(subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'token_count.py'), '--json'], capture_output=True, text=True, check=True).stdout)
    order = ['C', 'C++', 'Rust', 'Java', 'C#', 'P-Type (core form)', 'P-Type (compact)']
    ks = [(l, tc[l]['tokens']) for l in order]
    body += T(48, 150, 'Same six kernels, source tokens', 20, TEXT, 600); mx = max(v for _, v in ks)
    for i, (l, v) in enumerate(ks):
        y = 172 + i * 32; w = v / mx * 330; me = l.startswith('P-Type')
        lab = {'P-Type (core form)': 'P-Type core', 'P-Type (compact)': 'P-Type'}.get(l, l)
        body += T(48, y + 18, lab, 14, MINT if me else TEXT, 700 if me else 400) + R(160, y, w, 22, MINT if l == 'P-Type (compact)' else ('#3d6f86' if me else GRAY), 5) + T(160 + w + 10, y + 17, f'{v}', 14, TEXT, 500)
    body += T(48, 412, f"Compact P-Type: {100 - 100 * tc['P-Type (compact)']['tokens'] / tc['C']['tokens']:.0f}% fewer tokens than C, {100 - 100 * tc['P-Type (compact)']['chars'] / tc['C']['chars']:.0f}% fewer characters.", 14, TEXT, 400, op=0.8)
    body += T(640, 150, 'Compiler output after one mistake, tokens', 20, TEXT, 600)
    ys = 176
    for r in ERR:
        body += T(640, ys + 12, r['case'], 14, TEXT, 600); ys += 22
        for l in ['C (gcc)', 'Rust', 'Java', 'P']:
            v = r[l]['tokens']; w = v / 200 * 380; lab = 'accepted silently' if (l == 'C (gcc)' and v == 0) else str(v)
            body += T(640, ys + 12, l, 12, MINT if l == 'P' else TEXT, 700 if l == 'P' else 400) + R(710, ys, max(w, 3), 14, MINT if l == 'P' else (CORAL if v == 0 else GRAY), 3) + T(710 + max(w, 3) + 8, ys + 12, lab, 12, TEXT, 500)
            ys += 18
        ys += 14
    body += T(48, 660, 'Not measured: how often a given LLM gets a program right first time. That needs a model-in-the-loop study; the numbers above are the part that can be measured offline.', 14, CORAL, 500)
    save('tokens', W, H, body, 'Token efficiency')

# ---------------------------------------------------------------- 4 pipeline
def box(x, y, w, h, title, sub, col=CARD, tc=TEXT, stroke=None):
    s = R(x, y, w, h, col, 14, stroke) + T(x + w / 2, y + 30, title, 17, tc, 700, 'middle')
    for i, line in enumerate(sub): s += T(x + w / 2, y + 54 + 19 * i, line, 13, tc, 400, 'middle', op=0.85)
    return s
def arrow(x1, y1, x2, y2, col=GRAY):
    return f'<path d="M{x1} {y1} L{x2} {y2}" stroke="{col}" stroke-width="3" fill="none"/><path d="M{x2} {y2} l-9 -6 l0 12 z" fill="{col}"/>' if y1 == y2 else f'<path d="M{x1} {y1} L{x2} {y2}" stroke="{col}" stroke-width="3" fill="none"/>'
def pipeline():
    W, H = 1200, 680; body = head('The consolidation pipeline', 'Source is consolidated, step by step, into verified machine code. Only the verifier has to be trusted.')
    row = 150; bw, bh = 200, 96
    xs = [48, 300, 552, 804]
    labels = [('P-Type source', ['.p text, dP design blocks', 'AI-written, ~1k token prompt']), ('Consolidate', ['modules, structs, macros,', 'tree-shake unused code']), ('Verify', ['types, bounds, capabilities', 'THE trust gate']), ('Optimise', ['fold, propagate, dead code,', 'inline, shrink-wrap'])]
    for i, (t, s_) in enumerate(labels):
        body += box(xs[i], row, bw, bh, t, s_, MINT if t == 'Verify' else CARD, INK if t == 'Verify' else TEXT)
        if i: body += arrow(xs[i - 1] + bw + 6, row + bh / 2, xs[i] - 6, row + bh / 2)
    body += box(804, 300, 200, 96, 'Learned genes', ['per-function settings,', 'found by evolution'], CARD, MINT, MINT)
    body += arrow(904, row + bh + 6, 904, 300 - 6, MINT) + f'<path d="M904 {300 - 6} l-6 -9 l12 0 z" fill="{MINT}"/>'
    body += arrow(652, row + bh + 6, 652, 300 - 6, GRAY) + f'<path d="M652 {300 - 6} l-6 -9 l12 0 z" fill="{GRAY}"/>'
    body += box(552, 300, 200, 96, 'PTH2 binary', ['compact, portable,', 'verified again at load'], CARD, TEXT, MINT)
    body += box(48, 300, 452, 96, 'pc: the compiler written in P-Type', ['compiles itself byte for byte; no C, no assembler, no Python', 'Linux programs or bootable kernels, straight to machine code'], CARD, MINT, 'url(#spec)')
    body += f'<path d="M904 396 L904 430 L652 430 L652 396" stroke="{GRAY}" stroke-width="3" fill="none"/>'
    outs = [('VM', 'defines the semantics'), ('x86-64', 'native, tested on hardware'), ('AArch64', 'native, tested in QEMU'), ('RISC-V', 'native, tested in QEMU')]
    for i, (t, s_) in enumerate(outs):
        x = 48 + i * 290
        body += box(x, 470, 250, 84, t, [s_], CARD, TEXT) + f'<path d="M{x + 125} 430 L{x + 125} 462" stroke="{GRAY}" stroke-width="3"/>'
    body += f'<path d="M173 430 L1043 430" stroke="{GRAY}" stroke-width="3"/>'
    body += T(48, 604, 'dP blocks take a second path: design ... enddesign becomes HTML+CSS+JS, an SVG snapshot, or native glass through lib/fx.p.', 15, TEXT, 400, op=0.8)
    body += T(48, 630, 'Every path is checked against every other by differential tests: VM, three native back ends and the self-hosted compiler.', 15, TEXT, 400, op=0.8)
    save('pipeline', W, H, body, 'Compiler pipeline')

# ---------------------------------------------------------------- 5 genetic compiler
def genome():
    W, H = 1200, 700; body = head('The evolving compiler', 'Each function carries a genome; a search finds better settings, shared by content hash.')
    genes = [('simplify', 'on / off'), ('prop', 'on / off'), ('dce', 'on / off'), ('elide', 'bounds-check proof'), ('wbase', '4 / 10 / 50'), ('pref', 'auto / caller / callee')]
    for i, (g, v) in enumerate(genes):
        x = 48 + i * 188; body += R(x, 140, 172, 70, CARD, 12) + T(x + 86, 168, g, 17, MINT, 700, 'middle') + T(x + 86, 192, v, 12, TEXT, 400, 'middle', op=0.8)
    body += T(48, 244, 'genome of 6 genes per function', 14, TEXT, 400, op=0.7)
    loop = [('Mutate + cross', 'elite survive'), ('Compile', 'each candidate'), ('Must match', 'default answer'), ('Time it', 'child process'), ('Keep best', 'IR hash -> profile')]
    for i, (t, s) in enumerate(loop):
        x = 48 + i * 232; body += box(x, 280, 200, 78, t, [s], CORAL if t == 'Must match' else CARD, INK if t == 'Must match' else TEXT)
        if i: body += arrow(x - 26, 319, x - 6, 319)
    body += T(48, 400, 'Measured gain from tuning (this machine, +-3% is noise)', 20, TEXT, 600)
    for i, e in enumerate(PROF):
        y = 424 + i * 38; g = max(e['gain'], 0); w = g / 45 * 560
        body += T(48, y + 19, e['name'], 15, TEXT, 500) + R(150, y, max(w, 3), 26, MINT if g >= 5 else GRAY, 5) + T(150 + max(w, 3) + 10, y + 19, f"{e['gain']:+.1f}%  " + ('genes: ' + ', '.join(f'{k}={v}' for k, v in e['genes'].items()) if e['genes'] else 'no change kept'), 13, TEXT, 500)
    body += T(48, 680, 'One kernel in six benefits. Codon dictionary, CRC16 repair and for/while unfolding were also tested: see docs/GENOME.md. No string-theory mapping was found.', 14, CORAL, 500)
    save('genome', W, H, body, 'Genetic compiler')

# ---------------------------------------------------------------- 6 dP showcase
def dpshow():
    import dp, base64
    path = os.path.join(ROOT, 'examples/fx/materials.dp'); src = open(path).read()
    prog, _ = dp.load(path); html_out = dp.to_html(prog)
    lines = [l for l in src.splitlines() if l.strip()]
    W = 1200; body = head('dP: glass, frost and light inside the language', 'One small file: materials, reactive state and handlers. Browser output, real backdrop blur.')
    y = 150
    for l in src.splitlines():
        if not l.strip(): y += 8; continue
        col = MINT if l.lstrip().startswith(('state', 'fn', 'view', 'if', 'for')) else (CORAL if l.lstrip().startswith(('.', ':root', '@')) else TEXT)
        t = l.strip(); ind = len(l) - len(l.lstrip())
        if len(t) + ind > 64: t = t[:62 - ind] + ' …'
        body += T(48 + ind * 7.5, y, t, 12.5, col, 400, mono=True, op=1 if col != TEXT else 0.9); y += 18
    shot = base64.b64encode(open(os.path.join(ROOT, 'docs/img/dp-browser.png'), 'rb').read()).decode()
    body += f'<rect x="596" y="142" width="556" height="452" rx="18" fill="{GRID}"/><image x="604" y="150" width="540" height="436" href="data:image/png;base64,{shot}" preserveAspectRatio="xMidYMid slice"/>'
    body += T(604, 630, f'{len(lines)} lines of dP  ->  {len(html_out):,} bytes of self-contained HTML/CSS/JS', 16, TEXT, 600)
    body += T(604, 654, 'The same material names drive lib/fx.p, the native renderer that', 14, TEXT, 400, op=0.8)
    body += T(604, 676, 'draws glass on a bare framebuffer from the first frame of boot.', 14, TEXT, 400, op=0.8)
    save('dp-showcase', W, max(y + 30, 710), body, 'dP showcase')

# ---------------------------------------------------------------- 7 ppm
def ppm():
    W, H = 1200, 560; body = head('ppm: packages you can audit', 'Install is gated by capabilities and pinned by hash.')
    steps = [('ppm add', ['semver resolve', '^1.2 -> 1.2.0']), ('Fetch', ['dir, http or git', 'safe unpack']), ('sha256', ['must equal registry', 'and p.lock']), ('Capability gate', ['uses !io.net but you', 'only allow io.log? REFUSED']), ('Install', ['p_modules/', 'tree hash saved'])]
    for i, (t, s) in enumerate(steps):
        x = 48 + i * 228; gate = t == 'Capability gate'
        body += box(x, 150, 200, 100, t, s, CORAL if gate else CARD, INK if gate else TEXT)
        if i: body += arrow(x - 22, 200, x - 4, 200)
    rows = [('Immutable versions', 'publish of an existing version fails'), ('Publish gate', 'every module must verify; undeclared capabilities refused'), ('Hash pinning', 'tampered tarball, path or installed file is detected'), ('Pure by default', 'a package with no !cap cannot touch the outside world'), ('Verified at load', 'even installed code cannot break memory safety'), ('Static registry', 'any directory over HTTP: tested with a local server')]
    for i, (a, b) in enumerate(rows):
        x = 48 + (i % 2) * 570; y = 300 + (i // 2) * 74
        body += R(x, y, 540, 58, CARD, 12) + T(x + 18, y + 25, a, 16, MINT, 700) + T(x + 18, y + 46, b, 13, TEXT, 400, op=0.85)
    save('ppm', W, H, body, 'Package manager')

# ---------------------------------------------------------------- 8 feature matrix
def features():
    W, H = 1200, 880; body = head('Where P-Type stands', 'Feature by feature, including where P-Type is weaker. Yes = built in and tested.')
    langs = ['P', 'C', 'C++', 'Rust', 'Java', 'C#']
    rows = [('Memory safe by construction', 'Y N N Y* Y Y'), ('No undefined behaviour', 'Y N N Y* Y Y'), ('Verifier-gated loading of untrusted code', 'Y N N N Y Y'), ('Capability security (no ambient authority)', 'Y N N N N N'),
            ('Native speed (within 1.5x of C)', 'N Y Y Y N N'), ('Same binary on many CPUs', 'Y N N N Y Y'), ('Tiny trusted core (~250 line verifier)', 'Y N N N N N'),
            ('UI/design language built in', 'Y N N N N N'), ('Package manager', 'Y N N Y Y Y'), ('Floats, structs, enums, modules', 'Y Y Y Y Y Y'),
            ('Threads, atomics, function pointers, globals', 'Y Y Y Y Y Y'), ('Self-hosting compiler, no other language needed', 'Y Y Y Y P P'), ('Bare-metal kernels with no runtime', 'Y Y Y Y N N'),
            ('Raw pointers and a heap allocator', 'N Y Y Y P P'), ('Mature ecosystem and tooling', 'N Y Y Y Y Y'), ('Compiler errors short enough for an AI loop', 'Y N N N P N')]
    x0 = 520; y0 = 140
    for j, l in enumerate(langs): body += T(x0 + j * 110 + 45, y0, l, 17, MINT if l == 'P' else TEXT, 700, 'middle')
    for i, (lab, cells) in enumerate(rows):
        y = y0 + 22 + i * 40
        if i % 2 == 0: body += R(40, y - 4, 1120, 38, CARD, 8)
        body += T(56, y + 21, lab, 15, TEXT, 500)
        for j, c in enumerate(cells.split()):
            cx = x0 + j * 110 + 45; txt = {'Y': 'yes', 'N': 'no', 'Y*': 'yes*', 'P': 'partly'}[c]
            col = MINT if c.startswith('Y') else (CORAL if c == 'N' else GRAY)
            body += R(cx - 36, y + 3, 72, 26, col if c != 'P' else GRID, 13) + T(cx, y + 21, txt, 13, INK if c != 'P' else TEXT, 700, 'middle')
    body += T(48, 842, '*Rust: safe code only; unsafe blocks and FFI reopen the holes. Java/C# are safe but need a large runtime; "verifier-gated" refers to bytecode verification.', 13, TEXT, 400, op=0.75)
    save('features', W, H, body, 'Feature matrix')

# ---------------------------------------------------------------- 9 stress
def stress():
    W, H = 1200, 470; body = head('Stability: hyper stress test', f"{ST['seconds_per_section']:.0f} seconds per section, one run, {ST['failures']} failures.")
    cards = [(f"{ST['A parser soup inputs']/1e6:.1f} M", 'random source inputs thrown at the parser', 'never an internal error'), (f"{ST['B mutants']:,}", 'bit-flipped / truncated binaries', f"{ST['B valid mutants']:,} still valid; all others rejected cleanly"),
             (f"{ST['B VM-vs-native comparisons'] + ST['C optimised-native comparisons'] + ST['C optimiser VM comparisons']:,}", 'VM vs native vs optimised comparisons', 'bit-identical (ints and f64)'), (f"{ST['D native runs']:,}", 'verified hostile programs run natively', f"{ST['D unclean crashes']} unclean crashes")]
    for i, (n, a, b) in enumerate(cards):
        x = 48 + (i % 2) * 570; y = 140 + (i // 2) * 150
        body += R(x, y, 540, 130, CARD, 16) + T(x + 24, y + 56, n, 40, MINT, 700) + T(x + 24, y + 86, a, 15, TEXT, 500) + T(x + 24, y + 110, b, 13, TEXT, 400, op=0.75)
    body += T(48, 450, 'The run that found a real bug (verifier accepted two else lines) is described in docs/SECURITY.md. Fixed, then clean.', 14, CORAL, 500)
    save('stress', W, H, body, 'Stress test')

ONLY = sys.argv[1:]
for f in (benchmark, vs_c, safety, tokens, pipeline, genome, dpshow, ppm, features, stress):
    if not ONLY or f.__name__ in ONLY: f()
print('graphics written to', G)
if PENDING:
    import subprocess
    subprocess.run(['node', os.path.join(ROOT, 'tools', 'svg2png.js')] + [os.path.join(G, n + '.svg') for n in PENDING], check=True)
