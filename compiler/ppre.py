#!/usr/bin/env python3
"""ppre: the P front-end preprocessor. Turns "P with batteries" into core P text that pcore.parse() accepts.

  use pkg.mod [as alias]        import a module; its names become alias.name (tree-shaken at build time)
  struct Name f:8 g:4 h:1 end   C-like packed layout with natural alignment; Name.f = byte offset, Name.size
  x = get BUF Name.f BASE       read a field (BASE = byte offset of the instance, must be aligned)
  put BUF Name.f BASE V         write a field
  enum Name a b c end           Name.a = 0, Name.b = 1 ...
  table NAME 1 2 3              constant data as fn NAME i:i64 -> i64 (traps out of range)
  bytes NAME "text"             like table, one entry per byte, plus const NAME.len
  switch V / case N / default / endswitch
  design ... enddesign          dP block, extracted (not part of the P program)
"""
import os, re, shlex
from pcore import PError

STD = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'std')


def _strip(line):
    return line.split(';')[0].strip()


class Ctx:
    def __init__(self, root, search):
        self.root, self.search = root, search
        self.designs, self.deps, self.loaded = [], [], {}
        self.imports = {}


def project_root(d):
    """nearest parent folder holding p.toml (where p_modules/ lives), else d itself"""
    cur = os.path.abspath(d)
    while True:
        if os.path.exists(os.path.join(cur, 'p.toml')): return cur
        up = os.path.dirname(cur)
        if up == cur: return os.path.abspath(d)
        cur = up


def find_module(spec, ctx):
    parts = spec.split('.')
    rel = os.path.join(*parts) + '.p'
    cands = [os.path.join(ctx.root, 'p_modules', rel), os.path.join(ctx.root, rel)]
    if len(parts) == 1:
        cands.insert(0, os.path.join(ctx.root, 'p_modules', parts[0], 'lib.p'))
    if parts[0] == 'std':
        cands.append(os.path.join(STD, *parts[1:]) + '.p')
    for d in ctx.search: cands.append(os.path.join(d, rel))
    for c in cands:
        if os.path.exists(c): return c
    raise PError(f"use {spec}: module not found (looked in p_modules/, ./, std/). Install a package with: ppm add NAME")


def _layout(fields, n):
    off, mx, out = 0, 1, []
    for name, w in fields:
        if w not in (1, 2, 4, 8):
            raise PError(f"line {n}: field width must be 1, 2, 4 or 8 bytes")
        off = (off + w - 1) // w * w
        out.append((name, off, w)); off += w; mx = max(mx, w)
    return out, (off + mx - 1) // mx * mx, mx


def expand(src, ctx, alias=None, fname='<input>'):
    """returns core-P text"""
    out, structs, tmpn = [], {}, 0
    lines = src.splitlines()
    i = 0
    sw = []
    while i < len(lines):
        raw = lines[i]; i += 1; n = i
        s = _strip(raw)
        if not s:
            continue
        t = s.replace(',', ' ').split()
        k = t[0]
        if k == 'design':
            block = []
            while i < len(lines) and _strip(lines[i]) != 'enddesign':
                block.append(lines[i]); i += 1
            i += 1; ctx.designs.append('\n'.join(block)); continue
        if k == 'use':
            spec = t[1]; al = t[3] if len(t) >= 4 and t[2] == 'as' else spec.split('.')[-1]
            out.append(load_module(spec, al, ctx)); continue
        if k == 'struct':
            name, fields = t[1], []
            for f in t[2:]:
                if f != 'end': fn_, w = f.split(':'); fields.append((fn_, int(w)))
            while t[-1] != 'end':
                if i >= len(lines): raise PError(f"line {n}: struct {name} has no 'end'")
                ls = _strip(lines[i]); i += 1
                if ls == 'end': break
                for f in ls.replace(',', ' ').split():
                    fn_, w = f.split(':'); fields.append((fn_, int(w)))
            lay, size, al_ = _layout(fields, n)
            structs[name] = {f: (o, w) for f, o, w in lay}
            out.append(f'const {name}.size {size}')
            out.append(f'const {name}.align {al_}')
            for f, o, w in lay:
                out.append(f'const {name}.{f} {o}')
            continue
        if k == 'enum':
            name, j = t[1], 0
            vals = [x for x in t[2:] if x != 'end']
            while t[-1] != 'end':
                if i >= len(lines): raise PError(f"line {n}: enum {name} has no 'end'")
                ls = _strip(lines[i]); i += 1
                if ls == 'end': break
                vals += ls.replace(',', ' ').split()
            for j, v in enumerate(vals): out.append(f'const {name}.{v} {j}')
            out.append(f'const {name}.count {len(vals)}')
            continue
        if k in ('table', 'bytes'):
            if k == 'bytes':
                m = re.match(r'\s*bytes\s+(\S+)\s+"((?:[^"\\]|\\.)*)"', s)
                if not m: raise PError(f"line {n}: bytes NAME \"text\"")
                data = list(m.group(2).encode().decode('unicode_escape').encode('latin-1'))
                name = m.group(1); out.append(f'const {name}.len {len(data)}')
            else:
                name = t[1]; data = []
                for x in t[2:]: data.append(int(x, 0))
                while s.endswith('\\') or False: break
            if not data: raise PError(f"line {n}: empty table")
            out += gen_table(name, data)
            continue
        if k == 'switch':
            sw.append([t[1], 0, False]); continue
        if k == 'case':
            st = sw[-1]
            if st[1]: out.append('else')
            out.append(f'if eq {st[0]} {t[1]}'); st[1] += 1; continue
        if k == 'default':
            st = sw[-1]
            if st[1]: out.append('else')
            continue
        if k == 'endswitch':
            st = sw.pop(); out += ['end'] * st[1]; continue
        if len(t) == 6 and t[1] == '=' and t[2] == 'get' and '.' in t[4]:
            sname, fld = t[4].split('.'); o, w = structs[sname][fld]
            out += field_access(f'{t[0]} = ld{w*8}', t[3], o, w, t[5], sname, structs[sname], n, tmpn); tmpn += 1; continue
        if k == 'put' and len(t) == 5 and '.' in t[2]:
            sname, fld = t[2].split('.'); o, w = structs[sname][fld]
            out += field_access(f'st{w*8} {t[1]}', None, o, w, t[3], sname, structs[sname], n, tmpn, val=t[4]); tmpn += 1; continue
        out.append(s)
    text = '\n'.join(out) + '\n'
    return text


def field_access(op, buf, off, w, base, sname, fields, n, tmpn, val=None):
    sh = {1: 0, 2: 1, 4: 2, 8: 3}[w]
    al = max(ww for _, ww in fields.values())
    seq = [f'__a = and {base} {al - 1}', 'assert eq __a 0', f'__a = add {base} {off}']
    if sh: seq.append(f'__a = shr __a {sh}')
    if val is None:
        dst, ldop = op.split(' = ')
        seq.append(f'{dst} = {ldop} {buf} __a')
    else:
        stop, b = op.split(' ')
        seq.append(f'{stop} {b} __a {val}')
    return seq


def gen_table(name, data):
    out = [f'fn {name} i:i64 -> i64', f'  if uge i {len(data)}', '  trap', '  end']
    def rec(lo, hi, ind):
        if hi - lo == 1:
            out.append(f'{ind}ret {data[lo]}'); return
        mid = (lo + hi) // 2
        out.append(f'{ind}if lt i {mid}'); rec(lo, mid, ind + ' ')
        out.append(f'{ind}else'); rec(mid, hi, ind + ' ')
        out.append(f'{ind}end')
    rec(0, len(data), '  ')
    out += ['  trap', 'endfn']
    return out


def load_module(spec, alias, ctx):
    path = find_module(spec, ctx)
    key = (os.path.realpath(path), alias)
    if key in ctx.loaded: return ''
    ctx.loaded[key] = True
    ctx.deps.append(path)
    sub = Ctx(os.path.dirname(path), ctx.search + [ctx.root, os.path.join(ctx.root, 'p_modules')]); sub.imports = ctx.imports
    src = open(path).read()
    text = expand(src, sub, alias, path)
    ctx.deps += sub.deps
    ctx.designs += sub.designs
    # namespace: fn names and consts get alias__ / alias. prefixes, host imports stay global
    fns = set(re.findall(r'^\s*fn\s+(\S+)', text, re.M))
    consts = set(re.findall(r'^\s*const\s+(\S+)', text, re.M))
    res = []
    for line in text.splitlines():
        body = line.split(';')[0]
        t = body.replace(',', ' ').split()
        if not t: continue
        if t[0] == 'import':
            res.append(body); continue
        new = []
        for j, x in enumerate(t):
            if t[0] == 'fn' and j == 1 and x in fns: x = f'{alias}__{x}'
            elif x in fns and j > 0 and t[j - 1] == 'call': x = f'{alias}__{x}'
            elif x in consts and not (t[0] == 'const' and j != 1 and False): x = f'{alias}.{x}' if not x.startswith(alias + '.') else x
            new.append(x)
        res.append(' '.join(new))
    return '\n'.join(res)


def rewrite_calls(text, aliases):
    """user code: `call alias.fn` -> alias__fn ; private (_x) names are refused"""
    out = []
    for line in text.splitlines():
        t = line.split(';')[0].replace(',', ' ').split()
        for j, x in enumerate(t):
            if j > 0 and t[j - 1] == 'call' and '.' in x:
                a, f = x.split('.', 1)
                if a in aliases:
                    if f.startswith('_'): raise PError(f"'{x}' is private to module {a}")
                    t[j] = f'{a}__{f}'
        out.append(' '.join(t))
    return '\n'.join(out) + '\n'


def preprocess(src, root='.', search=(), path='<input>'):
    """returns (core P text, designs list, dependency paths)"""
    ctx = Ctx(root, list(search))
    text = expand(src, ctx, None, path)
    aliases = {m.group(1) for m in re.finditer(r'^\s*([A-Za-z_]\w*)__', text, re.M)} | {k[1] for k in ctx.loaded}
    text = rewrite_calls(text, aliases)
    # hoist imports so they precede functions, drop duplicates
    imps, rest, seen = [], [], set()
    for line in text.splitlines():
        if line.startswith('import '):
            if line not in seen: seen.add(line); imps.append(line)
        else: rest.append(line)
    return '\n'.join(imps + rest) + '\n', ctx.designs, ctx.deps


def shake(mod, keep_prefix_free=True):
    """drop functions only reachable via module aliases (name contains '__') and never called"""
    reach, todo = set(), [i for i, f in enumerate(mod.funcs) if '__' not in f.name]
    while todo:
        x = todo.pop()
        if x in reach: continue
        reach.add(x)
        for ins in mod.funcs[x].body:
            if ins[0] == 'call': todo.append(ins[1])
    if len(reach) == len(mod.funcs): return mod
    remap = {old: new for new, old in enumerate(sorted(reach))}
    mod.funcs = [mod.funcs[i] for i in sorted(reach)]
    for f in mod.funcs:
        f.body = [(i[0], remap[i[1]], *i[2:]) if i[0] == 'call' else i for i in f.body]
    return mod
