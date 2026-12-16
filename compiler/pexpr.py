"""Compact P-Type: infix expressions, calls, indexing and compact conditions, lowered to core P-Type lines.

The core language keeps one operation per line, which is what the verifier, the optimiser and the
self-hosted compiler see. Writing every temporary by hand costs an AI model (and a person) tokens, so
the preprocessor accepts compact statements and lowers them here before anything else runs:

    x = a + b * c              ->  _t0 = mul b c / x = add a _t0
    h = (h ^ s[i]) * 0x100000001b3
    m.u64[k] = m.u64[i] + 1    typed loads and stores: s[i] is a byte; .u16 .u32 .u64 .i8 .i16 .i32 .i64
    x += 1                     also -= *= /= %= &= |= ^= <<= >>=
    y = fib(n - 1) + fib(n - 2)    calls; len(s), min(a, b), max, abs and every ALU op name work as functions
    if i * i > n               == != < <= > >= signed, u< u<= u> u>= unsigned
    while i < n
    if i >= n break            one-line exits: `if COND break` and `if COND cont`
    for i 0 len(s)             a loop bound may be an expression written without spaces
    ret a + b
    f(x, y)                    a call as a statement

Operators, loosest first: |  ^  &  << >>  + -  * / %  unary - ~. `>>` is a logical shift (shr); use
sar(x, n) for an arithmetic one. `/` and `%` are signed (div, rem); udiv(a, b) and urem(a, b) are
unsigned. Lines in the core form are left alone, so old and new code mix freely.
"""
import re
from pcore import PError

BIN = {'|': (1, 'or'), '^': (2, 'xor'), '&': (3, 'and'), '<<': (4, 'shl'), '>>': (4, 'shr'),
       '+': (5, 'add'), '-': (5, 'sub'), '*': (6, 'mul'), '/': (6, 'div'), '%': (6, 'rem')}
CMP = {'==': 'eq', '!=': 'ne', '<': 'lt', '<=': 'le', '>': 'gt', '>=': 'ge',
       'u<': 'ult', 'u<=': 'ule', 'u>': 'ugt', 'u>=': 'uge'}
CCS = set(CMP.values())
FUNC2 = {'add', 'sub', 'mul', 'and', 'or', 'xor', 'shl', 'shr', 'sar', 'div', 'rem', 'udiv', 'urem',
         'rotl', 'rotr', 'rotl32', 'rotr32', 'fadd', 'fsub', 'fmul', 'fdiv', 'feq', 'flt', 'fle',
         'f32add', 'f32sub', 'f32mul', 'f32div', 'min', 'max', 'umin', 'umax', 'shl32', 'shr32', 'sar32'}
FUNC1 = {'bswap32', 'bswap64', 'popcnt', 'fsqrt', 'itof', 'ftoi', 'f32sqrt', 'ftof32', 'f32tof', 'abs', 'len',
         'u8', 'u16', 'u32', 'i8', 'i16', 'i32'}
WIDTH = {'u8': ('8', ''), 'u16': ('16', ''), 'u32': ('32', ''), 'u64': ('64', ''), 'i64': ('64', ''),
         'i8': ('8', 's'), 'i16': ('16', 's'), 'i32': ('32', 's')}
COMPOUND = {'+=': '+', '-=': '-', '*=': '*', '/=': '/', '%=': '%', '&=': '&', '|=': '|', '^=': '^', '<<=': '<<', '>>=': '>>'}
TOK = re.compile(r"\s*(0x[0-9a-fA-F]+|\d+|u<=|u>=|u<|u>|<<=|>>=|[-+*/%&|^]=|<<|>>|==|!=|<=|>=|[A-Za-z_$][\w.$]*|[-+*/%&|^~()\[\],<>=])")
OPCH = re.compile(r'[+*/%&|^~()\[\]<>!]|(?<=[\w)\]])-|-(?=\s)')


def lex(s, n):
    out, i = [], 0
    s = s.rstrip()
    while i < len(s):
        m = TOK.match(s, i)
        if not m:
            raise PError(f"line {n}: cannot read '{s[i:].strip()}' in a compact expression")
        out.append(m.group(1)); i = m.end()
    return out


class P:
    """Pratt parser over one expression; emits core lines into self.out and returns an operand."""
    def __init__(self, toks, n, out, temps):
        self.t, self.i, self.n, self.out, self.temps = toks, 0, n, out, temps

    def peek(self): return self.t[self.i] if self.i < len(self.t) else None

    def take(self, want=None):
        x = self.peek()
        if x is None or (want is not None and x != want):
            raise PError(f"line {self.n}: expected '{want or 'a value'}' in a compact expression" + (f", found '{x}'" if x else ''))
        self.i += 1
        return x

    def tmp(self):
        if len(self.temps) < 2: self.temps.append(set())
        free = self.temps[1]
        if free:                                                 # reuse a temporary whose value was consumed,
            k = min(free, key=lambda x: int(x[2:])); free.discard(k)   # so a long expression stays in few slots
            return k
        k = f'_t{self.temps[0]}'; self.temps[0] += 1
        return k

    def emit(self, dest, rhs):
        if len(self.temps) < 2: self.temps.append(set())
        ops = [w for w in rhs.split()[1:] if re.match(r'^_t\d+$', w)]
        if rhs.startswith('call '):                              # a call's result gets a fresh temporary: reusing an
            d = dest or self.tmp()                               # argument's slot would make it look live across
            self.temps[1].update(ops)                            # the call and cost a register save
        else:
            self.temps[1].update(ops)                            # operands are read before the result is written
            d = dest or self.tmp()
        self.out.append(f'{d} = {rhs}')
        return d

    # an expression returns ('v', operand) for a ready value, or ('op', 'add a b') not yet placed anywhere
    def expr(self, minp=1):
        lhs = self.unary()
        while True:
            op = self.peek()
            if op not in BIN or BIN[op][0] < minp:
                return lhs
            self.take()
            p, name = BIN[op]
            a = self.val(lhs)                                    # left before right: a load or call on the left
            rhs = self.expr(p + 1)                               # sees memory as it was before the right side runs
            lhs = ('op', f'{name} {a} {self.val(rhs)}')

    def val(self, node, dest=None):
        if node[0] == 'v':
            if dest:
                self.out.append(f'{dest} = {node[1]}')
                return dest
            return node[1]
        return self.emit(dest, node[1])

    def unary(self):
        x = self.peek()
        if x == '-':
            self.take()
            y = self.peek()
            if y is not None and re.match(r'^(0x[0-9a-fA-F]+|\d+)$', y):
                self.take(); return ('v', '-' + y)
            return ('op', f'sub 0 {self.val(self.unary())}')
        if x == '~':
            self.take(); return ('op', f'xor {self.val(self.unary())} -1')
        if x == '(':
            self.take(); e = self.expr(); self.take(')'); return e
        return self.atom()

    def args(self):
        self.take('(')
        a = []
        if self.peek() != ')':
            while True:
                a.append(self.val(self.expr()))
                if self.peek() == ',':
                    self.take(); continue
                break
        self.take(')')
        return a

    def atom(self):
        x = self.take()
        if re.match(r'^(0x[0-9a-fA-F]+|\d+)$', x):
            return ('v', x)
        if not re.match(r'^[A-Za-z_$]', x):
            raise PError(f"line {self.n}: unexpected '{x}' in a compact expression")
        if self.peek() == '(':                                   # a call, or an operation written as a function
            a = self.args()
            if x in FUNC2 and len(a) == 2 or x in FUNC1 and len(a) == 1:
                return ('op', f'{x} {" ".join(a)}')
            return ('op', 'call ' + ' '.join([x] + a))
        if self.peek() == '[':                                   # s[i] (a byte) or s.u32[i]
            buf, w, sg = index_parts(x, self.n)
            self.take('['); ix = self.val(self.expr()); self.take(']')
            return ('op', f'ld{w}{sg} {buf} {ix}')
        return ('v', x)


BUFW = {}                                                        # typed buffer parameters of the current function


def index_parts(x, n):
    if '.' in x and x.rsplit('.', 1)[1] in WIDTH:
        buf, ty = x.rsplit('.', 1)
        w, sg = WIDTH[ty]
        return buf, w, sg
    return x, BUFW.get(x, '8'), ''


def fn_line(s):
    """`fn f a b:buf32 -> i64`: a parameter with no type is an i64, and buf16, buf32 or buf64 is a buf whose
    elements s[i] reads and writes at that width. Returns the core fn line."""
    BUFW.clear()
    t = s.split()
    out, ret = t[:2], False
    for x in t[2:]:
        if ret or x == '->' or x.startswith('!'):
            ret = ret or x == '->'
            out.append(x); continue
        if ':' not in x:
            out.append(x + ':i64'); continue
        nm, ty = x.split(':', 1)
        if ty in ('buf16', 'buf32', 'buf64'):
            BUFW[nm] = ty[3:]; ty = 'buf'
        out.append(f'{nm}:{ty}')
    return ' '.join(out)


def parse_cond(toks, n, out, temps):
    """`a < b` (both sides expressions) -> (cc, opA, opB) with any temporaries emitted first"""
    depth, at = 0, None
    for j, x in enumerate(toks):
        if x in '([': depth += 1
        elif x in ')]': depth -= 1
        elif depth == 0 and x in CMP:
            at = j; break
    if at is None:
        raise PError(f"line {n}: a compact condition needs a comparison (== != < <= > >= u< u<= u> u>=)")
    p = P(toks[:at], n, out, temps); a = p.val(p.expr())
    if p.peek() is not None: raise PError(f"line {n}: unexpected '{p.peek()}' before the comparison")
    q = P(toks[at + 1:], n, out, temps); b = q.val(q.expr())
    if q.peek() is not None: raise PError(f"line {n}: unexpected '{q.peek()}' after the comparison")
    return CMP[toks[at]], a, b


def is_compact_rhs(rhs):
    r = rhs.strip()
    if not r or r.startswith('"'):
        return False
    parts = r.split()
    if len(parts) >= 2 and re.match(r'^[A-Za-z_$][\w.$]*$', parts[0]) and not OPCH.search(r):
        return False                                             # a core form: OP a b
    return bool(OPCH.search(r))


def lower(s, n):
    """Returns a list of core lines for a compact statement, or None when s is already core P-Type."""
    t = s.split()
    if not t:
        return None
    k = t[0]
    if k == 'if' and len(t) >= 3 and t[-1] in ('break', 'cont'):  # if COND break: a one-line loop exit
        body = lower('if ' + ' '.join(t[1:-1]), n) or ['if ' + ' '.join(t[1:-1])]
        return body + [t[-1], 'end']
    if k in ('if', 'while', 'assert', 'dassert', 'expect') and len(t) >= 2 and t[1] not in CCS:
        out, temps = [], [0]
        cc, a, b = parse_cond(lex(s[len(k):], n), n, out, temps)
        if k == 'while':
            inv = {'eq': 'ne', 'ne': 'eq', 'lt': 'ge', 'ge': 'lt', 'gt': 'le', 'le': 'gt',
                   'ult': 'uge', 'uge': 'ult', 'ule': 'ugt', 'ugt': 'ule'}[cc]
            return ['loop'] + out + [f'if {inv} {a} {b}', 'break', 'end']
        return out + [f'{k} {cc} {a} {b}']
    if k == 'for' and len(t) in (4, 5) and any(OPCH.search(x) for x in t[2:]):
        out, args = [], []
        for j, x in enumerate(t[2:]):                            # bounds are evaluated once, into names of
            if OPCH.search(x):                                   # their own that later statements cannot reuse
                p = P(lex(x, n), n, out, [0]); nm = f'_f{n}_{j}'
                p.val(p.expr(), dest=nm); args.append(nm)
            else:
                args.append(x)
        return out + [' '.join(['for', t[1]] + args)]
    if k in ('ret', 'return') and len(t) >= 2:
        rest = s.split(None, 1)[1]
        if k == 'ret' and len(t) == 2 and not OPCH.search(rest):
            return None
        out = []
        p = P(lex(rest, n), n, out, [0])
        e = p.expr()
        if p.peek() is not None: raise PError(f"line {n}: unexpected '{p.peek()}' after the return value")
        if e[0] == 'v':
            return out + [f'ret {e[1]}']
        return out + [f'_r = {e[1]}', 'ret _r']
    m = re.match(r'^([A-Za-z_$][\w.$]*)\s*(\[(.*)\])?\s*(=|\+=|-=|\*=|/=|%=|&=|\|=|\^=|<<=|>>=)\s*(.*)$', s)
    if m and not (m.group(4) == '=' and m.group(2) is None and not is_compact_rhs(m.group(5))):
        name, idx, op, rhs = m.group(1), m.group(3), m.group(4), m.group(5)
        if op == '=' and m.group(2) is None and rhs.split()[0] in ('query', 'static', 'slice', 'call', 'mmio', 'rd', 'try', 'fnref', 'spawn', 'join', 'icall', 'syscall') and not re.search(r'[+*/%&|^~()\[\]]', rhs):
            return None
        out, temps = [], [0]
        if idx is not None:                                      # store: s[i] = v, s.u64[i] += v
            buf, w, _ = index_parts(name, n)
            p = P(lex(idx, n), n, out, temps); ix = p.val(p.expr())
            if op != '=':
                cur = P([], n, out, temps).emit(None, f'ld{w} {buf} {ix}')
                rhs = f'{cur} {COMPOUND[op]} ({rhs})'
            q = P(lex(rhs, n), n, out, temps); v = q.val(q.expr())
            if q.peek() is not None: raise PError(f"line {n}: unexpected '{q.peek()}' in the stored value")
            return out + [f'st{w} {buf} {ix} {v}']
        if op != '=':
            rhs = f'{name} {COMPOUND[op]} ({rhs})'
        p = P(lex(rhs, n), n, out, temps)
        e = p.expr()
        if p.peek() is not None: raise PError(f"line {n}: unexpected '{p.peek()}' in the expression")
        p.val(e, dest=name)
        return out
    m = re.match(r'^([A-Za-z_$][\w.$]*)\s*\((.*)\)\s*$', s)        # f(a, b) as a statement
    if m and k not in ('fn', 'sig', 'import', 'bytes', 'table', 'say', 'print'):
        out = []
        p = P(lex(s, n), n, out, [0])
        a = p.atom()
        if p.peek() is not None: raise PError(f"line {n}: unexpected '{p.peek()}' after the call")
        return out + [a[1]]
    return None
