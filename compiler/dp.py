#!/usr/bin/env python3
"""dP (Design P): CSS-like styling + a small reactive script language, built into P.
One source compiles to (a) a self-contained HTML page with real CSS and JavaScript, (b) a static SVG snapshot computed by dP's own
layout engine, (c) a runtime for tests. Handlers can call P functions (compiled to JS for the browser, run on the P VM for snapshots).
Grammar sketch (see docs/dP.md for the full reference):
  :root { --bg: #F7F8FA; }                        theme variables, used as var(--bg)
  state count = 0                                 reactive state
  fn bump(n) { count += n }                       script functions (may call P functions)
  .btn { padding: 8 16; bg: var(--primary); }     CSS-like rules: tag, .class, #id, :hover, a b, a > b, @media (max-width: 600)
  view { col.card { text "Count {count}"  button.btn "+" on click { bump(1) } } }
"""
import re, os, sys, json, math, html

# ------------------------------------------------------------------ lexer
class DPError(Exception): pass

class Tok:
    __slots__ = ('t', 'v', 'pos', 'end', 'line')
    def __init__(s, t, v, pos, end, line): s.t, s.v, s.pos, s.end, s.line = t, v, pos, end, line
    def __repr__(s): return f'{s.t}:{s.v!r}'

TOKEN = re.compile(r'''(?P<ws>\s+)|(?P<c1>//[^\n]*)|(?P<c2>/\*.*?\*/)|(?P<str>"(?:[^"\\]|\\.)*")|(?P<color>\#[0-9a-fA-F]{3,8}\b)
 |(?P<num>\d+(?:\.\d+)?(?:%|px|em|rem|s|ms)?)|(?P<id>--[A-Za-z0-9_-]+|[A-Za-z_][A-Za-z0-9_]*(?:-[A-Za-z_][A-Za-z0-9_]*)*)
 |(?P<sym>\.\.|\+=|-=|\*=|/=|==|!=|<=|>=|&&|\|\||[{}()\[\];:,.=<>+\-*/%!?#@&|])''', re.S | re.X)

def lex(src):
    toks, i, line = [], 0, 1
    while i < len(src):
        m = TOKEN.match(src, i)
        if not m: raise DPError(f"line {line}: unexpected character {src[i]!r}")
        k = m.lastgroup; text = m.group()
        if k not in ('ws', 'c1', 'c2'):
            toks.append(Tok({'str': 'str', 'color': 'color', 'num': 'num', 'id': 'id', 'sym': 'sym'}[k], text, i, m.end(), line))
        line += text.count('\n'); i = m.end()
    toks.append(Tok('eof', '', len(src), len(src), line))
    return toks

# ------------------------------------------------------------------ parser
EVENTS = ('click', 'input', 'change', 'hover', 'focus', 'blur', 'key')
class Parser:
    def __init__(self, src):
        self.src, self.toks, self.i = src, lex(src), 0
        self.states, self.fns, self.rules, self.vars, self.view, self.links = [], {}, [], {}, None, []
        self.hid = 0
    # -- helpers
    @property
    def cur(self): return self.toks[self.i]
    def peek(self, n=1): return self.toks[min(self.i + n, len(self.toks) - 1)]
    def err(self, msg): raise DPError(f"line {self.cur.line}: {msg}")
    def eat(self, v=None, t=None):
        c = self.cur
        if (v is not None and c.v != v) or (t is not None and c.t != t):
            self.err(f"expected {v or t} but found {c.v or 'end of file'!r}")
        self.i += 1; return c
    def at(self, v): return self.cur.v == v and self.cur.t in ('sym', 'id')
    def accept(self, v):
        if self.at(v): self.i += 1; return True
        return False
    # -- program
    def program(self):
        while self.cur.t != 'eof':
            c = self.cur
            if c.v == 'state' and c.t == 'id':
                self.i += 1; n = self.eat(t='id').v; self.eat('='); self.states.append((n, self.expr()))
            elif c.v == 'fn' and c.t == 'id':
                self.i += 1; n = self.eat(t='id').v; self.eat('('); ps = []
                while not self.at(')'):
                    ps.append(self.eat(t='id').v); self.accept(',')
                self.eat(')'); self.fns[n] = (ps, self.block_stmts())
            elif c.v == 'view' and c.t == 'id':
                self.i += 1; self.eat('{'); self.view = self.nodes(); self.eat('}')
            elif c.v == 'link' and c.t == 'id':
                self.i += 1; self.links.append(eval_str(self.eat(t='str').v))
            elif c.v == '@':
                self.i += 1; self.eat('media'); cond = self.src[self.eat('(').end:self.find_sym(')').pos]
                self.eat(')'); self.eat('{')
                while not self.at('}'): self.rule(cond.strip())
                self.eat('}')
            else:
                self.rule(None)
        return self
    def find_sym(self, v):
        j = self.i
        while self.toks[j].v != v:
            if self.toks[j].t == 'eof': self.err(f"missing {v!r}")
            j += 1
        self.i = j; return self.toks[j]
    def rule(self, media):
        start = self.cur.pos; self.find_sym('{'); sel = self.src[start:self.cur.pos].strip(); self.eat('{')
        decls = []
        while not self.at('}'):
            p = self.eat(t='id').v; self.eat(':'); vs = []
            while not (self.at(';') or self.at('}')):
                if self.cur.t == 'eof': self.err("unterminated rule")
                vs.append(self.cur); self.i += 1
            self.accept(';')
            val = ''
            for t in vs: val += (' ' if val and not (t.v == ')' or val.endswith('(')) and t.v != '(' else '') + t.v
            if p.startswith('--') and sel.strip() == ':root': self.vars[p] = val
            else: decls.append((p, val))
        self.eat('}')
        if sel.strip() != ':root': self.rules.append(dict(sel=sel, decls=decls, media=media, order=len(self.rules)))
    # -- view nodes
    def nodes(self):
        out = []
        while not self.at('}') and self.cur.t != 'eof':
            out.append(self.node())
        return out
    def node(self):
        c = self.cur
        if c.t == 'id' and c.v == 'if':
            self.i += 1; cond = self.expr(); self.eat('{'); a = self.nodes(); self.eat('}'); b = []
            if self.at('else'):
                self.i += 1
                if self.at('if'): b = [self.node()]
                else: self.eat('{'); b = self.nodes(); self.eat('}')
            return dict(k='if', cond=cond, then=a, els=b)
        if c.t == 'id' and c.v == 'for':
            self.i += 1; v = self.eat(t='id').v; self.eat('in'); lo = self.expr(); hi = None
            if self.accept('..'): hi = self.expr()
            self.eat('{'); body = self.nodes(); self.eat('}')
            return dict(k='for', var=v, lo=lo, hi=hi, body=body)
        tag = self.eat(t='id').v; cls, nid = [], None
        while self.cur.v in ('.', '#') and self.cur.pos == self.toks[self.i - 1].end:
            d = self.cur.v; self.i += 1; n = self.eat(t='id').v
            if d == '.': cls.append(n)
            else: nid = n
        attrs, text, handlers, children = {}, None, [], []
        while True:
            c = self.cur
            if c.t == 'id' and self.peek().v == '=' and c.v not in EVENTS and self.peek(2).v != '=':
                self.i += 2; attrs[c.v] = self.expr_atomish()
            elif c.t == 'str' and text is None:
                self.i += 1; text = self.interp(c.v, c.line)
            elif c.v == '(' and text is None:
                self.i += 1; text = ('interp', [self.expr()]); self.eat(')')
            elif c.t == 'id' and c.v == 'on' and self.peek().t == 'id':
                self.i += 1; ev = self.eat(t='id').v; handlers.append((ev, self.block_stmts()))
            elif c.v == '{':
                self.i += 1; children = self.nodes(); self.eat('}'); break
            else: break
        return dict(k='el', tag=tag, cls=cls, id=nid, attrs=attrs, text=text, handlers=handlers, children=children, line=self.cur.line)
    def expr_atomish(self):
        c = self.cur
        if c.t == 'str': self.i += 1; return self.interp(c.v, c.line)
        if c.v == '(':
            self.i += 1; e = self.expr(); self.eat(')'); return e
        return self.unary()
    def interp(self, raw, line):
        s = eval_str(raw); parts, i = [], 0
        for m in re.finditer(r'\{([^{}]*)\}', s):
            if m.start() > i: parts.append(('str', s[i:m.start()]))
            sub = Parser(m.group(1)); parts.append(sub.expr())
            if sub.cur.t != 'eof': raise DPError(f"line {line}: bad expression in string: {{{m.group(1)}}}")
            i = m.end()
        if i < len(s) or not parts: parts.append(('str', s[i:]))
        return ('interp', parts)
    # -- statements
    def block_stmts(self):
        self.eat('{'); out = []
        while not self.at('}'):
            if self.cur.t == 'eof': self.err("missing '}'")
            out.append(self.stmt()); self.accept(';')
        self.eat('}'); return out
    def stmt(self):
        c = self.cur
        if c.v == 'if' and c.t == 'id':
            self.i += 1; cond = self.expr(); a = self.block_stmts(); b = []
            if self.at('else'):
                self.i += 1; b = [self.stmt()] if self.at('if') else self.block_stmts()
            return ('if', cond, a, b)
        if c.v == 'return' and c.t == 'id':
            self.i += 1; return ('return', self.expr())
        if c.t == 'id' and self.peek().v in ('=', '+=', '-=', '*=', '/='):
            op = self.peek().v; self.i += 2; e = self.expr()
            return ('set', c.v, e if op == '=' else ('bin', op[0], ('var', c.v), e))
        e = self.expr()
        if e[0] != 'call': self.err("statement must be an assignment, if, return or call")
        return ('expr', e)
    # -- expressions
    PREC = [['||'], ['&&'], ['==', '!='], ['<', '<=', '>', '>='], ['+', '-'], ['*', '/', '%']]
    def expr(self):
        c = self.binary(0)
        if self.at('?'):
            self.i += 1; a = self.expr(); self.eat(':'); b = self.expr(); return ('cond', c, a, b)
        return c
    def binary(self, lvl):
        if lvl == len(self.PREC): return self.unary()
        a = self.binary(lvl + 1)
        while self.cur.t == 'sym' and self.cur.v in self.PREC[lvl]:
            op = self.cur.v; self.i += 1; a = ('bin', op, a, self.binary(lvl + 1))
        return a
    def unary(self):
        if self.cur.t == 'sym' and self.cur.v in ('-', '!'):
            op = self.cur.v; self.i += 1; return ('un', op, self.unary())
        return self.atom()
    def atom(self):
        c = self.cur
        if c.t == 'num':
            self.i += 1; m = re.match(r'[\d.]+', c.v); return ('num', float(m.group()))
        if c.t == 'str': self.i += 1; return self.interp(c.v, c.line)
        if c.t == 'color': self.i += 1; return ('str', c.v)
        if c.v == '(':
            self.i += 1; e = self.expr(); self.eat(')'); return e
        if c.t == 'id':
            self.i += 1
            if c.v in ('true', 'false'): return ('bool', c.v == 'true')
            if self.at('('):
                self.i += 1; args = []
                while not self.at(')'):
                    args.append(self.expr()); self.accept(',')
                self.eat(')'); return ('call', c.v, args)
            return ('var', c.v)
        self.err(f"unexpected {c.v or 'end of file'!r} in expression")

def eval_str(raw):
    return bytes(raw[1:-1], 'utf-8').decode('unicode_escape').encode('latin-1').decode('utf-8') if '\\' in raw else raw[1:-1]

# ------------------------------------------------------------------ evaluation
def fmt(x):
    if isinstance(x, bool): return 'true' if x else 'false'
    if isinstance(x, float):
        if x != x: return 'NaN'
        if x == int(x) and abs(x) < 1e21: return str(int(x))
        return repr(x)
    return str(x)

BUILTINS = {
    'min': min, 'max': max, 'abs': abs, 'floor': lambda x: float(math.floor(x)), 'ceil': lambda x: float(math.ceil(x)),
    'round': lambda x: float(math.floor(x + 0.5)), 'sqrt': math.sqrt, 'str': fmt, 'len': len, 'int': lambda x: float(int(float(x))),
    'clamp': lambda x, lo, hi: max(lo, min(hi, x)), 'pad': lambda s, n: fmt(s).rjust(int(n), '0'),
}

class Ret(Exception):
    def __init__(s, v): s.v = v

class Runtime:
    def __init__(self, prog, pmod=None):
        self.p, self.pmod, self.S = prog, pmod, {}
        for n, e in prog.states: self.S[n] = self.ev(e, {})
    def ev(self, e, loc):
        k = e[0]
        if k == 'num': return e[1]
        if k == 'str': return e[1]
        if k == 'bool': return e[1]
        if k == 'interp': return ''.join(fmt(self.ev(x, loc)) if x[0] != 'str' else x[1] for x in e[1]) if not (len(e[1]) == 1 and e[1][0][0] != 'str') else self.ev(e[1][0], loc)
        if k == 'var':
            n = e[1]
            if n in loc: return loc[n]
            if n in self.S: return self.S[n]
            raise DPError(f"unknown name '{n}' (declare it with: state {n} = 0)")
        if k == 'un': v = self.ev(e[2], loc); return -v if e[1] == '-' else (not v)
        if k == 'cond': return self.ev(e[2], loc) if self.ev(e[1], loc) else self.ev(e[3], loc)
        if k == 'bin':
            op = e[1]
            if op == '&&': a = self.ev(e[2], loc); return self.ev(e[3], loc) if a else a
            if op == '||': a = self.ev(e[2], loc); return a if a else self.ev(e[3], loc)
            a, b = self.ev(e[2], loc), self.ev(e[3], loc)
            if op == '+': return fmt(a) + fmt(b) if isinstance(a, str) or isinstance(b, str) else a + b
            if op == '-': return a - b
            if op == '*': return a * b
            if op == '/': return a / b if b else (math.copysign(math.inf, a) if a else math.nan)
            if op == '%': return math.fmod(a, b) if b else math.nan
            return {'==': a == b, '!=': a != b, '<': a < b, '<=': a <= b, '>': a > b, '>=': a >= b}[op]
        if k == 'call':
            n, args = e[1], [self.ev(a, loc) for a in e[2]]
            if n in self.p.fns: return self.callfn(n, args)
            if n in BUILTINS: return BUILTINS[n](*args)
            if self.pmod is not None and self.pmod.func(n) is not None: return self.callp(n, args)
            raise DPError(f"unknown function '{n}'")
        raise DPError(f"bad expression {e}")
    def callp(self, n, args):
        from pcore import run_vm, s64, M64
        import struct
        f = self.pmod.funcs[self.pmod.func(n)]
        fl = n.endswith('_f64')
        a = [struct.unpack('<Q', struct.pack('<d', float(x)))[0] if fl else int(x) & M64 for x in args]
        r = run_vm(self.pmod, n, a)
        if f.ret is None: return 0.0
        return struct.unpack('<d', struct.pack('<Q', r & M64))[0] if fl else float(s64(r))
    def callfn(self, n, args):
        ps, body = self.p.fns[n]
        if len(args) != len(ps): raise DPError(f"{n} takes {len(ps)} arguments")
        loc = dict(zip(ps, args))
        try: self.exec(body, loc)
        except Ret as r: return r.v
        return 0.0
    def exec(self, stmts, loc):
        for s in stmts:
            if s[0] == 'set':
                v = self.ev(s[2], loc)
                if s[1] in self.S or s[1] not in loc and s[1] in self.S: self.S[s[1]] = v
                else: loc[s[1]] = v
            elif s[0] == 'if': self.exec(s[2] if self.ev(s[1], loc) else s[3], loc)
            elif s[0] == 'return': raise Ret(self.ev(s[1], loc))
            else: self.ev(s[1], loc)
    # -- view -> resolved tree
    def build(self):
        self.handlers = []
        root = dict(tag='view', cls=[], id=None, attrs={}, text=None, children=self.expand(self.p.view or [], {}, ()), path=())
        return root
    def expand(self, nodes, loc, path):
        out = []
        for j, n in enumerate(nodes):
            p = path + (j,)
            if n['k'] == 'if':
                out += self.expand(n['then'] if self.ev(n['cond'], loc) else n['els'], loc, p)
            elif n['k'] == 'for':
                lo = self.ev(n['lo'], loc); hi = self.ev(n['hi'], loc) if n['hi'] is not None else None
                if hi is None: lo, hi = 0, lo
                for x in range(int(lo), min(int(hi), int(lo) + 5000)):
                    out += self.expand(n['body'], dict(loc, **{n['var']: float(x)}), p + (x,))
            else:
                r = dict(tag=n['tag'], cls=n['cls'], id=n['id'], attrs={k: self.ev(v, loc) for k, v in n['attrs'].items()},
                         text=fmt(self.ev(n['text'], loc)) if n['text'] is not None else None, path=p, loc=loc, ast=n)
                r['children'] = self.expand(n['children'], loc, p)
                out.append(r)
        return out
    # -- interaction (tests and static snapshots)
    def fire(self, node, event, value=None):
        for ev, body in node['ast']['handlers']:
            if ev == event:
                loc = dict(node['loc'])
                if value is not None: loc['value'] = value
                self.exec(body, loc)
        bind = node['ast']['attrs'].get('bind')
        if event == 'input' and bind is not None and bind[0] == 'var' and value is not None: self.S[bind[1]] = value
    def find(self, tree, text=None, id=None, cls=None, tag=None):
        out = []
        def walk(n):
            if ((text is None or n['text'] == text) and (id is None or n['id'] == id) and (cls is None or cls in n['cls']) and (tag is None or n['tag'] == tag)) and n is not tree:
                out.append(n)
            for c in n['children']: walk(c)
        walk(tree); return out

# ------------------------------------------------------------------ style
DEFAULT_CSS = {
    'row': {'direction': 'row'}, 'col': {'direction': 'column'}, 'box': {'direction': 'column'}, 'view': {'direction': 'column'},
    'button': {'padding': '8 16', 'bg': '#2b3340', 'color': '#ffffff', 'radius': '8', 'text-align': 'center', 'direction': 'row', 'justify': 'center', 'cursor': 'pointer'},
    'input': {'padding': '8 12', 'border': '1 #5b6675', 'radius': '6', 'width': '160', 'direction': 'row'},
    'progress': {'height': '8', 'bg': '#2b3340', 'radius': '4', 'direction': 'row'},
    'divider': {'height': '1', 'bg': '#2b3340'}, 'spacer': {'grow': '1'},
}
def parse_selector(sel):
    """'a.b > c:hover d' -> list of (combinator, compound) with compound = dict(tag, cls, id, pseudo)"""
    parts, comb = [], ' '
    for tok in re.findall(r'>|[^\s>]+', sel):
        if tok == '>': comb = '>'; continue
        m = re.match(r'^([A-Za-z_*][\w-]*)?((?:\.[\w-]+)*)(#[\w-]+)?((?::[\w-]+)*)$', tok)
        if not m: raise DPError(f"bad selector '{sel}'")
        parts.append((comb, dict(tag=m.group(1), cls=m.group(2).split('.')[1:], id=(m.group(3) or '')[1:] or None, pseudo=m.group(4).split(':')[1:])))
        comb = ' '
    return parts
def match_compound(c, n, pseudo):
    if c['tag'] not in (None, '*', n['tag']): return False
    if any(x not in n['cls'] for x in c['cls']): return False
    if c['id'] and c['id'] != n['id']: return False
    return all(p in pseudo for p in c['pseudo'])
def match(parts, n, anc, pseudo):
    if not match_compound(parts[-1][1], n, pseudo): return False
    if len(parts) == 1: return True
    comb, rest = parts[-1][0], parts[:-1]
    if comb == '>': return bool(anc) and match(rest, anc[-1], anc[:-1], ())
    for i in range(len(anc) - 1, -1, -1):
        if match(rest, anc[i], anc[:i], ()): return True
    return False
def spec(parts): return sum(100 * bool(c['id']) + 10 * (len(c['cls']) + len(c['pseudo'])) + bool(c['tag']) for _, c in parts)

ALIAS = {'flex-direction': 'direction', 'flex-grow': 'grow', 'align-items': 'align', 'justify-content': 'justify', 'background': 'bg', 'background-color': 'bg',
         'border-radius': 'radius', 'font-size': 'size', 'font-weight': 'weight', 'text-align': 'text-align', 'font': 'size'}
def norm_prop(p): return ALIAS.get(p, p)

def num(v, default=0.0):
    m = re.match(r'-?[\d.]+', str(v)); return float(m.group()) if m else default

def sides(v):
    a = [num(x) for x in str(v).split()] or [0.0]
    if len(a) == 1: a *= 4
    elif len(a) == 2: a = [a[0], a[1], a[0], a[1]]
    elif len(a) == 3: a = [a[0], a[1], a[2], a[1]]
    return a[:4]

def computed(node, anc, prog, width, pseudo=()):
    st = dict(DEFAULT_CSS.get(node['tag'], {}))
    hits = []
    for r in prog.rules:
        if r['media'] is not None:
            m = re.match(r'\s*(max|min)-width\s*:\s*(\d+)', r['media'])
            if not m or (m.group(1) == 'max' and width > int(m.group(2))) or (m.group(1) == 'min' and width < int(m.group(2))): continue
        for s in r['sel'].split(','):
            parts = parse_selector(s.strip())
            if match(parts, node, anc, pseudo): hits.append((spec(parts), r['order'], r))
    for _, _, r in sorted(hits, key=lambda h: (h[0], h[1])):
        for p, v in r['decls']: st[norm_prop(p)] = v
    if node['attrs'].get('s'):
        for d in str(node['attrs']['s']).split(';'):
            if ':' in d: p, v = d.split(':', 1); st[norm_prop(p.strip())] = v.strip()
    def var(v):
        for _ in range(4):
            v = re.sub(r'var\((--[\w-]+)\s*(?:,\s*([^)]*))?\)', lambda m: prog.vars.get(m.group(1), m.group(2) or '#888'), str(v))
        return v
    return {k: var(v) for k, v in st.items()}

# ------------------------------------------------------------------ layout + SVG
class Box:
    __slots__ = ('n', 'st', 'kids', 'w', 'h', 'x', 'y', 'fs', 'pad', 'mar', 'tw')

def build_boxes(node, anc, prog, width, inherit, hover=None):
    b = Box(); b.n = node
    ps = ('hover',) if hover and hover == node.get('id') else ()
    b.st = computed(node, anc, prog, width, ps)
    st = b.st
    fs = num(st.get('size'), inherit['size']); col = st.get('color', inherit['color'])
    st.setdefault('color', col); b.fs = fs
    b.pad, b.mar = sides(st.get('padding', 0)), sides(st.get('margin', 0))
    inh = dict(size=fs, color=col)
    b.kids = [build_boxes(c, anc + [node], prog, width, inh, hover) for c in node['children']]
    if node['text'] is not None and node['tag'] in ('text', 'button', 'input'): b.tw = len(node['text']) * fs * (0.6 if num(st.get('weight'), 400) >= 600 else 0.56)
    else: b.tw = 0
    return b

def measure(b, avail_w):
    """intrinsic outer size of box b (including margin)"""
    st, n = b.st, b.n
    horiz = st.get('direction', 'column') == 'row'
    gap = num(st.get('gap'), 0)
    pw, ph = b.pad[1] + b.pad[3], b.pad[0] + b.pad[2]
    if n['tag'] == 'input' and n['text'] is None:
        cw, chh = 0, b.fs * 1.3
    elif b.tw or (n['tag'] in ('text', 'button') and not b.kids):
        cw, chh = b.tw, b.fs * 1.3
    else:
        ms = [measure(k, avail_w) for k in b.kids]
        if horiz: cw = sum(m[0] for m in ms) + gap * max(0, len(ms) - 1); chh = max([m[1] for m in ms] or [0])
        else: cw = max([m[0] for m in ms] or [0]); chh = sum(m[1] for m in ms) + gap * max(0, len(ms) - 1)
    w = num(st['width']) if 'width' in st and '%' not in st['width'] and st['width'] != 'auto' else (avail_w * num(st['width']) / 100 if '%' in st.get('width', '') else cw + pw)
    h = num(st['height']) if 'height' in st and '%' not in st['height'] and st['height'] != 'auto' else chh + ph
    if n['tag'] == 'input' and 'width' not in st: w = 160
    b.w, b.h = w, h
    return w + b.mar[1] + b.mar[3], h + b.mar[0] + b.mar[2]

def place(b, x, y, w, h, out, prog):
    """outer rect (x, y, w, h) allotted to b; margin is inside it"""
    m = b.mar; b.x, b.y, b.w, b.h = x + m[3], y + m[0], w - m[1] - m[3], h - m[0] - m[2]
    out.append(b)
    st = b.st; horiz = st.get('direction', 'column') == 'row'; gap = num(st.get('gap'), 0)
    ix, iy = b.x + b.pad[3], b.y + b.pad[0]; iw, ih = b.w - b.pad[1] - b.pad[3], b.h - b.pad[0] - b.pad[2]
    if not b.kids: return
    sizes = [measure(k, iw) for k in b.kids]
    main_total = sum((s[0] if horiz else s[1]) for s in sizes) + gap * (len(b.kids) - 1)
    avail = (iw if horiz else ih)
    grow = [num(k.st.get('grow'), 0) for k in b.kids]; gsum = sum(grow); free = avail - main_total
    just = st.get('justify', 'start'); pos = 0.0; extra_gap = 0.0
    if gsum == 0 and free > 0:
        if just == 'center': pos = free / 2
        elif just == 'end': pos = free
        elif just == 'between' and len(b.kids) > 1: extra_gap = free / (len(b.kids) - 1)
        elif just == 'around': extra_gap = free / len(b.kids); pos = extra_gap / 2
    cur = (ix if horiz else iy) + pos
    align = st.get('align', 'stretch')
    for k, s, g in zip(b.kids, sizes, grow):
        main = (s[0] if horiz else s[1]) + (free * g / gsum if gsum and free > 0 else 0)
        cross_avail = ih if horiz else iw; cross = s[1] if horiz else s[0]
        explicit = ('height' if horiz else 'width') in k.st
        if align == 'stretch' and not explicit: cross = cross_avail
        off = 0 if align in ('stretch', 'start') else (cross_avail - cross) / (2 if align == 'center' else 1)
        if horiz: place(k, cur, iy + off, main, cross, out, prog)
        else: place(k, ix + off, cur, cross, main, out, prog)
        cur += main + gap + extra_gap

def to_svg(prog, rt, width=480, hover=None, pad=0):
    tree = rt.build()
    root = build_boxes(tree, [], prog, width, dict(size=16.0, color=prog.vars.get('--fg', '#1B2230')), hover)
    root.st.setdefault('width', str(width))
    root.st['width'] = str(width)
    ow, oh = measure(root, width)
    out = []; place(root, 0, 0, width, oh, out, prog)
    bg = prog.vars.get('--bg', '#ffffff'); H = max(oh, 1)
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{H:.0f}" viewBox="0 0 {width} {H:.0f}" font-family="Inter, system-ui, sans-serif">',
         f'<rect width="{width}" height="{H:.0f}" fill="{bg}"/>']
    for b in out:
        st, n = b.st, b.n
        fill, rad = st.get('bg'), num(st.get('radius'), 0)
        op = num(st.get('opacity'), 1)
        bw, bc = 0, None
        if 'border' in st:
            parts = st['border'].split(None, 1); bw = num(parts[0]); bc = parts[1] if len(parts) > 1 else '#888'
        if st.get('display') == 'none': continue
        if n['tag'] == 'progress':
            mx = num(n['attrs'].get('max', 100), 100) or 1; v = max(0, min(1, num(n['attrs'].get('value', 0)) / mx))
            s.append(f'<rect x="{b.x:.1f}" y="{b.y:.1f}" width="{b.w:.1f}" height="{b.h:.1f}" rx="{rad}" fill="{fill or "#2b3340"}"/>')
            s.append(f'<rect x="{b.x:.1f}" y="{b.y:.1f}" width="{b.w * v:.1f}" height="{b.h:.1f}" rx="{rad}" fill="{st.get("fill") or prog.vars.get("--primary", "#FF7A1A")}"/>'); continue
        mt = st.get('material')
        if mt:
            tint = {'blur': '#0c1424', 'glass': '#ffffff', 'frost': '#eef4ff', 'aero': '#2f6fd8', 'liquid': '#ffffff', 'caustic': '#06142a'}.get(mt.strip(), '#ffffff')
            top = {'frost': .55, 'aero': .45, 'glass': .2, 'blur': .25, 'liquid': .08, 'caustic': 1}.get(mt.strip(), .2)
            gid = f'g{len(s)}'
            s.append(f'<defs><linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="{.35 if mt.strip() == "aero" else .12}"/>'
                     f'<stop offset=".45" stop-color="#fff" stop-opacity=".04"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>')
            s.append(f'<rect x="{b.x:.1f}" y="{b.y:.1f}" width="{b.w:.1f}" height="{b.h:.1f}" rx="{rad}" fill="{tint}" fill-opacity="{top}"/>')
            s.append(f'<rect x="{b.x:.1f}" y="{b.y:.1f}" width="{b.w:.1f}" height="{b.h:.1f}" rx="{rad}" fill="url(#{gid})" stroke="#fff" stroke-opacity=".45"/>')
        if fill or bc:
            s.append(f'<rect x="{b.x:.1f}" y="{b.y:.1f}" width="{b.w:.1f}" height="{b.h:.1f}" rx="{rad}" fill="{fill or "none"}"' + (f' stroke="{bc}" stroke-width="{bw}"' if bc else '') + (f' opacity="{op}"' if op != 1 else '') + '/>')
        if n['text'] is not None and n['tag'] in ('text', 'button', 'input'):
            ta = st.get('text-align', 'left'); wt = int(num(st.get('weight'), 400))
            tx = b.x + b.pad[3]; anchor = 'start'
            iw = b.w - b.pad[1] - b.pad[3]
            if ta == 'center': tx = b.x + b.pad[3] + iw / 2; anchor = 'middle'
            elif ta == 'right': tx = b.x + b.pad[3] + iw; anchor = 'end'
            ty = b.y + b.pad[0] + b.fs * 1.0
            if n['tag'] in ('button', 'input') and b.h > b.fs * 1.3 + b.pad[0] + b.pad[2]: ty = b.y + b.h / 2 + b.fs * 0.35
            s.append(f'<text x="{tx:.1f}" y="{ty:.1f}" font-size="{b.fs:g}" font-weight="{wt}" fill="{st.get("color")}" text-anchor="{anchor}"' + (f' opacity="{op}"' if op != 1 else '') + f'>{html.escape(n["text"])}</text>')
    s.append('</svg>')
    return '\n'.join(s)

# ------------------------------------------------------------------ HTML / JS emission
def js_expr(e, loc=()):
    k = e[0]
    if k == 'num': return repr(e[1]) if e[1] != int(e[1]) else str(int(e[1]))
    if k == 'str': return json.dumps(e[1])
    if k == 'bool': return 'true' if e[1] else 'false'
    if k == 'interp':
        if len(e[1]) == 1 and e[1][0][0] != 'str': return js_expr(e[1][0], loc)
        return '(' + '+'.join(json.dumps(x[1]) if x[0] == 'str' else f'String({js_expr(x, loc)})' for x in e[1]) + ')'
    if k == 'var': return e[1] if e[1] in loc else f'S.{e[1]}'
    if k == 'un': return f'({e[1]}{js_expr(e[2], loc)})'
    if k == 'cond': return f'({js_expr(e[1], loc)}?{js_expr(e[2], loc)}:{js_expr(e[3], loc)})'
    if k == 'bin':
        op = {'==': '===', '!=': '!=='}.get(e[1], e[1]); return f'({js_expr(e[2], loc)} {op} {js_expr(e[3], loc)})'
    if k == 'call':
        n = e[1]; a = ','.join(js_expr(x, loc) for x in e[2])
        return f'{n}({a})'
    raise DPError(f'bad expr {e}')

def js_stmts(stmts, state, loc):
    out = []
    for s in stmts:
        if s[0] == 'set':
            tgt = f'S.{s[1]}' if s[1] in state and s[1] not in loc else s[1]
            if s[1] not in state and s[1] not in loc: loc = loc | {s[1]}; out.append(f'let {s[1]};')
            out.append(f'{tgt}={js_expr(s[2], loc)};')
        elif s[0] == 'if': out.append(f'if({js_expr(s[1], loc)}){{{js_stmts(s[2], state, loc)}}}else{{{js_stmts(s[3], state, loc)}}}')
        elif s[0] == 'return': out.append(f'return {js_expr(s[1], loc)};')
        else: out.append(js_expr(s[1], loc) + ';')
    return ''.join(out)

# ------------------------------------------------------------------ materials (native renderer: lib/fx.p; browser: backdrop-filter)
# The same names drive lib/fx.p on a framebuffer (kinds blur/frost/aero/liquid, plus caustic light).
GRAIN = ("url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='120' height='120'%3E%3Cfilter id='n'%3E"
         "%3CfeTurbulence type='fractalNoise' baseFrequency='.9' numOctaves='2' stitchTiles='stitch'/%3E%3CfeColorMatrix values='0 0 0 0 1 0 0 0 0 1 0 0 0 0 1 0 0 0 .09 0'/%3E"
         "%3C/filter%3E%3Crect width='120' height='120' filter='url(%23n)'/%3E%3C/svg%3E\")")
CAUSTIC = ("url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='512' height='512'%3E%3Cfilter id='c' x='0' y='0' width='100%25' height='100%25'%3E"
           "%3CfeTurbulence type='fractalNoise' baseFrequency='.008' numOctaves='2' seed='7' stitchTiles='stitch'%3E%3Canimate attributeName='seed' dur='12s' values='7;8;9;10;9;8;7' repeatCount='indefinite'/%3E%3C/feTurbulence%3E"
           "%3CfeColorMatrix values='0 0 0 0 .62 0 0 0 0 .9 0 0 0 0 1 1 0 0 0 0'/%3E"
           "%3CfeComponentTransfer%3E%3CfeFuncA type='table' tableValues='0 0 0 0 .1 .85 .1 0 0 .08 .7 .08 0 0 0 0'/%3E%3C/feComponentTransfer%3E"
           "%3CfeGaussianBlur stdDeviation='.6'/%3E%3C/filter%3E%3Crect width='512' height='512' filter='url(%23c)'/%3E%3C/svg%3E\")")
MATERIALS = {
    'blur':   dict(blur=6,  sat=1.0, tint='rgba(12,20,36,.20)', css='border:1px solid rgba(255,255,255,.22)'),
    'glass':  dict(blur=12, sat=1.3, tint='rgba(255,255,255,.12)', css='border:1px solid rgba(255,255,255,.35);box-shadow:0 10px 30px rgba(0,0,0,.25)'),
    'frost':  dict(blur=18, sat=1.2, tint='rgba(238,244,255,.32)', css='border:1px solid rgba(255,255,255,.4);box-shadow:0 10px 30px rgba(0,0,0,.25);background-image:' + GRAIN),
    'aero':   dict(blur=10, sat=1.5, tint='rgba(47,111,216,.32)', css='border:1px solid rgba(255,255,255,.45);box-shadow:0 12px 32px rgba(0,0,0,.35),inset 0 1px 0 rgba(255,255,255,.65);'
                   'background-image:linear-gradient(180deg,rgba(255,255,255,.38),rgba(255,255,255,.06) 45%,rgba(255,255,255,0) 46%),repeating-linear-gradient(45deg,rgba(255,255,255,.05) 0 6px,transparent 6px 64px)'),
    'liquid': dict(blur=2,  sat=1.8, tint='rgba(255,255,255,.07)', css='box-shadow:inset 1.5px 1.5px 0 rgba(255,255,255,.75),inset -1px -1px 0 rgba(255,255,255,.3),inset 0 0 28px rgba(255,255,255,.18),0 14px 28px rgba(0,0,0,.3)'),
}
def material_css(kind, blur=None, tint=None):
    m = MATERIALS.get(kind)
    if m is None:
        if kind == 'caustic': return f'background-color:#06142a;background-image:{CAUSTIC};background-size:512px 512px;min-height:100vh'
        raise DPError(f"unknown material '{kind}' (blur glass frost aero liquid caustic)")
    b = m['blur'] if blur is None else blur
    f = f'blur({b}px) saturate({m["sat"]})'
    return f'backdrop-filter:{f};-webkit-backdrop-filter:{f};background-color:{tint or m["tint"]};{m["css"]}'

CSS_LEN = {'width', 'height', 'gap', 'padding', 'margin', 'radius', 'size', 'min-width', 'max-width', 'min-height', 'max-height'}
def css_decl(p, v):
    p = norm_prop(p)
    def px(x): return re.sub(r'(?<![\w#.-])(-?\d+(?:\.\d+)?)(?![\w%.])', r'\1px', x) if 'var(' not in x or True else x
    if p == 'direction': return f'flex-direction:{v}'
    if p == 'grow': return f'flex-grow:{v}'
    if p == 'align': return f'align-items:{ {"start": "flex-start", "end": "flex-end"}.get(v, v) }'
    if p == 'justify': return f'justify-content:{ {"start": "flex-start", "end": "flex-end", "between": "space-between", "around": "space-around"}.get(v, v) }'
    if p == 'bg': return f'background:{v}'
    if p == 'material': return material_css(v.strip())
    if p == 'backdrop-blur': return material_css('blur', blur=int(num(v)))
    if p == 'tint': return f'background-color:{v}'
    if p == 'radius': return f'border-radius:{px(v)}'
    if p == 'size': return f'font-size:{px(v)}'
    if p == 'weight': return f'font-weight:{v}'
    if p == 'border':
        w, _, c = v.partition(' '); return f'border:{px(w)} solid {c or "currentColor"}'
    if p in CSS_LEN: return f'{p}:{px(v)}'
    return f'{p}:{v}'

BASE_CSS = '''*{box-sizing:border-box}body{margin:0;font-family:Inter,system-ui,sans-serif;font-size:16px;background:var(--bg,#fff);color:var(--fg,#111)}
.dp-view,.dp-box,.dp-col,.dp-row,.dp-button,.dp-input,.dp-progress,.dp-spacer{display:flex}.dp-view,.dp-box,.dp-col{flex-direction:column}.dp-row{flex-direction:row}
.dp-button{padding:8px 16px;background:#2b3340;color:#fff;border:0;border-radius:8px;justify-content:center;cursor:pointer;font:inherit}
.dp-input{padding:8px 12px;border:1px solid #5b6675;border-radius:6px;width:160px;background:transparent;color:inherit;font:inherit}
.dp-progress{height:8px;background:#2b3340;border-radius:4px;overflow:hidden}.dp-progress>i{display:block;background:var(--primary,#FF7A1A);height:100%}
.dp-divider{height:1px;background:#2b3340}.dp-spacer{flex-grow:1}'''

def sel_css(sel):
    def one(tok):
        m = re.match(r'^([A-Za-z_*][\w-]*)?(.*)$', tok); tag, rest = m.group(1), m.group(2)
        return (('.dp-' + tag if tag and tag != '*' else '') + rest) or '*'
    return ' '.join(tok if tok == '>' else one(tok) for tok in re.findall(r'>|[^\s>]+', sel))

def to_css(prog):
    out = [BASE_CSS]
    if prog.vars: out.append(':root{' + ';'.join(f'{k}:{v}' for k, v in prog.vars.items()) + '}')
    def rule(r):
        sels = ','.join(sel_css(s.strip()) for s in r['sel'].split(','))
        d = dict(r['decls'])
        if 'material' in d and d['material'].strip() in MATERIALS:
            extra = material_css(d['material'].strip(), blur=int(num(d['blur'])) if 'blur' in d else None, tint=d.get('tint'))
            rest = [css_decl(p, v) for p, v in r['decls'] if p not in ('material', 'blur', 'tint')]
            return sels + '{' + ';'.join([extra] + rest) + '}'
        return sels + '{' + ';'.join(css_decl(p, v) for p, v in r['decls']) + '}'
    for r in prog.rules:
        if r['media'] is None: out.append(rule(r))
    for r in prog.rules:
        if r['media'] is not None:
            m = re.match(r'\s*(max|min)-width\s*:\s*(\d+)', r['media'])
            out.append(f'@media ({m.group(1)}-width:{m.group(2)}px){{{rule(r)}}}' if m else '')
    return '\n'.join(out)

def js_nodes(nodes, prog, state, loc):
    parts = []
    for n in nodes:
        if n['k'] == 'if':
            parts.append(f'...({js_expr(n["cond"], loc)}?[{js_nodes(n["then"], prog, state, loc)}]:[{js_nodes(n["els"], prog, state, loc)}])')
        elif n['k'] == 'for':
            lo = js_expr(n['lo'], loc); hi = js_expr(n['hi'], loc) if n['hi'] is not None else None
            rng = f'R(0,{lo})' if hi is None else f'R({lo},{hi})'
            parts.append(f'...{rng}.flatMap({n["var"]}=>[{js_nodes(n["body"], prog, state, loc | {n["var"]})}])')
        else:
            attrs = ','.join(f'{json.dumps(k)}:{js_expr(v, loc)}' for k, v in n['attrs'].items())
            hs = ','.join(f'{json.dumps(ev)}:(value)=>{{{js_stmts(body, state, loc | {"value"})}}}' for ev, body in n['handlers'])
            text = js_expr(n['text'], loc) if n['text'] is not None else 'null'
            parts.append(f'V({json.dumps(n["tag"])},{json.dumps(" ".join(n["cls"]))},{json.dumps(n["id"] or "")},{{{attrs}}},{text},{{{hs}}},[{js_nodes(n["children"], prog, state, loc)}])')
    return ','.join(parts)

RUNTIME_JS = r'''const R=(a,b)=>{const o=[];for(let i=Math.floor(a);i<Math.min(Math.floor(b),Math.floor(a)+5000);i++)o.push(i);return o};
const min=Math.min,max=Math.max,abs=Math.abs,floor=Math.floor,ceil=Math.ceil,round=Math.round,sqrt=Math.sqrt,str=String,len=x=>x.length,int=x=>Math.trunc(Number(x)),clamp=(x,a,b)=>Math.max(a,Math.min(b,x)),pad=(s,n)=>String(s).padStart(n,"0");
const V=(tag,cls,id,attrs,text,on,kids)=>({tag,cls,id,attrs,text,on,kids});
function mk(n){const e=document.createElement(n.tag==="progress"?"div":n.tag==="button"?"button":n.tag==="input"?"input":"div");
 e.className="dp-"+n.tag+(n.cls?" "+n.cls:"");if(n.id)e.id=n.id;
 if(n.tag==="input"){e.value=n.text!=null?n.text:(n.attrs.bind!=null?n.attrs.bind:"");if(n.attrs.placeholder)e.placeholder=n.attrs.placeholder}
 else if(n.tag==="progress"){const i=document.createElement("i");i.style.width=(100*Math.max(0,Math.min(1,n.attrs.value/(n.attrs.max||100))))+"%";e.appendChild(i)}
 else if(n.text!=null)e.appendChild(document.createTextNode(n.text));
 if(n.attrs.s)e.style.cssText=String(n.attrs.s).split(";").map(d=>{const[i,...r]=d.split(":");return i&&r.length?cssd(i.trim(),r.join(":").trim()):""}).join(";");
 for(const[ev,f]of Object.entries(n.on)){const name=ev==="hover"?"mouseenter":ev==="key"?"keydown":ev;e.addEventListener(name,x=>{f(n.tag==="input"?e.value:x.key);update()})}
 if(n.tag==="input"&&n.attrs.bind_name)e.addEventListener("input",()=>{S[n.attrs.bind_name]=e.value;update()});
 for(const k of n.kids)e.appendChild(mk(k));return e}
function cssd(p,v){if(p==="material")return MAT[v]||"";const m={bg:"background",radius:"border-radius",size:"font-size",weight:"font-weight",direction:"flex-direction",grow:"flex-grow",align:"align-items",justify:"justify-content"};return (m[p]||p)+":"+v}
let _busy=false;function update(){if(_busy)return;_busy=true;const a=document.activeElement,ins=[...document.querySelectorAll("input")],ai=ins.indexOf(a),ss=a&&a.selectionStart;
 const root=document.getElementById("dp-root");root.replaceChildren(...render().map(mk));
 if(ai>=0){const b=[...document.querySelectorAll("input")][ai];if(b){b.focus();try{b.setSelectionRange(ss,ss)}catch(e){}}}_busy=false}'''

def to_html(prog, pmod=None, title='dP app'):
    state = {n for n, _ in prog.states}
    init = []
    rt = Runtime(prog, pmod)
    for n, _ in prog.states:
        v = rt.S[n]; init.append(f'{n}:{json.dumps(v)}')
    fns = []
    for n, (ps, body) in prog.fns.items():
        fns.append(f'function {n}({",".join(ps)}){{{js_stmts(body, state, set(ps))}return 0}}')
    pjs_code = ''
    if pmod is not None:
        import pjs
        names = sorted({i[1] for f in [prog] for i in []})
        used = set(re.findall(r'\b([A-Za-z_]\w*)\(', json.dumps(prog.fns, default=str) + js_nodes(prog.view or [], prog, state, set()))) & {f.name for f in pmod.funcs}
        for body in prog.fns.values(): pass
        if used:
            pjs_code = pjs.module_js(pmod, sorted(used)) + '\n' + '\n'.join(f'const {n}=P.{n};' for n in sorted(used))
    for name, hs in []: pass
    # bind: inputs with bind=name write back to state
    view_js = js_nodes(prog.view or [], prog, state, set())
    view_js = re.sub(r'"bind":S\.(\w+)', lambda m: f'"bind":S.{m.group(1)},"bind_name":"{m.group(1)}"', view_js)
    return f'''<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)}</title>
<style>{to_css(prog)}</style></head><body><div id="dp-root"></div><script>
{RUNTIME_JS}
const MAT={json.dumps({k: material_css(k) for k in list(MATERIALS) + ['caustic']})};
{pjs_code}
const S={{{",".join(init)}}};
{chr(10).join(fns)}
function render(){{return [{view_js}]}}
update();
</script></body></html>'''

# ------------------------------------------------------------------ driver
def load(path):
    src = open(path).read(); pmod = None
    if path.endswith('.p'):
        import ppre
        text, designs, deps = ppre.preprocess(src, os.path.dirname(os.path.abspath(path)))
        if not designs: raise DPError(f"{path} has no design ... enddesign block")
        src = '\n'.join(designs); links = [path]
    prog = Parser(src).program()
    if path.endswith('.p'): prog.links = [path]
    if prog.links:
        import pcli
        from pcore import PError
        base = os.path.dirname(os.path.abspath(path))
        pmod = None
        for l in prog.links:
            m, _ = pcli.front(l if os.path.isabs(l) else os.path.join(base, l) if not os.path.exists(l) else l, inline=False, learn=False, keep_all=True)
            pmod = m
    return prog, pmod

def main(args):
    if not args or args[0] in ('-h', '--help'):
        print("p dp FILE.dp|FILE.p [-o out.html|out.svg] [--width N] [--set name=value ...] [--hover ID]"); return 0
    path = args[0]
    def opt(n, d=None): return args[args.index(n) + 1] if n in args else d
    try:
        prog, pmod = load(path)
        out = opt('-o', os.path.splitext(path)[0] + '.html')
        if out.endswith('.svg'):
            rt = Runtime(prog, pmod)
            for i, a in enumerate(args):
                if a == '--set':
                    k, v = args[i + 1].split('=', 1)
                    rt.S[k] = float(v) if re.fullmatch(r'-?\d+(\.\d+)?', v) else v
            data = to_svg(prog, rt, int(opt('--width', 480)), opt('--hover'))
        else:
            data = to_html(prog, pmod, os.path.basename(path))
        open(out, 'w').write(data); print(f'wrote {out} ({len(data)} bytes)'); return 0
    except (DPError, Exception) as e:
        if isinstance(e, (KeyboardInterrupt,)): raise
        print(f'dP error: {e}'); return 1

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
