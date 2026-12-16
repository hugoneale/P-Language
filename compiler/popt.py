"""P IR optimiser. Input and output are verified slot IR; the result is always re-verified by the caller,
so a wrong rewrite is caught by the verifier or by differential testing, never trusted.

Passes (each can be switched off by the self-tuner):
  simplify  constant folding, strength reduction (mul/udiv/urem by powers of two), identities (x+0, x*1, x^x ...)
  prop      constant and copy propagation inside straight-line regions
  dce       removal of values that are never read (loads, divides and calls are kept: they can trap or have effects)
  accum     accumulator recursion: `x = call self ...; r = add y x; ret r` at the end of a function becomes a loop
            that carries y in an accumulator (also for mul, xor, and, or). The calls happen in the same order with
            the same arguments, and wrapping integer arithmetic is associative and commutative, so the result is
            bit-identical; only the depth of the stack shrinks. This is the rewrite gcc -O2 applies to fib.
"""
import copy
from pcore import alu, M64, s64, PError, PTrap
from px86 import reads, writes, block_ends

DEFAULT = dict(simplify=True, prop=True, dce=True, accum=True)
FIELDS = {'set': [2], 'alu': [3, 4], 'ld': [4], 'st': [3, 4], 'slice': [3, 4], 'if': [2, 3], 'assert': [2, 3], 'ret': [1]}


def is_imm(o): return o is not None and o[0] == 'i'
def pow2(v): return v > 0 and v & (v - 1) == 0


def simplify(ins):
    if ins[0] != 'alu':
        return ins
    _, op, d, a, b = ins
    if is_imm(a) and is_imm(b) and op not in ('div', 'rem', 'udiv', 'urem', 'ftoi'):
        return ('set', d, ('i', s64(alu(op, a[1] & M64, b[1] & M64))))
    if op in ('add', 'mul', 'and', 'or', 'xor') and is_imm(a) and not is_imm(b):
        a, b = b, a                                      # commutative: constant on the right
    if is_imm(b):
        v = b[1]
        if op in ('add', 'sub', 'or', 'xor', 'shl', 'shr', 'sar', 'rotl', 'rotr') and v == 0: return ('set', d, a)
        if op == 'mul':
            if v == 0: return ('set', d, ('i', 0))
            if v == 1: return ('set', d, a)
            if pow2(v): return ('alu', 'shl', d, a, ('i', v.bit_length() - 1))
        if op == 'and' and v == -1: return ('set', d, a)
        if op == 'and' and v == 0: return ('set', d, ('i', 0))
        if op == 'udiv' and v == 1: return ('set', d, a)
        if op == 'udiv' and pow2(v): return ('alu', 'shr', d, a, ('i', v.bit_length() - 1))
        if op == 'urem' and pow2(v): return ('alu', 'and', d, a, ('i', v - 1))
    if a[0] == 'r' and b[0] == 'r' and a[1] == b[1]:
        if op in ('xor', 'sub'): return ('set', d, ('i', 0))
        if op in ('and', 'or'): return ('set', d, a)
    return ('alu', op, d, a, b)


def prop(body, mod):
    out, env = [], {}
    def kill(sl):
        env.pop(sl, None)
        for k in [k for k, v in env.items() if v[0] == 'r' and v[1] == sl]: del env[k]
    for ins in body:
        k = ins[0]
        if k in ('loop', 'if', 'else', 'end', 'break', 'cont'):
            if k == 'if' and False: pass
            ins = list(ins)
            if k == 'if':
                for f in (2, 3):
                    if ins[f][0] == 'r' and ins[f][1] in env: ins[f] = env[ins[f][1]]
            ins = tuple(ins)
            env.clear(); out.append(ins); continue
        ins = list(ins)
        for f in FIELDS.get(k, []):
            o = ins[f]
            if o is not None and o[0] == 'r' and o[1] in env:
                ins[f] = env[o[1]]
        if k in ('call', 'callh'):
            sig = (mod.funcs if k == 'call' else mod.imports)[ins[1]]
            ins[3] = [env.get(o[1], o) if (t == 'i' and o[0] == 'r') else o for o, t in zip(ins[3], sig.params)]
        ins = simplify(tuple(ins)) if k == 'alu' else tuple(ins)
        for w in writes(ins): kill(w)
        if ins[0] == 'set':
            src = ins[2]
            if not (src[0] == 'r' and src[1] == ins[1]): env[ins[1]] = src
        out.append(ins)
    return out


def dce(body, mod):
    changed = True
    while changed:
        changed = False
        end, els = block_ends(body)
        loops = [(j, end[j]) for j in end if body[j][0] == 'loop']
        keep = []
        for i, ins in enumerate(body):
            if ins[0] in ('set', 'alu', 'len') and not (ins[0] == 'alu' and ins[1] in ('div', 'rem', 'udiv', 'urem', 'ftoi')):
                d = ins[1] if ins[0] in ('set', 'len') else ins[2]
                used = set()
                for j in range(i + 1, len(body)): used |= reads(body[j], mod)
                for (s0, e0) in loops:
                    if s0 <= i <= e0:
                        for j in range(s0, e0 + 1): used |= reads(body[j], mod)
                if d not in used or (ins[0] == 'set' and ins[2] == ('r', d)):
                    changed = True; continue
            keep.append(ins)
        body = keep
    return body


def optimize(mod, flags=None, per_fn=None):
    """Returns a new module. flags applies to all functions unless per_fn[name] overrides."""
    out = copy.deepcopy(mod)
    for f in out.funcs:
        fl = dict(DEFAULT, **(flags or {}), **((per_fn or {}).get(f.name, {})))
        body = f.body
        for _ in range(2):
            if fl['simplify']: body = [simplify(i) for i in body]
            if fl['prop']: body = prop(body, mod)
            if fl['dce']: body = dce(body, mod)
        if fl['accum']:
            body = accumulate(f, out.funcs.index(f), body, mod) or body
        f.body = body
    return out


# ---------------------------------------------------------------- accumulator recursion
PEEL = False
ACC_OPS = {'add': 0, 'mul': 1, 'xor': 0, 'or': 0, 'and': -1}


def accumulate(f, fi, body, mod, max_slots=24):
    """Returns the rewritten body, or None when the function does not have the shape (see the module docstring)."""
    if f.ret != 'i' or any(t != 'i' for t in f.params) or len(body) < 3:
        return None
    c, a, r = body[-3], body[-2], body[-1]
    if not (c[0] == 'call' and c[1] == fi and c[2] is not None and a[0] == 'alu' and a[1] in ACC_OPS
            and r[0] == 'ret' and r[1] == ('r', a[2])):
        return None
    x = c[2]
    if a[3] == ('r', x): y = a[4]
    elif a[4] == ('r', x): y = a[3]
    else: return None
    if y == ('r', x) or y is None:
        return None
    depth = 0                                            # the tail call must be at the top level of the function
    for ins in body[:-3]:
        if ins[0] in ('loop', 'if'): depth += 1
        elif ins[0] == 'end': depth -= 1
    if depth != 0:
        return None
    if any(i[0] in ('break', 'cont') for i in body[:-3]) and not any(i[0] == 'loop' for i in body[:-3]):
        return None
    n = len(f.params)
    top = _max_slot_calls(f, mod)
    acc, tmp = top, top + 1
    argt = list(range(top + 2, top + 2 + n))
    if top + 2 + n > max_slots:
        return None
    op, ident = a[1], ACC_OPS[a[1]]
    out = []
    if PEEL and body[0][0] == 'if' and body[1][0] == 'ret' and body[2][0] == 'end' and body[1][1] is not None:
        out += list(body[:3])                            # a leading base case is tested once before the loop (acc is
                                                         # still the identity there, so it returns the value as is);
                                                         # the backend's shrink-wrapping then applies to it
    out += [('set', acc, ('i', ident)), ('loop',)]
    for ins in body[:-3]:
        if ins[0] == 'ret':
            if ins[1] is None: return None
            out += [('alu', op, tmp, ('r', acc), ins[1]), ('ret', ('r', tmp))]
        else:
            out.append(ins)
    out.append(('alu', op, acc, ('r', acc), y))          # y is ready; the self-call becomes the next turn of the loop
    params = set(range(n))
    later = lambda j: {a[1] for a in c[3][j + 1:] if a[0] == 'r'}
    if all(j not in later(j) for j in range(n)):          # no argument reads a parameter assigned before it:
        for j, arg in enumerate(c[3]):                     # assign the parameters directly, no temporaries
            if arg != ('r', j):
                out.append(('set', j, arg))
    else:
        for j, arg in enumerate(c[3]):
            out.append(('set', argt[j], arg))
        for j in range(n):
            out.append(('set', j, ('r', argt[j])))
    out += [('cont',), ('end',), ('ret', ('r', acc))]
    return out


# ---------------------------------------------------------------- inlining
INLINE_MAX = 14


def _inlinable(f, mod):
    if any(t != 'i' for t in f.params) or f.caps or f.ret not in ('i', None) or len(f.body) > INLINE_MAX or not f.body:
        return False
    if any(i[0] not in ('set', 'alu', 'assert') for i in f.body[:-1]):
        return False
    last = f.body[-1]
    return last[0] == 'ret' or (f.ret is None and last[0] == 'ret')


def _max_slot(f):
    m = sum(2 if t == 'b' else 1 for t in f.params)
    for i in f.body:
        for s in writes(i) | reads(i, None if i[0] not in ('call', 'callh') else _DUMMY):
            m = max(m, s + 1)
    return m


class _D:
    funcs = imports = ()
_DUMMY = _D()


def _shift(o, base):
    return ('r', o[1] + base) if o is not None and o[0] == 'r' else o


def inline(mod, max_slots=24):
    """Replace calls to tiny straight-line integer functions by their bodies (callees are inlined bottom-up).
    Returns (new module, number of call sites inlined)."""
    out = copy.deepcopy(mod)
    count = 0
    ok = {i for i, f in enumerate(out.funcs) if _inlinable(f, out)}
    for f in out.funcs:
        body, base = [], None
        local_max = None
        for ins in f.body:
            if ins[0] == 'call' and ins[1] in ok and out.funcs[ins[1]] is not f:
                g = out.funcs[ins[1]]
                if local_max is None:
                    local_max = max(_max_slot_calls(f, out), 0)
                need = _max_slot(g)
                if local_max + need > max_slots:
                    body.append(ins); continue
                b0 = local_max
                for j, a in enumerate(ins[3]):
                    body.append(('set', b0 + j, a))
                for gi in g.body:
                    k = gi[0]
                    if k == 'set': body.append(('set', gi[1] + b0, _shift(gi[2], b0)))
                    elif k == 'alu': body.append(('alu', gi[1], gi[2] + b0, _shift(gi[3], b0), _shift(gi[4], b0)))
                    elif k == 'assert': body.append(('assert', gi[1], _shift(gi[2], b0), _shift(gi[3], b0)))
                    elif k == 'ret' and gi[1] is not None and ins[2] is not None:
                        body.append(('set', ins[2], _shift(gi[1], b0)))
                count += 1
            else:
                body.append(ins)
        f.body = body
    return out, count


def _max_slot_calls(f, mod):
    m = sum(2 if t == 'b' else 1 for t in f.params)
    for i in f.body:
        for s in writes(i) | reads(i, mod):
            m = max(m, s + 1)
    return m
