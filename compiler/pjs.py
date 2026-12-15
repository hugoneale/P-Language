#!/usr/bin/env python3
"""pjs: P -> JavaScript for the integer/float subset (no bufs, no host calls). Used by dP so UI handlers can call P functions in the browser.
Values are unsigned 64-bit BigInts exactly like the VM, so results match bit for bit (NaN payload aside).
Convention: a function whose name ends in _f64 takes and returns f64 numbers; every other function takes and returns integers."""
from pcore import *

RUNTIME = r'''const _u=x=>BigInt.asUintN(64,x),_s=x=>BigInt.asIntN(64,x),_dv=new DataView(new ArrayBuffer(8));
const _f=a=>(_dv.setBigUint64(0,a),_dv.getFloat64(0)),_b=x=>x!==x?0x7ff8000000000000n:(_dv.setFloat64(0,x),_dv.getBigUint64(0));
const _t=m=>{throw new Error("trap: "+m)};
const _bsw=(a,n)=>{let r=0n;for(let i=0;i<n;i++){r=(r<<8n)|((a>>BigInt(8*i))&255n)}return r};
const _pop=a=>{let c=0n;while(a){c+=a&1n;a>>=1n}return c};
const _rl=(a,k)=>{k&=63n;return k?_u((a<<k)|(a>>(64n-k))):a},_rl32=(a,k)=>{a&=0xffffffffn;k&=31n;return k?((a<<k)|(a>>(32n-k)))&0xffffffffn:a};
const _f2i=x=>{if(x!==x||x>=9223372036854775808||x<=-9223372036854775808)_t("float to int out of range");return _u(BigInt(Math.trunc(x)))};
'''
ALU = {
    'add': '_u(a+b)', 'sub': '_u(a-b)', 'mul': '_u(a*b)', 'and': '(a&b)', 'or': '(a|b)', 'xor': '(a^b)',
    'shl': '_u(a<<(b&63n))', 'shr': '(a>>(b&63n))', 'sar': '_u(_s(a)>>(b&63n))',
    'div': '(b===0n?_t("divide by zero"):_u(_s(a)/_s(b)))', 'rem': '(b===0n?_t("divide by zero"):_u(_s(a)%_s(b)))',
    'udiv': '(b===0n?_t("divide by zero"):a/b)', 'urem': '(b===0n?_t("divide by zero"):a%b)',
    'rotl': '_rl(a,b)', 'rotr': '_rl(a,(64n-(b&63n))&63n)', 'rotl32': '_rl32(a,b)', 'rotr32': '_rl32(a,(32n-(b&31n))&31n)',
    'bswap32': '_bsw(a&0xffffffffn,4)', 'bswap64': '_bsw(a,8)', 'popcnt': '_pop(a)',
    'fadd': '_b(_f(a)+_f(b))', 'fsub': '_b(_f(a)-_f(b))', 'fmul': '_b(_f(a)*_f(b))', 'fdiv': '_b(_f(a)/_f(b))', 'fsqrt': '_b(Math.sqrt(_f(a)))',
    'itof': '_b(Number(_s(a)))', 'ftoi': '_f2i(_f(a))', 'feq': '(_f(a)===_f(b)?1n:0n)', 'flt': '(_f(a)<_f(b)?1n:0n)', 'fle': '(_f(a)<=_f(b)?1n:0n)',
}
CC = {'eq': 'a===b', 'ne': 'a!==b', 'lt': '_s(a)<_s(b)', 'le': '_s(a)<=_s(b)', 'gt': '_s(a)>_s(b)', 'ge': '_s(a)>=_s(b)',
      'ult': 'a<b', 'ule': 'a<=b', 'ugt': 'a>b', 'uge': 'a>=b'}


def _o(x):
    return f's{x[1]}' if x[0] == 'r' else f'{x[1] & M64}n'


def _sub(tpl, a, b):
    import re
    return re.sub(r'\b[ab]\b', lambda m: a if m.group() == 'a' else b, tpl)


def func_js(mod, f):
    for t in f.params:
        if t != 'i': raise PError(f"{f.name}: only integer/float functions can be used from dP (buf parameter)")
    if f.caps: raise PError(f"{f.name}: functions with capabilities cannot run in the browser")
    out, slots = [], set(range(len(f.params)))
    for i in f.body:
        k = i[0]
        if k == 'set': slots.add(i[1]); out.append(f's{i[1]}={_o(i[2])};')
        elif k == 'alu': slots.add(i[2]); out.append(f's{i[2]}={_sub(ALU[i[1]], _o(i[3]), _o(i[4]))};')
        elif k == 'if': out.append('if(' + _sub(CC[i[1]], _o(i[2]), _o(i[3])) + '){')
        elif k == 'else': out.append('}else{')
        elif k == 'end': out.append('}')
        elif k == 'loop': out.append('for(;;){')
        elif k == 'break': out.append('break;')
        elif k == 'cont': out.append('continue;')
        elif k == 'ret': out.append(f'return {_o(i[1])};' if i[1] is not None else 'return 0n;')
        elif k == 'trap': out.append('_t("trap");')
        elif k == 'assert': out.append('if(!(' + _sub(CC[i[1]], _o(i[2]), _o(i[3])) + '))_t("assert failed");')
        elif k == 'call':
            if i[2] is not None: slots.add(i[2])
            call = f'_p_{mod.funcs[i[1]].name}(' + ','.join(_o(a) for a in i[3]) + ')'
            out.append(f's{i[2]}={call};' if i[2] is not None else call + ';')
        else: raise PError(f"{f.name}: '{k}' (memory access) is not available in the browser bridge")
    decl = 'let ' + ','.join(f's{s}=' + (f'p{s}' if s < len(f.params) else '0n') for s in sorted(slots)) + ';' if slots else ''
    return f'function _p_{f.name}(' + ','.join(f'p{j}' for j in range(len(f.params))) + '){' + decl + '\n' + '\n'.join(out) + '\nreturn 0n;}'


def module_js(mod, names=None):
    """JS for every bridgeable function (or only `names` and what they call) plus a P.<name>(numbers...) facade"""
    want = None
    if names is not None:
        want, todo = set(), [mod.func(n) for n in names]
        while todo:
            x = todo.pop()
            if x is None or x in want: continue
            want.add(x)
            todo += [i[1] for i in mod.funcs[x].body if i[0] == 'call']
    parts, facade = [RUNTIME], ['const P={};']
    for idx, f in enumerate(mod.funcs):
        if want is not None and idx not in want: continue
        try: parts.append(func_js(mod, f))
        except PError:
            if names is not None and f.name in names: raise
            continue
        if f.name.endswith('_f64'):
            facade.append(f'P.{f.name}=(...a)=>_f(_p_{f.name}(...a.map(_b)));')
        else:
            facade.append(f'P.{f.name}=(...a)=>Number(_s(_p_{f.name}(...a.map(x=>_u(BigInt(Math.trunc(x)))))));')
    return '\n'.join(parts + facade)
