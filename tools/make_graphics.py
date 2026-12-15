#!/usr/bin/env python3
"""Builds graphics/*.svg and .png from the measured data in this repository (nothing is hand-typed except layout).
python3 tools/make_graphics.py"""
import os, sys, json, html, re
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); G = os.path.join(ROOT, 'graphics')
sys.path.insert(0, os.path.join(ROOT, 'compiler'))
INK, MINT, CORAL, TEXT, CARD, GRID, GRAY = '#F7F8FA', '#FF7A1A', '#D9321E', '#1B2230', '#FFFFFF', '#E1E5EC', '#8A93A3'   # paper, orange (primary), red (shading colour, bad results), slate (secondary)
FONT = 'Inter, system-ui, sans-serif'; MONO = 'ui-monospace, SFMono-Regular, Menlo, monospace'
esc = html.escape
def doc(w, h, body, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{FONT}" role="img" aria-label="{esc(title)}">'
            f'<rect width="{w}" height="{h}" rx="24" fill="{INK}"/>' + body + '</svg>')
def T(x, y, s, size=16, fill=TEXT, w=400, anchor='start', mono=False, op=1):
    return f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{w}" fill="{fill}" text-anchor="{anchor}"' + (f' font-family="{MONO}"' if mono else '') + (f' opacity="{op}"' if op != 1 else '') + f'>{esc(str(s))}</text>'
def R(x, y, w, h, fill, rx=6, stroke=None):
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(w, 0):.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}"' + (f' stroke="{stroke}" stroke-width="2"' if stroke else '') + '/>'
def head(title, sub, w=1200):
    import base64; mk = base64.b64encode(open(os.path.join(os.path.dirname(G), 'brand', 'p-mark.png'), 'rb').read()).decode()
    return T(48, 64, title, 34, TEXT, 800) + T(48, 96, sub, 17, TEXT, 400, op=0.75) + f'<rect x="48" y="108" width="64" height="5" rx="2.5" fill="{MINT}"/><image x="{w - 100}" y="24" width="44" height="51" href="data:image/png;base64,{mk}"/>'
def save(name, w, h, body, title):
    svg = doc(w, h, body, title); open(os.path.join(G, name + '.svg'), 'w').write(svg)
    import cairosvg; cairosvg.svg2png(bytestring=svg.encode(), write_to=os.path.join(G, name + '.png'), output_width=w * 2)

B = json.load(open(os.path.join(ROOT, 'bench/shootout3_results.json')))
ERR = json.load(open(os.path.join(ROOT, 'tools/errors/results.json')))
PROF = json.load(open(os.path.join(ROOT, 'compiler/profiles.json')))
ST = json.load(open(os.path.join(ROOT, 'tests/stress_results.json')))

# ---------------------------------------------------------------- 1 benchmarks
def benchmark():
    W, H = 1200, 1010; body = head('P vs the field: speed', 'Time to run each kernel, relative to C -O2 (1.0 = same as C, lower is better). Same algorithm, identical checksums, best of 9, 4 shared vCPUs.')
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
    body += T(48, y + 4, 'Honest reading: P ties C on memory-bound work (hash, sieve) and is 1.2x to 3.2x slower on calls and arithmetic-heavy kernels.', 16, CORAL, 600)
    body += T(48, y + 28, 'It is competitive with Java and C#, and it is the only entry that traps every out-of-bounds access. Beating C is not claimed.', 16, TEXT, 400, op=0.8)
    save('benchmark', W, y + 56, body, 'Benchmark chart')

# ---------------------------------------------------------------- 2 safety matrix
def classify(s):
    if s is None: return ('n/a', GRAY)
    if 'printed READ' in s: return ('silent garbage', CORAL)
    if 'SIGSEGV' in s: return ('crash (SIGSEGV)', CORAL)
    if 'SIGILL' in s: return ('clean trap', TEXT)
    if 'panick' in s or 'Exception' in s or 'Unhandled' in s or 'StackOverflow' in s or 'overflowed' in s or 'Stack overflow' in s or 'exit 101' in s or 'exit 1' in s: return ('exception / panic', MINT)
    return (s[:18], GRAY)
def safety():
    W, H = 1200, 520; body = head('Safety under the same bug', 'Same program, same mistake. What happens? (measured: reads 40 bytes past a 16-byte buffer; reads 300 MB past it; recurses forever)')
    langs = ['C', 'C++', 'Assembly', 'Rust', 'Java', 'C#', 'P']; cols = [('oob40', 'Read just past the end'), ('oobHuge', 'Read far past the end'), ('rec', 'Runaway recursion')]
    x0, y0 = 240, 150
    for j, (k, lab) in enumerate(cols): body += T(x0 + j * 300 + 130, y0, lab, 16, TEXT, 600, 'middle')
    for i, l in enumerate(langs):
        y = y0 + 22 + i * 46
        body += T(48, y + 27, l, 19, MINT if l == 'P' else TEXT, 700 if l == 'P' else 500)
        for j, (k, lab) in enumerate(cols):
            txt, col = classify(B[l].get(k)); x = x0 + j * 300
            body += R(x, y, 260, 36, col if col != GRAY else GRID, 10) + T(x + 130, y + 24, txt, 15, INK if col != GRAY else TEXT, 700, 'middle')
    body += T(48, 500, 'Red = undefined behaviour (data leaks, or the process dies uncontrolled). Orange = defined, catchable outcome; slate = the checked trap P gives.', 15, TEXT, 400, op=0.8)
    save('safety', W, H, body, 'Safety matrix')

# ---------------------------------------------------------------- 3 tokens
def tokens():
    W, H = 1200, 700; body = head('Fewer tokens in, fewer tokens wasted', 'What an AI reads and writes: kernel source size, and the size of the compiler error after one typical mistake.')
    ks = [(l, B[l]['tokens']) for l in ['C', 'C++', 'Rust', 'Java', 'C#', 'P'] if B[l]['tokens']]
    body += T(48, 150, 'Same six kernels, source tokens', 20, TEXT, 600); mx = max(v for _, v in ks)
    for i, (l, v) in enumerate(ks):
        y = 172 + i * 34; w = v / mx * 420
        body += T(48, y + 19, l, 15, MINT if l == 'P' else TEXT, 700 if l == 'P' else 400) + R(110, y, w, 24, MINT if l == 'P' else GRAY, 5) + T(110 + w + 10, y + 18, f'{v}', 14, TEXT, 500)
    body += T(48, 400, f"P: {100 - 100 * B['P']['tokens'] / B['C']['tokens']:.0f}% fewer than C on the same algorithms (with for/while sugar; 26% fewer than without it).", 14, TEXT, 400, op=0.8)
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
    W, H = 1200, 640; body = head('How a program becomes machine code', 'The compiler does the heavy lifting; only the verifier has to be trusted.')
    row = 150; bw, bh = 200, 96
    xs = [48, 300, 552, 804]
    labels = [('P source', ['.p text, dP design blocks', 'AI-written, ~1k token prompt']), ('Translate', ['modules, struct, enum,', 'switch, table, for/while']), ('Verify', ['types, bounds, capabilities', 'THE trust gate']), ('Optimise', ['fold, propagate, dead code,', 'inline small functions'])]
    for i, (t, s) in enumerate(labels):
        body += box(xs[i], row, bw, bh, t, s, MINT if t == 'Verify' else CARD, INK if t == 'Verify' else TEXT)
        if i: body += arrow(xs[i - 1] + bw + 6, row + bh / 2, xs[i] - 6, row + bh / 2)
    body += box(804, 300, 200, 96, 'Learned genes', ['profiles.json by IR hash,', 'nearest neighbour'], CARD, MINT, MINT)
    body += arrow(904, row + bh + 6, 904, 300 - 6, MINT).replace('M904', 'M904') + f'<path d="M904 {300 - 6} l-6 -9 l12 0 z" fill="{MINT}"/>'
    body += arrow(652, row + bh + 6, 652, 300 - 6, GRAY) + f'<path d="M652 {300 - 6} l-6 -9 l12 0 z" fill="{GRAY}"/>'
    body += box(552, 300, 200, 96, 'PTH1 binary', ['compact, portable,', 'verified again at load'], CARD, TEXT, MINT)
    body += f'<path d="M904 396 L904 430 L652 430 L652 396" stroke="{GRAY}" stroke-width="3" fill="none"/>'
    outs = [('VM', 'defines semantics'), ('x86-64', 'native, tested on hardware'), ('AArch64', 'native, tested in QEMU'), ('next', 'RISC-V, wasm, x86-32')]
    for i, (t, s) in enumerate(outs):
        x = 48 + i * 290; col = CORAL if t == 'next' else CARD
        body += box(x, 470, 250, 84, t, [s], GRID if t == 'next' else CARD, TEXT, CORAL if t == 'next' else None) + f'<path d="M{x + 125} 430 L{x + 125} 462" stroke="{GRAY}" stroke-width="3"/>'
    body += f'<path d="M48 430 L1000 430" stroke="{GRAY}" stroke-width="3"/>'
    body += T(48, 600, 'dP blocks take a second path: design ... enddesign becomes HTML+CSS+JS (P functions compiled to JS) or an SVG snapshot.', 15, TEXT, 400, op=0.8)
    save('pipeline', W, H, body, 'Compiler pipeline')

# ---------------------------------------------------------------- 5 genetic compiler
def genome():
    W, H = 1200, 700; body = head('Genetic-inspired compiler', 'Each function carries a genome. A search finds better settings; the result is shared by content hash.')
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
    import dp
    src = open(os.path.join(ROOT, 'examples/dp/counter.dp')).read()
    prog, _ = dp.load(os.path.join(ROOT, 'examples/dp/counter.dp')); rt = dp.Runtime(prog); rt.S['count'] = 3.0
    svg = dp.to_svg(prog, rt, 440); inner = re.sub(r'^<svg[^>]*>', '', svg).rsplit('</svg>', 1)[0]
    h = re.search(r'height="(\d+)"', svg).group(1)
    html_out = dp.to_html(prog); lines = [l for l in src.splitlines() if l.strip() and not l.strip().startswith('//')]
    W, H = 1200, 880; body = head('dP: design and logic inside the language', 'CSS-like styling, reactive state and JavaScript-like handlers, one file, ~25 lines. Rendered here by dP\'s own layout engine.')
    y = 140
    for l in src.splitlines()[:48]:
        if not l.strip(): y += 6; continue
        if y > 800: break
        col = MINT if l.lstrip().startswith(('state', 'fn', 'view', 'if', 'for')) else (CORAL if l.lstrip().startswith(('.', ':root', '@')) else TEXT)
        ind = len(l) - len(l.lstrip()); body += T(48 + ind * 7.2, y, l.strip()[:78], 12, col, 400, mono=True, op=1 if col != TEXT else 0.9); y += 17
    body += f'<g transform="translate(680 140)"><rect x="-8" y="-8" width="456" height="{int(h) + 16}" rx="16" fill="{GRID}"/>{inner}</g>'
    body += T(680, 140 + int(h) + 40, f'{len(lines)} lines of dP  ->  {len(html_out):,} bytes of self-contained HTML/CSS/JS', 16, TEXT, 600)
    body += T(680, 140 + int(h) + 64, 'P functions can be called from handlers (compiled to JS).', 14, TEXT, 400, op=0.8)
    body += T(680, 140 + int(h) + 86, 'Snapshot = SVG from dP layout; browser = real CSS flexbox. Both tested.', 14, TEXT, 400, op=0.8)
    save('dp-showcase', W, max(y + 30, 170 + int(h) + 120), body, 'dP showcase')
    open(os.path.join(G, 'dp-counter.svg'), 'w').write(svg)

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
    W, H = 1200, 760; body = head('Where P stands', 'Feature by feature, including where P is weaker. Yes = built in and tested.')
    langs = ['P', 'C', 'C++', 'Rust', 'Java', 'C#']
    rows = [('Memory safe by construction', 'Y N N Y* Y Y'), ('No undefined behaviour', 'Y N N Y* Y Y'), ('Verifier-gated loading of untrusted code', 'Y N N N Y Y'), ('Capability security (no ambient authority)', 'Y N N N N N'),
            ('Native speed (within 1.5x of C)', 'N Y Y Y N N'), ('Same binary on many CPUs', 'Y N N N Y Y'), ('Tiny trusted core (~250 line verifier)', 'Y N N N N N'),
            ('UI/design language built in', 'Y N N N N N'), ('Package manager', 'Y N N Y Y Y'), ('Floats, structs, enums, modules', 'Y Y Y Y Y Y'),
            ('Pointers, heap, threads, unions', 'N Y Y Y Y Y'), ('Mature ecosystem and tooling', 'N Y Y Y Y Y'), ('Compiler errors short enough for an AI loop', 'Y N N N P N')]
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
    body += T(48, 722, '*Rust: safe code only; unsafe blocks and FFI reopen the holes. Java/C# are safe but need a large runtime; "verifier-gated" refers to bytecode verification.', 13, TEXT, 400, op=0.75)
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

for f in (benchmark, safety, tokens, pipeline, genome, dpshow, ppm, features, stress): f()
print('graphics written to', G)
