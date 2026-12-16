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
import pexpr, pmo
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


class Text(str):
    """core-P text plus `origins`: for each output line (0-based), the (file, line, original text) it came from"""
    origins = ()


class Out(list):
    def __init__(self, fname, src_lines):
        super().__init__(); self.o, self.fname, self.cur, self.curtext = [], fname, 1, ''
    def append(self, s):
        super().append(s); self.o.append((self.fname, self.cur, self.curtext))
    def __iadd__(self, xs):
        for x in xs: self.append(x)
        return self
    def adopt(self, text):
        for line, org in zip(text.splitlines(), text.origins):
            super().append(line); self.o.append(org)


CHK = ('uadd_chk', 'usub_chk', 'umul_chk', 'sadd_chk', 'ssub_chk')
PRAGMAS = {}
DEVICES = {}
MODE = 'dev'   # dev | test | release; release removes `dassert` lines

def expand(src, ctx, alias=None, fname='<input>'):
    """returns core-P text (a Text carrying line origins)"""
    structs, tmpn, macros = {}, 0, {}
    out = Out(fname, src.splitlines())
    lines = src.splitlines()
    meta = [(k + 1, l.strip()) for k, l in enumerate(lines)]
    i = 0
    sw = []
    while i < len(lines):
        raw = lines[i]; i += 1; n, out.curtext = meta[i - 1]; out.cur = n
        s = _strip(raw)
        if not s:
            continue
        if s.startswith('fn '):
            s = pexpr.fn_line(s)             # untyped params are i64; buf16/buf32/buf64 set the width of s[i]
        low = None if re.match(r'^\w+\s*=\s*(value|moving)\b', s) else pexpr.lower(s, n)              # compact statements (a + b, s[i], f(x), if a < b) become core lines
        if low is not None:
            lines[i:i] = low; meta[i:i] = [(n, meta[i - 1][1])] * len(low); continue
        t = s.replace(',', ' ').split()
        k = t[0]
        if k == 'pragma':
            if len(t) >= 3 and t[1] == 'report': PRAGMAS['report'] = t[2]
            elif len(t) >= 3 and t[1] == 'mode': PRAGMAS['mode'] = t[2]
            else: raise PError(f"line {n}: unknown pragma (have: pragma report LEVEL, pragma mode MODE)")
            continue
        if k == 'dassert':
            if MODE == 'release': continue
            out.append('assert ' + ' '.join(t[1:])); continue
        if k == 'design':
            block = []
            while i < len(lines) and _strip(lines[i]) != 'enddesign':
                block.append(lines[i]); i += 1
            i += 1; ctx.designs.append('\n'.join(block)); continue
        if k == 'use' and len(t) == 2 and t[1] == 'motion':
            if not pmo.STATE.runtime:
                pmo.STATE.runtime = True
                out.adopt(expand(open(os.path.join(os.path.dirname(STD), 'lib', 'op.p')).read(), ctx, None, 'lib/op.p'))
            continue
        if k == 'use':
            spec = t[1]; al = t[3] if len(t) >= 4 and t[2] == 'as' else spec.split('.')[-1]
            out.adopt(load_module(spec, al, ctx)); continue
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
        if k == 'macro':
            body = []
            while i < len(lines) and _strip(lines[i]).split()[:1] != ['endmacro']:
                body.append(lines[i]); i += 1
                if i >= len(lines): raise PError(f"line {n}: macro {t[1]} has no 'endmacro'")
            i += 1; macros[t[1]] = (t[2:], body); continue
        if k == 'expand':
            if t[1] not in macros: raise PError(f"line {n}: unknown macro '{t[1]}' (have: {', '.join(macros) or 'none'})")
            ps, body = macros[t[1]]
            if len(t) - 2 != len(ps): raise PError(f"line {n}: macro {t[1]} takes {len(ps)} arguments ({' '.join(ps)})")
            tmpn += 1
            if tmpn > 20000: raise PError(f"line {n}: macro expansion limit reached (recursive macro?)")
            mp = dict(zip(ps, t[2:]))
            def sub(m, mp=mp, uid=tmpn):
                w = m.group(0)
                return mp[w] if w in mp else (mp[w[1:]] if w[1:] in mp else f'_m{uid}_{w[1:]}')
            exp = [re.sub(r'\$[A-Za-z_]\w*|(?<![\w.])[A-Za-z_]\w*(?![\w.])', lambda m: sub(m) if (m.group(0) in mp or m.group(0).startswith('$')) else m.group(0), b) for b in body]
            lines[i:i] = exp; meta[i:i] = [(n, f'expand {" ".join(t[1:])}')] * len(exp); continue
        # ---------------- oP (Motion P-Type): slots, springs, eases and choreographies, compiled to calls on lib/op.p
        if k in ('slot', 'spring', 'motion') and len(t) >= 2:
            pmo.declare(t, n, out); continue
        if k == 'anim':
            if len(t) < 2 or not re.match(r'^[A-Za-z_]\w*$', t[1]): raise PError(f"line {n}: anim NAME [PARAM ...]")
            body = []
            while True:
                if i >= len(lines): raise PError(f"line {n}: anim {t[1]} has no 'endanim'")
                ls = _strip(lines[i]); i += 1
                if ls == 'endanim': break
                if ls: body.append((i, ls.replace(',', ' ').split()))
            pmo.anim_block(t[1], t[2:], body, n, out); continue
        if k in ('play', 'tick', 'set', 'stop') or (len(t) >= 3 and t[1] == '=' and t[2] in ('value', 'moving')):
            if pmo.statement(t, n, out): continue
        # ---------------- tP (Test P-Type): tests, fuzzers and benchmarks live next to the code they check
        if k == 'test':                      # test NAME ... endtest  -> fn test_NAME -> i64 (0 = pass, a trap = fail)
            if len(t) < 2 or not re.match(r'^[A-Za-z_]\w*$', t[1]) or not all(c.startswith('!') for c in t[2:]): raise PError(f"line {n}: test NAME [!cap ...]")
            out.append(' '.join([f'fn test_{t[1]} -> i64'] + t[2:])); continue
        if k == 'endtest':
            out.append('ret 0'); out.append('endfn'); continue
        if k == 'expect':                    # expect CC A B : an assertion that names itself in the report
            if len(t) != 4: raise PError(f"line {n}: expect CC A B   (e.g. expect eq x 42)")
            out.append('assert ' + ' '.join(t[1:])); continue
        if k == 'bench':                     # bench NAME ... endbench -> fn bench_NAME -> i64, timed natively by `p test --bench`
            out.append(f'fn bench_{t[1]} -> i64'); continue
        if k == 'endbench':
            out.append('ret 0'); out.append('endfn'); continue
        if k == 'fuzz':                      # fuzz FN RUNS : differential VM vs native on random arguments, no trap allowed
            if len(t) != 3: raise PError(f"line {n}: fuzz FN RUNS")
            out.append(f'fn fuzz_{int(t[2], 0)}_{t[1]} -> i64'); out.append('ret 0'); out.append('endfn'); continue
        # ---------------- sP (System P-Type): device descriptions with register maps, checked at compile time
        if k == 'device':                    # device NAME mmio BASE SIZE | device NAME port BASE ; then reg NAME OFFSET WIDTH ... end
            if len(t) < 4 or t[2] not in ('mmio', 'port'): raise PError(f"line {n}: device NAME mmio BASE SIZE  |  device NAME port BASE")
            name, kind, base = t[1], t[2], int(t[3], 0)
            size = int(t[4], 0) if kind == 'mmio' else 0x10000 - base
            if kind == 'mmio':
                if len(t) != 5: raise PError(f"line {n}: device NAME mmio BASE SIZE")
                out.append(f'mmio {name} {hex(base)} {size}')
            regs = {}
            while True:
                if i >= len(lines): raise PError(f"line {n}: device {name} has no 'end'")
                ls = _strip(lines[i]); i += 1; n2 = i
                if not ls: continue
                if ls == 'end': break
                rt = ls.split()
                if rt[0] != 'reg' or len(rt) not in (4, 5): raise PError(f"line {n2}: in a device: reg NAME OFFSET WIDTH [ro|wo|rw]")
                rn, off, w = rt[1], int(rt[2], 0), int(rt[3], 0)
                mode = rt[4] if len(rt) == 5 else 'rw'
                if w not in (1, 2, 4, 8) or (kind == 'port' and w == 8): raise PError(f"line {n2}: register {rn}: width must be 1, 2, 4{' or 8' if kind == 'mmio' else ''} bytes")
                if off % w: raise PError(f"line {n2}: register {name}.{rn} at offset {off} is not aligned to its width {w}")
                if off + w > size: raise PError(f"line {n2}: register {name}.{rn} ends at {off + w}, past the device size {size}")
                if mode not in ('ro', 'wo', 'rw'): raise PError(f"line {n2}: register access must be ro, wo or rw")
                for o_, (oo, ww, _) in regs.items():
                    if off < oo + ww and oo < off + w: raise PError(f"line {n2}: register {name}.{rn} overlaps {name}.{o_}")
                regs[rn] = (off, w, mode)
                out.append(f'const {name}.{rn} {off}')
            DEVICES[name] = (kind, base, regs)
            continue
        if (k == 'wr' and len(t) == 3) or (len(t) == 4 and t[1] == '=' and t[2] == 'rd'):
            ref = t[1] if k == 'wr' else t[3]
            if '.' not in ref or ref.split('.')[0] not in DEVICES: raise PError(f"line {n}: {'wr DEVICE.REG VALUE' if k == 'wr' else 'x = rd DEVICE.REG'} (device not declared)")
            dn, rn = ref.split('.', 1); kind, base, regs = DEVICES[dn]
            if rn not in regs: raise PError(f"line {n}: device {dn} has no register {rn} (has: {', '.join(regs)})")
            off, w, mode = regs[rn]
            if k == 'wr' and mode == 'ro': raise PError(f"line {n}: {dn}.{rn} is read-only")
            if k != 'wr' and mode == 'wo': raise PError(f"line {n}: {dn}.{rn} is write-only")
            if kind == 'mmio':
                out.append(f'__dev = mmio {dn}')
                if k == 'wr': out.append(f'st{w * 8} __dev {off // w} {t[2]}')
                else: out.append(f'{t[0]} = ld{w * 8} __dev {off // w}')
            else:
                op = {1: 'b', 2: 'w', 4: 'l'}[w]
                if k == 'wr': out.append(f'out{op} {hex(base + off)} {t[2]}')
                else: out.append(f'{t[0]} = in{op} {hex(base + off)}')
            continue
        # ---------------- qP (Query P-Type): typed queries over arrays of structs, compiled to one loop
        if len(t) >= 5 and t[1] == '=' and t[2] == 'query':
            # x = query count|sum|min|max|first BUF Struct[.field] [where Struct.field CC VALUE [and Struct.field CC VALUE]]
            agg, buf, tgt = t[3], t[4], t[5] if len(t) > 5 else None
            if agg not in ('count', 'sum', 'min', 'max', 'first') or tgt is None: raise PError(f"line {n}: x = query count|sum|min|max|first BUF Struct[.field] [where Struct.field CC VALUE]")
            sname = tgt.split('.')[0]
            if sname not in structs: raise PError(f"line {n}: query over unknown struct '{sname}'")
            if agg in ('sum', 'min', 'max') and '.' not in tgt: raise PError(f"line {n}: query {agg} needs a field: {sname}.FIELD")
            conds, rest = [], t[6:]
            if rest:
                if rest[0] != 'where': raise PError(f"line {n}: expected 'where' after the query target")
                rest = rest[1:]
                while rest:
                    if len(rest) < 3: raise PError(f"line {n}: where Struct.field CC VALUE")
                    f_, cc, v_ = rest[:3]; rest = rest[3:]
                    if f_.split('.')[0] != sname or f_.split('.')[1] not in structs[sname]: raise PError(f"line {n}: '{f_}' is not a field of {sname}")
                    if cc not in ('eq', 'ne', 'lt', 'le', 'gt', 'ge', 'ult', 'ule', 'ugt', 'uge'): raise PError(f"line {n}: unknown comparison '{cc}'")
                    conds.append((f_.split('.')[1], cc, v_))
                    if rest:
                        if rest[0] != 'and': raise PError(f"line {n}: conditions are joined with 'and'")
                        rest = rest[1:]
            tmpn += 1; u = f'_q{tmpn}'
            out.append(f'{u}n = len {buf}'); out.append(f'{u}n = udiv {u}n {sname}.size')
            init = {'count': '0', 'sum': '0', 'min': '0x7fffffffffffffff', 'max': '-9223372036854775808', 'first': '-1'}[agg]
            out.append(f'{u}a = {init}')
            out.append(f'for {u}i 0 {u}n')
            out.append(f'  {u}b = mul {u}i {sname}.size')
            def fld(fn_, dst):
                o_, w_ = structs[sname][fn_]
                return [f'  {u}o = add {u}b {o_}', f'  {u}o = shr {u}o {[1, 2, 4, 8].index(w_)}', f'  {dst} = ld{w_ * 8} {buf} {u}o']
            for f_, cc, v_ in conds:
                out += fld(f_, f'{u}c'); out.append(f'  if {cc} {u}c {v_}')
            if agg == 'count': out.append(f'  {u}a = add {u}a 1')
            elif agg == 'first':
                out.append(f'  if lt {u}a 0'); out.append(f'    {u}a = {u}i'); out.append('  end')
            else:
                out += fld(tgt.split('.')[1], f'{u}v')
                if agg == 'sum': out.append(f'  {u}a = add {u}a {u}v')
                else:
                    out.append(f'  if {"lt" if agg == "min" else "gt"} {u}v {u}a'); out.append(f'    {u}a = {u}v'); out.append('  end')
            out += ['  end'] * len(conds)
            out.append('end')
            out.append(f'{t[0]} = {u}a')
            continue
        if k == 'dispatch':   # dispatch NAME p:i64 ... -> i64 : f1 f2 f3   (safe indirect call: selector index, traps when out of range)
            if ':' not in t: raise PError(f"line {n}: dispatch NAME PARAM:TYPE... [-> i64] : FN FN ...")
            c = t.index(':'); head, fns = t[2:c], t[c + 1:]
            names = [h.split(':')[0] for h in head if ':' in h and h != '->']
            ret = '-> i64' in ' '.join(head)
            sig = ' '.join(h for h in head)
            out.append(f'fn {t[1]} sel:i64 {sig}')
            for j, fn_ in enumerate(fns):
                out.append(f'if eq sel {j}')
                if ret: out.append(f'  _dr = call {fn_} {" ".join(names)}'); out.append('  ret _dr')
                else: out.append(f'  call {fn_} {" ".join(names)}'); out.append('  ret')
                out.append('end')
            out.append('trap'); out.append('endfn'); continue
        if len(t) >= 4 and t[1] == '=' and t[2] in CHK:
            op, a, b = t[2], t[3], t[4] if len(t) > 4 else None
            if b is None: raise PError(f"line {n}: {op} needs two operands")
            x = t[0]
            if op == 'uadd_chk': out += [f'_ck = add {a} {b}', f'if ult _ck {a}', 'trap', 'end']
            elif op == 'usub_chk': out += [f'if ult {a} {b}', 'trap', 'end', f'_ck = sub {a} {b}']
            elif op == 'umul_chk': out += [f'_ck = mul {a} {b}', f'if ne {a} 0', f'_cq = udiv _ck {a}', f'if ne _cq {b}', 'trap', 'end', 'end']
            elif op == 'sadd_chk': out += [f'_ck = add {a} {b}', f'_c1 = xor {a} _ck', f'_c2 = xor {b} _ck', '_c1 = and _c1 _c2', 'if lt _c1 0', 'trap', 'end']
            elif op == 'ssub_chk': out += [f'_ck = sub {a} {b}', f'_c1 = xor {a} {b}', f'_c2 = xor {a} _ck', '_c1 = and _c1 _c2', 'if lt _c1 0', 'trap', 'end']
            out.append(f'{x} = _ck'); continue
        if len(t) >= 4 and t[1] == '=' and t[2] == 'try':   # x = try call f a b : propagate negative error codes
            out += [' '.join([t[0], '='] + t[3:]), f'if lt {t[0]} 0', f'ret {t[0]}', 'end']; continue
        if k == 'try':
            out += ['_try = ' + ' '.join(t[1:]), 'if lt _try 0', 'ret _try', 'end']; continue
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
    text = Text('\n'.join(out) + '\n'); text.origins = out.o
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


def _empty():
    t = Text(''); t.origins = []; return t


def load_module(spec, alias, ctx):
    path = find_module(spec, ctx)
    key = (os.path.realpath(path), alias)
    if key in ctx.loaded: return _empty()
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
    res, ro = [], []
    for line, org in zip(text.splitlines(), text.origins):
        body = line.split(';')[0]
        t = body.replace(',', ' ').split()
        if not t: continue
        ro.append(org)
        if t[0] == 'import':
            res.append(body); continue
        new = []
        for j, x in enumerate(t):
            if t[0] == 'fn' and j == 1 and x in fns: x = f'{alias}__{x}'
            elif x in fns and j > 0 and t[j - 1] == 'call': x = f'{alias}__{x}'
            elif x in consts and not (t[0] == 'const' and j != 1 and False): x = f'{alias}.{x}' if not x.startswith(alias + '.') else x
            new.append(x)
        res.append(' '.join(new))
    r = Text('\n'.join(res) + ('\n' if res else '')); r.origins = ro
    return r


def rewrite_calls(text, aliases):
    """user code: `call alias.fn` -> alias__fn ; private (_x) names are refused"""
    out = []
    for line in text.splitlines():
        t = line.split(';')[0].replace(',', ' ').split()
        if not t: out.append(line); continue
        for j, x in enumerate(t):
            if j > 0 and t[j - 1] == 'call' and '.' in x:
                a, f = x.split('.', 1)
                if a in aliases:
                    if f.startswith('_'): raise PError(f"'{x}' is private to module {a}")
                    t[j] = f'{a}__{f}'
        out.append(' '.join(t))
    r = Text('\n'.join(out) + '\n'); r.origins = text.origins
    return r


def preprocess(src, root='.', search=(), path='<input>'):
    """returns (core P text, designs list, dependency paths)"""
    ctx = Ctx(root, list(search)); DEVICES.clear(); pmo.reset()
    text = expand(src, ctx, None, path)
    aliases = {m.group(1) for m in re.finditer(r'^\s*([A-Za-z_]\w*)__', text, re.M)} | {k[1] for k in ctx.loaded}
    text = rewrite_calls(text, aliases)
    # hoist imports so they precede functions, drop duplicates
    imps, rest, seen, io, ro = [], [], set(), [], []
    for line, org in zip(text.splitlines(), text.origins):
        if line.startswith('import '):
            if line not in seen: seen.add(line); imps.append(line); io.append(org)
        else: rest.append(line); ro.append(org)
    r = Text('\n'.join(imps + rest) + '\n'); r.origins = io + ro
    return r, ctx.designs, ctx.deps


def shake(mod, keep_prefix_free=True):
    """drop functions only reachable via module aliases (name contains '__') and never called"""
    reach, todo = set(), [i for i, f in enumerate(mod.funcs) if '__' not in f.name or f.name == '__task']
    for S in getattr(mod, 'sigs', []):
        todo += S.members                       # anything that may be reached through a function handle stays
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
    for S in getattr(mod, 'sigs', []):
        S.members = [remap[m] for m in S.members]
    return mod
