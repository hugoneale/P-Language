#!/usr/bin/env python3
"""P reference toolchain: parser, IR, verifier, PTH1 binary format, VM.

  text --parse--> slot IR --verify--> PTH1 binary --decode--> slot IR --verify--> VM | x86-64

The verifier is the only gate: the VM and every native backend accept verified IR only, and the
loader re-verifies anything decoded from a binary. Nothing here trusts the compiler.
"""
import struct, sys, re, difflib

M64 = (1 << 64) - 1
MAXSLOT = 24          # live values per function; 0-9 live in registers, 10-23 are spilled to the frame
MAXREG = 10           # bufs (pointer+length) must sit entirely in register slots
MAXPARAMSLOTS = 6
CCS = ['eq', 'ne', 'lt', 'le', 'gt', 'ge', 'ult', 'ule', 'ugt', 'uge']
INVCC = dict(eq='ne', ne='eq', lt='ge', ge='lt', gt='le', le='gt', ult='uge', uge='ult', ule='ugt', ugt='ule')
ALUS = ['add', 'sub', 'mul', 'and', 'or', 'xor', 'shl', 'shr', 'sar', 'div', 'rem', 'udiv', 'urem',
        'rotl', 'rotr', 'rotl32', 'rotr32', 'bswap32', 'bswap64', 'popcnt',
        'fadd', 'fsub', 'fmul', 'fdiv', 'fsqrt', 'itof', 'ftoi', 'feq', 'flt', 'fle']
UNARY = ('bswap32', 'bswap64', 'popcnt', 'fsqrt', 'itof', 'ftoi')
FLOAT_OPS = ('fadd', 'fsub', 'fmul', 'fdiv', 'fsqrt', 'itof', 'ftoi', 'feq', 'flt', 'fle')
WIDTHS = [8, 16, 32, 64]


class PError(Exception):
    pass


class PTrap(Exception):
    pass


def s64(x):
    x &= M64
    return x - (1 << 64) if x >> 63 else x


# ---------------------------------------------------------------- module model
class Sig:
    def __init__(self, name, params, ret, caps):
        self.name, self.params, self.ret, self.caps = name, params, ret, tuple(sorted(set(caps)))
        self.body = []
        self.lines = []          # parser line number of each instruction (before preprocessing maps it to a file)
        self.decls = []          # (slot, name, line) for diagnostics


class Module:
    def __init__(self):
        self.imports, self.funcs = [], []

    def func(self, name):
        for i, f in enumerate(self.funcs):
            if f.name == name:
                return i
        return None

    def imp(self, name):
        for i, f in enumerate(self.imports):
            if f.name == name:
                return i
        return None


def slots_of(params):
    return sum(2 if t == 'b' else 1 for t in params)


# ---------------------------------------------------------------- text parser
def tokens(line):
    return line.split(';')[0].replace(',', ' ').split()


def parse_sig(t, ln, kw):
    name, params, ret, caps, i = t[1], [], None, [], 2
    names = []
    while i < len(t) and t[i] not in ('->',) and not t[i].startswith('!'):
        if kw == 'fn':
            if ':' not in t[i]:
                raise PError(f"line {ln}: param must look like name:i64 or name:buf")
            n, ty = t[i].split(':')
            names.append(n)
        else:
            ty = t[i]
        if ty not in ('i64', 'buf'):
            raise PError(f"line {ln}: unknown type '{ty}' (use i64 or buf)")
        params.append('i' if ty == 'i64' else 'b')
        i += 1
    if i < len(t) and t[i] == '->':
        if t[i + 1] not in ('i64', 'void'):
            raise PError(f"line {ln}: return type must be i64 or void")
        ret = 'i' if t[i + 1] == 'i64' else None
        i += 2
    while i < len(t):
        if not t[i].startswith('!'):
            raise PError(f"line {ln}: unexpected '{t[i]}' (capabilities start with !)")
        caps.append(t[i][1:])
        i += 1
    if slots_of(params) > MAXPARAMSLOTS:
        raise PError(f"line {ln}: too many parameters (max {MAXPARAMSLOTS} slots; buf counts 2)")
    return Sig(name, params, ret, caps), names


def expand_sugar(lines):
    """for i LO HI ... end  and  while cc a b ... end  unfold into plain loop/if/break (same IR, fewer tokens).
    `for` counts up (optional STEP, default 1) with an unsigned test and re-reads HI each pass; `cont` is not allowed inside `for`."""
    out, stack, consts = [], [], {}
    for n, t in lines:
        if t[0] == 'const':
            if len(t) != 3:
                raise PError(f"line {n}: const needs: const NAME VALUE")
            consts[t[1]] = consts.get(t[2], t[2])
            continue
        if consts:
            t = [consts.get(x, x) if j else x for j, x in enumerate(t)]
        k = t[0]
        if len(t) >= 5 and t[1] == '=' and t[2] in ('min', 'max', 'umin', 'umax'):
            cc = dict(min='lt', max='gt', umin='ult', umax='ugt')[t[2]]
            out += [(n, ['__t', '=', t[4]]), (n, ['if', cc, t[3], t[4]]), (n, ['__t', '=', t[3]]), (n, ['end']), (n, [t[0], '=', '__t'])]
            continue
        if len(t) == 4 and t[1] == '=' and t[2] == 'abs':
            out += [(n, ['__t', '=', t[3]]), (n, ['if', 'lt', t[3], '0']), (n, ['__t', '=', 'sub', '0', t[3]]), (n, ['end']), (n, [t[0], '=', '__t'])]
            continue
        if len(t) == 8 and t[1] == '=' and t[2] == 'sel':
            out += [(n, ['__t', '=', t[7]]), (n, ['if', t[3], t[4], t[5]]), (n, ['__t', '=', t[6]]), (n, ['end']), (n, [t[0], '=', '__t'])]
            continue
        if len(t) == 5 and t[1] == '=' and t[2] in ('ld8s', 'ld16s', 'ld32s'):
            w = t[2][2:-1]; sh = str(64 - int(w))
            out += [(n, [t[0], '=', 'ld' + w, t[3], t[4]]), (n, [t[0], '=', 'shl', t[0], sh]), (n, [t[0], '=', 'sar', t[0], sh])]
            continue
        if k == 'for':
            if len(t) not in (4, 5):
                raise PError(f"line {n}: for needs: for i LO HI [STEP]")
            out += [(n, [t[1], '=', t[2]]), (n, ['loop']), (n, ['if', 'uge', t[1], t[3]]), (n, ['break']), (n, ['end'])]
            stack.append(('for', (t[1], t[4] if len(t) == 5 else '1')))
        elif k == 'while':
            if len(t) != 4 or t[1] not in INVCC:
                raise PError(f"line {n}: while needs: while cc a b")
            out += [(n, ['loop']), (n, ['if', INVCC[t[1]], t[2], t[3]]), (n, ['break']), (n, ['end'])]
            stack.append(('while', None))
        elif k in ('loop', 'if'):
            stack.append((k, None)); out.append((n, t))
        elif k == 'end' and stack:
            kind, v = stack.pop()
            if kind == 'for':
                out.append((n, [v[0], '=', 'add', v[0], v[1]]))
            out.append((n, t))
        elif k == 'cont' and any(x[0] == 'for' for x in stack):
            raise PError(f"line {n}: cont is not allowed inside for (use while)")
        else:
            out.append((n, t))
    return out


def parse(src):
    try:
        return _parse(src)
    except (IndexError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise PError(f"malformed program ({type(e).__name__}): a statement is incomplete or has the wrong shape; check the line against the grammar in the AI quickstart")


def _parse(src):
    mod, pending = Module(), []
    lines = [(n, tokens(l)) for n, l in enumerate(src.splitlines(), 1)]
    lines = expand_sugar([(n, t) for n, t in lines if t])
    cur = None
    for n, t in lines:                       # pass 1: signatures
        if t[0] == 'import':
            s, _ = parse_sig(t, n, 'import')
            mod.imports.append(s)
        elif t[0] == 'fn':
            s, names = parse_sig(t, n, 'fn')
            if mod.func(s.name) is not None:
                raise PError(f"line {n}: duplicate fn '{s.name}'")
            mod.funcs.append(s)
            pending.append(names)
    fi = -1
    sym = scopes = None
    nslots = 0

    def declare(name, ty, n):
        nonlocal nslots
        need = 2 if ty == 'b' else 1
        if ty == 'b' and nslots + 2 > MAXREG:
            raise PError(f"line {n}: a buf must be among the first {MAXREG} live values (declare it earlier or end a block)")
        if nslots + need > MAXSLOT:
            raise PError(f"line {n}: too many live values (max {MAXSLOT}); end a block or reuse a name")
        sym[name] = (nslots, ty)
        scopes[-1].append(name)
        if cur is not None: cur.decls.append((nslots, name, n))
        nslots += need
        return nslots - need

    def opnd(tok, n):
        if re.fullmatch(r'-?(0x[0-9a-fA-F]+|\d+)', tok):
            return ('i', s64(int(tok, 0)))
        if re.fullmatch(r'-?\d+\.\d*([eE][-+]?\d+)?f?|-?\d+[eE][-+]?\d+f?', tok):
            return ('i', s64(struct.unpack('<Q', struct.pack('<d', float(tok.rstrip('f'))))[0]))
        if tok not in sym:
            near = difflib.get_close_matches(tok, [k for k in sym if not k.startswith('__')], 1)
            raise PError(f"line {n}: unknown value '{tok}'" + (f" (did you mean '{near[0]}'?)" if near else " (declare it first: name = value)"))
        s, ty = sym[tok]
        if ty != 'i':
            raise PError(f"line {n}: '{tok}' is a buf, an integer is needed here")
        return ('r', s)

    def bufslot(tok, n):
        if tok not in sym or sym[tok][1] != 'b':
            raise PError(f"line {n}: '{tok}' is not a buf")
        return sym[tok][0]

    def target(name, ty, n):
        """slot of destination; declares it when new. ty is the result type."""
        if name in sym:
            if sym[name][1] != ty:
                raise PError(f"line {n}: '{name}' already has another type")
            return sym[name][0]
        return declare(name, ty, n)

    lastf, pn = None, 0
    for n, t in lines:
        if lastf is not None:
            while len(lastf.lines) < len(lastf.body): lastf.lines.append(pn)
        lastf, pn = cur, n
        k = t[0]
        if k == 'import':
            continue
        if k == 'fn':
            fi += 1
            cur = mod.funcs[fi]
            sym, scopes, nslots = {}, [[]], 0
            for nm, ty in zip(pending[fi], cur.params):
                declare(nm, ty, n)
            blocks = []
            continue
        if cur is None:
            raise PError(f"line {n}: code outside fn")
        b = cur.body
        if k == 'endfn':
            if blocks:
                raise PError(f"line {n}: unclosed block")
            cur = None
        elif k == 'ret':
            b.append(('ret', opnd(t[1], n) if len(t) > 1 else None))
        elif k == 'trap':
            b.append(('trap',))
        elif k in ('loop', 'if', 'else', 'end', 'break', 'cont', 'assert'):
            if k in ('if', 'assert'):
                if len(t) != 4 or t[1] not in CCS:
                    raise PError(f"line {n}: '{k}' needs a condition ({' '.join(CCS)}) and two operands")
                ins = (k, t[1], opnd(t[2], n), opnd(t[3], n))
            else:
                ins = (k,)
            if k in ('loop', 'if'):
                blocks.append(k)
                scopes.append([])
                saved = nslots
                scopes[-1].append(('mark', saved))
            elif k == 'else':
                if not blocks or blocks[-1] != 'if':
                    raise PError(f"line {n}: else without if")
                _unwind(sym, scopes, mark_keep=True)
                blocks[-1] = 'else'
                nslots = scopes[-1][0][1]
            elif k == 'end':
                if not blocks:
                    raise PError(f"line {n}: end without block")
                blocks.pop()
                nslots = scopes[-1][0][1]
                _unwind(sym, scopes, mark_keep=False)
            elif k in ('break', 'cont') and 'loop' not in blocks:
                raise PError(f"line {n}: {k} outside loop")
            b.append(ins)
        elif k.startswith('st') and k[2:] in ('8', '16', '32', '64'):
            b.append(('st', int(k[2:]), bufslot(t[1], n), opnd(t[2], n), opnd(t[3], n)))
        elif k == 'call':
            b.append(_call(t, 1, None, mod, sym, opnd, bufslot, n))
        elif len(t) >= 3 and t[1] == '=':
            rhs = t[2]
            if rhs in ALUS:
                a = opnd(t[3], n)
                c = ('i', 0) if rhs in UNARY else opnd(t[4], n)
                b.append(('alu', rhs, target(t[0], 'i', n), a, c))
            elif rhs.startswith('ld') and rhs[2:] in ('8', '16', '32', '64'):
                bs, ix = bufslot(t[3], n), opnd(t[4], n)
                b.append(('ld', int(rhs[2:]), target(t[0], 'i', n), bs, ix))
            elif rhs == 'len':
                bs = bufslot(t[3], n)
                b.append(('len', target(t[0], 'i', n), bs))
            elif rhs == 'slice':
                bs, off, ln_ = bufslot(t[3], n), opnd(t[4], n), opnd(t[5], n)
                b.append(('slice', target(t[0], 'b', n), bs, off, ln_))
            elif rhs == 'call':
                b.append(_call(t, 3, t[0], mod, sym, opnd, bufslot, n, target))
            else:
                if len(t) != 3:
                    raise PError(f"line {n}: cannot parse '{' '.join(t)}'. Forms: x = 5 | x = y | x = OP a b | x = ldN buf i | x = len buf | x = slice buf off n | x = call f args | x = min|max|abs|sel ...")
                if rhs in sym and sym[rhs][1] == 'b':
                    raise PError(f"line {n}: copying a buf is not allowed; use slice")
                o = opnd(rhs, n)
                b.append(('set', target(t[0], 'i', n), o))
        else:
            raise PError(f"line {n}: cannot parse '{' '.join(t)}'")
    if lastf is not None:
        while len(lastf.lines) < len(lastf.body): lastf.lines.append(pn)
    return mod


def _unwind(sym, scopes, mark_keep):
    top = scopes[-1]
    for nm in top[1:]:
        sym.pop(nm, None)
    del top[1:]
    if not mark_keep:
        scopes.pop()


def _call(t, i, dst, mod, sym, opnd, bufslot, n, target=None):
    name = t[i]
    host = name.startswith('@')
    idx = mod.imp(name[1:]) if host else mod.func(name)
    if idx is None:
        raise PError(f"line {n}: unknown {'import' if host else 'fn'} '{name}'")
    sig = (mod.imports if host else mod.funcs)[idx]
    args = t[i + 1:]
    if len(args) != len(sig.params):
        raise PError(f"line {n}: '{name}' takes {len(sig.params)} args, got {len(args)}")
    ops = []
    for a, ty in zip(args, sig.params):
        ops.append(('r', bufslot(a, n)) if ty == 'b' else opnd(a, n))
    d = None
    if dst is not None:
        if sig.ret is None:
            raise PError(f"line {n}: '{name}' returns nothing")
        d = target(dst, 'i', n)
    return ('callh' if host else 'call', idx, d, ops)


# ---------------------------------------------------------------- verifier
def verify(mod, grant=None):
    """Check types, definite assignment, scopes, capabilities and structure.
    Returns {fn_index: (max_slots, [defined-slot set per instruction])}."""
    info = {}
    for fi, f in enumerate(mod.funcs):
        try:
            info[fi] = _verify_fn(mod, f, grant)
        except (IndexError, KeyError, TypeError, ValueError, AttributeError):
            raise PError(f"fn {f.name}: malformed IR (an index, slot or operand is out of range)")
    return info


def _verify_fn(mod, f, grant):
    nm = f.name

    def err(i, msg):
        raise PError(f"fn {nm}, instr {i}: {msg}")

    st = {}                                   # slot -> 'i' | 'bp' | 'bl'
    s = 0
    for ty in f.params:
        if ty == 'b':
            st[s], st[s + 1] = 'bp', 'bl'
            s += 2
        else:
            st[s] = 'i'
            s += 1
    snaps, kinds, live, maxs = [], [], [], max(st) + 1 if st else 0

    def need_i(i, o):
        if o[0] == 'r' and st.get(o[1]) != 'i':
            err(i, f"slot {o[1]} is not a defined integer")
    def need_b(i, sl):
        if st.get(sl) != 'bp':
            err(i, f"slot {sl} is not a defined buf")
    def setdst(i, sl, ty):
        nonlocal maxs
        if sl is None:
            return
        if ty == 'i':
            if sl in st and st[sl] != 'i':
                err(i, f"slot {sl} changes type")
            if sl >= MAXSLOT:
                err(i, "too many live values")
            st[sl] = 'i'
            maxs = max(maxs, sl + 1)
        else:
            if sl + 1 >= MAXREG:
                err(i, f"a buf must live in the first {MAXREG} slots")
            if (sl in st and st[sl] != 'bp') or (sl + 1 in st and st[sl + 1] != 'bl'):
                err(i, f"slot {sl} changes type")
            st[sl], st[sl + 1] = 'bp', 'bl'
            maxs = max(maxs, sl + 2)

    for i, ins in enumerate(f.body):
        live.append(frozenset(st))
        k = ins[0]
        if k == 'set':
            need_i(i, ins[2]); setdst(i, ins[1], 'i')
        elif k == 'alu':
            if ins[1] not in ALUS:
                err(i, "bad alu op")
            need_i(i, ins[3]); need_i(i, ins[4]); setdst(i, ins[2], 'i')
        elif k == 'ld':
            need_b(i, ins[3]); need_i(i, ins[4])
            if ins[4][0] == 'i' and not (0 <= ins[4][1] < (1 << 28)):
                err(i, "constant index out of range")
            setdst(i, ins[2], 'i')
        elif k == 'st':
            need_b(i, ins[2]); need_i(i, ins[3]); need_i(i, ins[4])
            if ins[3][0] == 'i' and not (0 <= ins[3][1] < (1 << 28)):
                err(i, "constant index out of range")
        elif k == 'len':
            need_b(i, ins[2]); setdst(i, ins[1], 'i')
        elif k == 'slice':
            need_b(i, ins[2]); need_i(i, ins[3]); need_i(i, ins[4])
            for o in (ins[3], ins[4]):
                if o[0] == 'i' and not (0 <= o[1] < (1 << 30)):
                    err(i, "constant slice bound out of range")
            setdst(i, ins[1], 'b')
        elif k in ('call', 'callh'):
            _, idx, d, args = ins
            sig = (mod.imports if k == 'callh' else mod.funcs)[idx]
            if len(args) != len(sig.params):
                err(i, "wrong argument count")
            for o, ty in zip(args, sig.params):
                need_b(i, o[1]) if ty == 'b' else need_i(i, o)
            if not set(sig.caps) <= set(f.caps):
                err(i, f"'{sig.name}' needs capability {sorted(set(sig.caps) - set(f.caps))}, fn declares {list(f.caps)}")
            if d is not None:
                if sig.ret is None:
                    err(i, "callee returns nothing")
                setdst(i, d, 'i')
        elif k in ('loop', 'if'):
            if k == 'if':
                if ins[1] not in CCS:
                    err(i, "bad condition")
                need_i(i, ins[2]); need_i(i, ins[3])
            snaps.append(dict(st)); kinds.append(k)
        elif k == 'else':
            if not kinds or kinds[-1] != 'if':
                err(i, "else without if")
            st.clear(); st.update(snaps[-1]); kinds[-1] = 'else'
        elif k == 'end':
            if not kinds:
                err(i, "end without block")
            st.clear(); st.update(snaps.pop()); kinds.pop()
        elif k in ('break', 'cont'):
            if 'loop' not in kinds:
                err(i, f"{k} outside loop")
        elif k == 'assert':
            need_i(i, ins[2]); need_i(i, ins[3])
        elif k == 'ret':
            if f.ret is None and ins[1] is not None:
                err(i, "void fn returns a value")
            if f.ret == 'i':
                if ins[1] is None:
                    err(i, "ret needs a value")
                need_i(i, ins[1])
        elif k == 'trap':
            pass
        else:
            err(i, f"unknown instruction {k}")
    if kinds:
        raise PError(f"fn {nm}: unclosed block")
    if f.ret == 'i' and not (f.body and f.body[-1][0] in ('ret', 'trap')):
        raise PError(f"fn {nm}: must end with ret or trap")
    if grant is not None and not set(f.caps) <= set(grant):
        raise PError(f"fn {nm}: needs capabilities {sorted(set(f.caps) - set(grant))} that were not granted")
    return maxs, live


# ---------------------------------------------------------------- binary format
OPC = {'set': 0x01, 'ret0': 0x02, 'ret': 0x03, 'trap': 0x04, 'loop': 0x05, 'else': 0x06, 'end': 0x07,
       'break': 0x08, 'cont': 0x09, 'len': 0x0A, 'slice': 0x0B, 'call': 0x0C, 'callh': 0x0D}
ALU0, IF0, ASSERT0, LD0, ST0 = 0x10, 0x30, 0x40, 0x50, 0x54


def uvar(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def rvar(buf, p):
    n = sh = 0
    while True:
        b = buf[p]; p += 1
        n |= (b & 0x7F) << sh
        sh += 7
        if not b & 0x80:
            return n, p


def enc_op(o):
    if o[0] == 'r':
        return bytes([o[1]])
    v = o[1]
    if 0 <= v <= 0xDE:
        return bytes([0x20 + v])
    return b'\xFF' + uvar(((v << 1) ^ (v >> 63)) & M64)


def dec_op(buf, p):
    b = buf[p]; p += 1
    if b < 0x20:
        return ('r', b), p
    if b == 0xFF:
        z, p = rvar(buf, p)
        return ('i', s64((z >> 1) ^ -(z & 1))), p
    return ('i', b - 0x20), p


def body_bytes(f):
    body = bytearray()
    for ins in f.body:
        k = ins[0]
        if k == 'set':
            body += bytes([OPC['set'], ins[1]]) + enc_op(ins[2])
        elif k == 'alu':
            body += bytes([ALU0 + ALUS.index(ins[1]), ins[2]]) + enc_op(ins[3]) + enc_op(ins[4])
        elif k in ('if', 'assert'):
            body += bytes([(IF0 if k == 'if' else ASSERT0) + CCS.index(ins[1])]) + enc_op(ins[2]) + enc_op(ins[3])
        elif k == 'ld':
            body += bytes([LD0 + WIDTHS.index(ins[1]), ins[2], ins[3]]) + enc_op(ins[4])
        elif k == 'st':
            body += bytes([ST0 + WIDTHS.index(ins[1]), ins[2]]) + enc_op(ins[3]) + enc_op(ins[4])
        elif k == 'len':
            body += bytes([OPC['len'], ins[1], ins[2]])
        elif k == 'slice':
            body += bytes([OPC['slice'], ins[1], ins[2]]) + enc_op(ins[3]) + enc_op(ins[4])
        elif k in ('call', 'callh'):
            _, idx, d, args = ins
            body += bytes([OPC[k]]) + uvar(idx) + bytes([0xFF if d is None else d, len(args)])
            for o in args:
                body += enc_op(o)
        elif k == 'ret':
            body += bytes([OPC['ret0']]) if ins[1] is None else bytes([OPC['ret']]) + enc_op(ins[1])
        else:
            body += bytes([OPC[k]])
    return bytes(body)


def encode(mod):
    caps = sorted({c for s in mod.imports + mod.funcs for c in s.caps})
    out = bytearray(b'PTH1')
    out += uvar(len(caps))
    for c in caps:
        out += uvar(len(c)) + c.encode()

    def sig(s):
        o = bytearray(uvar(len(s.name)) + s.name.encode())
        o += bytes([len(s.params)]) + bytes(1 if t == 'b' else 0 for t in s.params)
        o += bytes([2 if s.ret is None else 1]) + bytes([len(s.caps)]) + bytes(caps.index(c) for c in s.caps)
        return o
    out += uvar(len(mod.imports))
    for s in mod.imports:
        out += sig(s)
    out += uvar(len(mod.funcs))
    for f in mod.funcs:
        body = body_bytes(f)
        out += sig(f) + uvar(len(body)) + body
    return bytes(out)


def decode(buf):
    if buf[:4] != b'PTH1':
        raise PError("not a PTH1 binary")
    p = 4
    try:
        nc, p = rvar(buf, p)
        caps = []
        for _ in range(nc):
            n, p = rvar(buf, p)
            caps.append(buf[p:p + n].decode()); p += n

        def sig(p):
            n, p = rvar(buf, p)
            name = buf[p:p + n].decode(); p += n
            npar = buf[p]; p += 1
            params = ['b' if x else 'i' for x in buf[p:p + npar]]; p += npar
            ret = None if buf[p] == 2 else 'i'; p += 1
            nca = buf[p]; p += 1
            cs = [caps[x] for x in buf[p:p + nca]]; p += nca
            return Sig(name, params, ret, cs), p
        mod = Module()
        n, p = rvar(buf, p)
        for _ in range(n):
            s, p = sig(p); mod.imports.append(s)
        n, p = rvar(buf, p)
        inv = {v: k for k, v in OPC.items()}
        for _ in range(n):
            s, p = sig(p)
            ln, p = rvar(buf, p)
            end, body = p + ln, s.body
            while p < end:
                o = buf[p]; p += 1
                if o in inv:
                    k = inv[o]
                    if k == 'set':
                        d = buf[p]; p += 1; a, p = dec_op(buf, p); body.append(('set', d, a))
                    elif k == 'ret0':
                        body.append(('ret', None))
                    elif k == 'ret':
                        a, p = dec_op(buf, p); body.append(('ret', a))
                    elif k == 'len':
                        body.append(('len', buf[p], buf[p + 1])); p += 2
                    elif k == 'slice':
                        d, bs = buf[p], buf[p + 1]; p += 2
                        a, p = dec_op(buf, p); c, p = dec_op(buf, p); body.append(('slice', d, bs, a, c))
                    elif k in ('call', 'callh'):
                        idx, p = rvar(buf, p)
                        d = None if buf[p] == 0xFF else buf[p]
                        na = buf[p + 1]; p += 2
                        args = []
                        for _ in range(na):
                            a, p = dec_op(buf, p); args.append(a)
                        body.append((k, idx, d, args))
                    else:
                        body.append((k,))
                elif ALU0 <= o < ALU0 + len(ALUS):
                    d = buf[p]; p += 1; a, p = dec_op(buf, p); c, p = dec_op(buf, p)
                    body.append(('alu', ALUS[o - ALU0], d, a, c))
                elif IF0 <= o < IF0 + 10 or ASSERT0 <= o < ASSERT0 + 10:
                    a, p = dec_op(buf, p); c, p = dec_op(buf, p)
                    body.append(('if', CCS[o - IF0], a, c) if o < ASSERT0 else ('assert', CCS[o - ASSERT0], a, c))
                elif LD0 <= o < LD0 + 4:
                    body.append(('ld', WIDTHS[o - LD0], buf[p], buf[p + 1])); p += 2
                    a, p = dec_op(buf, p); body[-1] += (a,)
                elif ST0 <= o < ST0 + 4:
                    bs = buf[p + 1 - 1]; p += 1
                    a, p = dec_op(buf, p); c, p = dec_op(buf, p)
                    body.append(('st', WIDTHS[o - ST0], bs, a, c))
                else:
                    raise PError(f"bad opcode {o:#x}")
            if p != end:
                raise PError("function body length mismatch")
            mod.funcs.append(s)
    except (IndexError, UnicodeDecodeError):
        raise PError("truncated or corrupt binary")
    return mod


# ---------------------------------------------------------------- portable VM
class Buf:
    def __init__(self, mem, off=0, n=None):
        self.mem, self.off, self.n = mem, off, len(mem) - off if n is None else n


def run_vm(mod, name, args, host=None, fuel=10_000_000, depth_limit=200, hook=None):
    """Reference semantics. args: ints and Buf. host: {import name: python callable}."""
    host = host or {}
    state = {'fuel': fuel}
    plans = {}

    def plan(fi):
        if fi in plans:
            return plans[fi]
        body = mod.funcs[fi].body
        els, end, start, enc, stack = {}, {}, {}, {}, []
        for i, ins in enumerate(body):
            if ins[0] in ('loop', 'if'):
                stack.append(i)
            elif ins[0] == 'else':
                els[stack[-1]] = i
            elif ins[0] == 'end':
                j = stack.pop(); end[j] = i; start[i] = j
            if ins[0] in ('break', 'cont'):
                lp = [j for j in stack if body[j][0] == 'loop']
                enc[i] = lp[-1]
        plans[fi] = (els, end, start, enc)
        return plans[fi]

    def call(fi, argv, depth):
        if depth > depth_limit:
            raise PTrap("stack depth")
        f = mod.funcs[fi]
        els, end, start, enc = plan(fi)
        R = [None] * (MAXSLOT + 2)
        s = 0
        for ty, a in zip(f.params, argv):
            R[s] = a & M64 if isinstance(a, int) else a
            s += 2 if ty == 'b' else 1
        body = f.body

        def val(o):
            return R[o[1]] if o[0] == 'r' else o[1] & M64

        def cond(cc, a, b):
            a, b = val(a), val(b)
            sa, sb = s64(a), s64(b)
            return {'eq': a == b, 'ne': a != b, 'lt': sa < sb, 'le': sa <= sb, 'gt': sa > sb, 'ge': sa >= sb,
                    'ult': a < b, 'ule': a <= b, 'ugt': a > b, 'uge': a >= b}[cc]
        pc, n = 0, len(body)
        while pc < n:
            state['fuel'] -= 1
            if state['fuel'] < 0:
                raise PTrap("out of fuel")
            ins = body[pc]
            k = ins[0]
            nxt = pc + 1
            if hook: hook(fi, pc, ins, R, depth)
            if k == 'set':
                R[ins[1]] = val(ins[2])
            elif k == 'alu':
                R[ins[2]] = alu(ins[1], val(ins[3]), val(ins[4]))
            elif k == 'ld':
                b, w = R[ins[3]], ins[1] // 8
                ix = val(ins[4])
                if ix >= b.n // w:
                    raise PTrap("out of bounds load")
                o = b.off + ix * w
                R[ins[2]] = int.from_bytes(b.mem[o:o + w], 'little')
            elif k == 'st':
                b, w = R[ins[2]], ins[1] // 8
                ix = val(ins[3])
                if ix >= b.n // w:
                    raise PTrap("out of bounds store")
                o = b.off + ix * w
                b.mem[o:o + w] = (val(ins[4]) & ((1 << ins[1]) - 1)).to_bytes(w, 'little')
            elif k == 'len':
                R[ins[1]] = R[ins[2]].n
            elif k == 'slice':
                b, off, ln = R[ins[2]], val(ins[3]), val(ins[4])
                if off > b.n or ln > b.n - off:
                    raise PTrap("slice out of bounds")
                R[ins[1]] = Buf(b.mem, b.off + off, ln)
            elif k in ('call', 'callh'):
                _, idx, d, a = ins
                argv = [R[o[1]] if (o[0] == 'r' and isinstance(R[o[1]], Buf)) else val(o) for o in a]
                r = call(idx, argv, depth + 1) if k == 'call' else host[mod.imports[idx].name](*argv)
                if d is not None:
                    R[d] = (r or 0) & M64
            elif k == 'if':
                if not cond(ins[1], ins[2], ins[3]):
                    nxt = els[pc] + 1 if pc in els else end[pc] + 1
            elif k == 'else':
                nxt = end[[j for j in end if els.get(j) == pc][0]] + 1
            elif k == 'end':
                if body[start[pc]][0] == 'loop':
                    nxt = start[pc] + 1
            elif k == 'break':
                nxt = end[enc[pc]] + 1
            elif k == 'cont':
                nxt = enc[pc] + 1
            elif k == 'assert':
                if not cond(ins[1], ins[2], ins[3]):
                    raise PTrap("assert failed")
            elif k == 'ret':
                return None if ins[1] is None else val(ins[1])
            elif k == 'trap':
                raise PTrap("trap")
            pc = nxt
        return None

    return call(mod.func(name), list(args), 0)


def _f(x): return struct.unpack('<d', struct.pack('<Q', x & M64))[0]
def _b(x):
    if x != x: return 0x7FF8000000000000          # every NaN result is the canonical quiet NaN, on every target
    return struct.unpack('<Q', struct.pack('<d', x))[0]


def _falu(op, a, b):
    x, y = _f(a), _f(b)
    if op == 'fadd': return _b(x + y)
    if op == 'fsub': return _b(x - y)
    if op == 'fmul': return _b(x * y)
    if op == 'fdiv':
        if y == 0.0:
            if x != x or x == 0.0: return _b(float('nan'))
            neg = (x < 0) != (struct.pack('<d', y)[7] >> 7 == 1)
            return _b(float('-inf') if neg else float('inf'))
        return _b(x / y)
    if op == 'fsqrt':
        import math
        return _b(float('nan') if x < 0 or x != x else math.sqrt(x))
    if op == 'itof': return _b(float(s64(a)))
    if op == 'ftoi':
        if x != x or not (-2.0**63 < x < 2.0**63): raise PTrap("float to int out of range")
        return int(x) & M64
    if op == 'feq': return int(x == y)
    if op == 'flt': return int(x < y)
    if op == 'fle': return int(x <= y)


def alu(op, a, b):
    if op in FLOAT_OPS: return _falu(op, a, b)
    if op == 'add': return (a + b) & M64
    if op == 'sub': return (a - b) & M64
    if op == 'mul': return (a * b) & M64
    if op == 'and': return a & b
    if op == 'or': return a | b
    if op == 'xor': return a ^ b
    if op in ('rotl', 'rotr'):
        k = (b & 63) if op == 'rotl' else (-b) & 63
        return ((a << k) | (a >> (64 - k))) & M64 if k else a
    if op in ('rotl32', 'rotr32'):
        k = (b & 31) if op == 'rotl32' else (-b) & 31
        a &= 0xFFFFFFFF
        return ((a << k) | (a >> (32 - k))) & 0xFFFFFFFF if k else a
    if op == 'bswap32': return int.from_bytes((a & 0xFFFFFFFF).to_bytes(4, 'little'), 'big')
    if op == 'bswap64': return int.from_bytes(a.to_bytes(8, 'little'), 'big')
    if op == 'popcnt': return bin(a).count('1')
    if op == 'shl': return (a << (b & 63)) & M64
    if op == 'shr': return a >> (b & 63)
    if op == 'sar': return (s64(a) >> (b & 63)) & M64
    if op in ('udiv', 'urem', 'div', 'rem'):
        if b == 0:
            raise PTrap("divide by zero")
        if op == 'udiv': return a // b
        if op == 'urem': return a % b
        x, y = s64(a), s64(b)
        q = abs(x) // abs(y)
        if (x < 0) != (y < 0):
            q = -q
        return (q & M64) if op == 'div' else ((x - q * y) & M64)
    raise PError(op)
