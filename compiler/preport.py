#!/usr/bin/env python3
"""preport: configurable error and bug reporting for P.

Levels (most to least terse):  off < min < normal < verbose < forensic
  min       one line: CODE file:line message
  normal    + the source line, the function, a hint and the fix catalogue entry
  verbose   + values of every variable the failing statement touched, call stack with source lines, buffer facts
  forensic  + every local of every frame, the last 25 executed source lines, a hex window around the buffer index, the IR near the fault
Formats: text (humans), json (tools), ai (one compact JSON object per line with stable codes, for LLM tool loops).
Modes pick defaults: dev = verbose, test = verbose, release = min. Precedence: CLI flag > env (P_REPORT, P_FORMAT, P_MODE) > `pragma report LEVEL` in the source > p.toml [report] > mode default.
`p explain CODE` prints the catalogue entry for any code."""
import re, os, json, collections
from pcore import *
import px86

LEVELS = ['off', 'min', 'normal', 'verbose', 'forensic']
MODE_DEFAULT = {'dev': 'verbose', 'test': 'verbose', 'release': 'min'}

# code -> (regex on the message, meaning, typical fixes)
CATALOG = {
    'E-BOUNDS-LOAD': (r'out of bounds load', 'A load read past the end of a buffer (the index counts elements of the access width, not bytes).', ['loop to `len s` shifted by log2(width): n = shr (len s) 3 for 64-bit', 'check the index before the load', 'slice a window first and index into it']),
    'E-BOUNDS-STORE': (r'out of bounds store', 'A store wrote past the end of a buffer.', ['size the output buffer in the caller', 'compare the index with `len` first', 'use `std.mem.copy`, which clamps']),
    'E-SLICE': (r'slice out of bounds', '`slice buf off n` needs off <= len and n <= len - off.', ['compute n = sub len off first', 'clamp with umin']),
    'E-DIV0': (r'divide by zero', 'Division or remainder by zero traps (never undefined behaviour).', ['guard the divisor: if eq d 0 ... end', 'use `urem`/`udiv` only with a proven nonzero divisor']),
    'E-ASSERT': (r'assert failed', 'An `assert`/`dassert` condition was false.', ['the condition is the contract: find the caller that breaks it']),
    'E-TRAP': (r'^trap$', 'An explicit `trap` statement was reached (for example an out-of-range table index or an unreachable branch).', ['print the call stack (verbose) to see who got here']),
    'E-STACK': (r'stack', 'Recursion went too deep.', ['make the recursion iterative', 'add a depth parameter and stop']),
    'E-FTOI': (r'float to int', '`ftoi` of NaN or of a value outside the i64 range.', ['clamp the float first with flt/fle', 'test feq x x to reject NaN']),
    'E-FUEL': (r'out of fuel', 'The VM instruction budget ran out (probably an endless loop).', ['check the loop exit condition', 'raise --fuel if the work is real']),
    'E-NATIVE-TRAP': (r'native code trapped', 'Native code hit a trap instruction; the same call was replayed in the checked VM to find the cause.', ['see the replay report below']),
    'E-NESTED': (r"unknown value '[(\[]", 'P has no nested expressions: one operation per line.', ['split `x = f (g y)` into `t = g y` then `x = f t`']),
    'E-UNKNOWN-NAME': (r"unknown value", 'A name was used before it was assigned in this scope.', ['declare accumulators before the loop', 'names assigned inside if/for/loop do not exist after `end`']),
    'E-TYPE-BUF': (r"is a buf, an integer is needed|is not a buf", 'A buf was used as a number or a number as a buf.', ['use `n = len s` or `x = ld8 s i`']),
    'E-ARITY': (r'wrong argument count|takes \d+ arguments', 'A call has the wrong number of arguments.', ['match the callee signature']),
    'E-CAPS': (r'needs capability', 'The caller does not hold a capability its callee needs.', ['add `!cap` to the caller, or do not call it']),
    'E-NO-RET': (r'must end with ret or trap', 'An i64 function can fall off its end.', ['finish with `ret x` or `trap`']),
    'E-SLOTS': (r'too many live values', 'More than 24 values are live at once.', ['reuse names', 'end blocks earlier', 'split the function']),
    'E-BUF-SLOT': (r'buf must be among', 'Buffers must be declared first (the first 10 slots).', ['put buf parameters first']),
    'E-SYNTAX': (r'cannot parse|malformed|unexpected', 'The line does not match any statement form.', ['see docs/LANGUAGE.md or AI-PROMPT.md']),
    'E-MODULE': (r'module not found|private to module', 'A `use` could not be resolved or reaches a private name.', ['ppm add NAME', 'check the module path']),
}
def code_of(msg):
    for c, (rx, _, _) in CATALOG.items():
        if re.search(rx, msg): return c
    return 'E-GENERIC'
def explain(code):
    if code not in CATALOG: return f'{code}: no catalogue entry'
    rx, meaning, fixes = CATALOG[code]
    return f'{code}\n  meaning: {meaning}\n  fixes:\n' + '\n'.join(f'    - {f}' for f in fixes)

# ------------------------------------------------------------------ config
def resolve_level(cli=None, mode=None, pragma=None, toml=None):
    mode = mode or os.environ.get('P_MODE') or 'dev'
    lvl = cli or os.environ.get('P_REPORT') or pragma or toml or MODE_DEFAULT.get(mode, 'normal')
    if lvl not in LEVELS: raise PError(f"unknown report level '{lvl}' (choose {', '.join(LEVELS)})")
    return lvl, mode
def resolve_format(cli=None):
    f = cli or os.environ.get('P_FORMAT') or 'text'
    if f not in ('text', 'json', 'ai'): raise PError(f"unknown report format '{f}' (text, json, ai)")
    return f

# ------------------------------------------------------------------ origin helpers
def origin_of(text, line1):
    o = getattr(text, 'origins', None)
    if o and 0 < line1 <= len(o): return o[line1 - 1]
    return ('<input>', line1, '')
def names_at(f, line):
    m = {}
    for slot, name, ln in f.decls:
        if ln <= line: m[slot] = name
    return m
def fmtval(v):
    if isinstance(v, Buf): return f'buf(len={v.n})'
    if v is None: return '<unset>'
    sv = s64(v)
    return str(sv) if abs(sv) < 10**6 or sv == v else f'{sv} (0x{v:x})'

# ------------------------------------------------------------------ compile-time diagnostics
GRAMMAR = {'ld': 'x = ld8|ld16|ld32|ld64 BUF INDEX', 'st': 'st8|st16|st32|st64 BUF INDEX VALUE', 'call': 'x = call FN ARG...   or   call FN ARG...', 'if': 'if CC A B ... [else ...] end   (CC: eq ne lt le gt ge ult ule ugt uge)',
           'for': 'for i LO HI [STEP] ... end', 'ret': 'ret VALUE', 'assert': 'assert CC A B', 'fn': 'fn NAME a:i64 s:buf -> i64 [!cap]'}
def render_diag(e, text=None, mod=None, level='normal', fmt='text', path=None):
    msg = str(e); level_i = LEVELS.index(level)
    pline = None
    m = re.match(r'line (\d+):', msg) or re.match(r'(?:fn \S+, )?line (\d+):', msg)
    if m: pline = int(m.group(1))
    else:
        m2 = re.match(r'fn (\S+?)(?:, instr (\d+))?[:,]', msg)
        if m2 and mod is not None and mod.func(m2.group(1)) is not None:
            f = mod.funcs[mod.func(m2.group(1))]; ix = int(m2.group(2)) if m2.group(2) else len(f.lines) - 1
            if 0 <= ix < len(f.lines): pline = f.lines[ix]
    file, line, src = origin_of(text, pline) if (pline and text is not None) else (path or '<input>', pline or 0, '')
    code = code_of(msg)
    d = dict(ok=False, code=code, file=file, line=line, message=re.sub(r'^(fn \S+, )?(line \d+: |instr \d+: )', '', msg))
    if level_i >= 2:
        d['source'] = src
        hint = re.search(r"\(did you mean '([^']+)'\?\)|\((declare it[^)]*)\)", msg)
        if hint: d['hint'] = hint.group(1) and f"did you mean '{hint.group(1)}'?" or hint.group(2)
        d['fixes'] = CATALOG.get(code, (0, 0, []))[2]
    if level_i >= 3 and src:
        kw = src.split()[0] if src.split() else ''
        kw = 'ld' if kw.startswith('ld') or (len(src.split()) > 2 and src.split()[2].startswith('ld')) else kw
        d['grammar'] = GRAMMAR.get(kw) or GRAMMAR.get(src.split()[2][:2] if len(src.split()) > 2 else '', '')
        if text is not None and pline:
            lines = text.splitlines()
            d['expanded_to'] = lines[pline - 1]
            try:
                full = open(file).read().splitlines(); d['context'] = [f'{i + 1}: {full[i]}' for i in range(max(0, line - 3), min(len(full), line + 2))]
            except OSError: pass
    if level_i >= 4 and mod is not None:
        d['functions'] = [f.name for f in mod.funcs]
        if text is not None: d['preprocessed_line'] = pline
    return d, _format_diag(d, level_i, fmt)
def _format_diag(d, level_i, fmt):
    if fmt == 'json': return json.dumps(d, indent=1)
    if fmt == 'ai': return json.dumps(d, separators=(',', ':'))
    if level_i <= 1: return f"{d['code']} {d['file']}:{d['line']}: {d['message']}"
    out = [f"error[{d['code']}]: {d['message']}", f"  --> {d['file']}:{d['line']}"]
    if d.get('source'): out += ['   |', f"{d['line']:>3}| {d['source']}", '   |']
    if d.get('hint'): out.append(f"  hint: {d['hint']}")
    if d.get('fixes'): out += ['  usual fixes:'] + [f'    - {x}' for x in d['fixes']]
    if d.get('grammar'): out.append(f"  statement form: {d['grammar']}")
    if d.get('context'): out += ['  context:'] + [f'    {x}' for x in d['context']]
    if d.get('expanded_to') and d['expanded_to'] != d.get('source'): out.append(f"  compiled from: {d['expanded_to']}")
    if d.get('functions'): out.append(f"  functions in program: {', '.join(d['functions'])}")
    return '\n'.join(out)

# ------------------------------------------------------------------ run-time traps
class Tracer:
    def __init__(self, mod, depth_keep=25):
        self.mod, self.stack, self.ring, self.depth = mod, {}, collections.deque(maxlen=depth_keep), 0
    def __call__(self, fi, pc, ins, R, depth):
        self.stack[depth] = (fi, pc, R); self.depth = depth
        f = self.mod.funcs[fi]
        self.ring.append((f.name, f.lines[pc] if pc < len(f.lines) else 0, ins[0]))

def run_checked(mod, text, name, args, level='verbose', host=None, fuel=10_000_000, depth_limit=200, fmt='text'):
    """runs in the checked VM; returns (result, None) or (None, report). `mod` must be the parsed, unoptimised module (it has line tables)."""
    tr = Tracer(mod)
    try:
        r = run_vm(mod, name, [Buf(a) if isinstance(a, (bytearray, bytes)) else a & M64 for a in args], host=host, fuel=fuel, depth_limit=depth_limit, hook=tr if LEVELS.index(level) >= 1 else None)
        return r, None
    except PTrap as e:
        return None, render_trap(e, tr, mod, text, level, fmt)

def _frame(mod, text, fi, pc, R, forensic=False):
    f = mod.funcs[fi]; pl = f.lines[pc] if pc < len(f.lines) else 0
    file, line, src = origin_of(text, pl) if text is not None else ('<input>', pl, '')
    names = names_at(f, pl)
    vals = {names.get(s, f'slot{s}'): fmtval(R[s]) for s in range(MAXSLOT) if R[s] is not None and (forensic or s in names)}
    return dict(fn=f.name, file=file, line=line, source=src, locals=vals)

def render_trap(e, tr, mod, text, level, fmt):
    msg = str(e); li = LEVELS.index(level); code = code_of(msg)
    fi, pc, R = tr.stack.get(tr.depth, (None, None, None))
    d = dict(ok=False, code=code, kind='trap', message=msg)
    if fi is not None:
        f = mod.funcs[fi]; ins = f.body[pc]; pl = f.lines[pc] if pc < len(f.lines) else 0
        file, line, src = origin_of(text, pl) if text is not None else ('<input>', pl, '')
        d.update(file=file, line=line, fn=f.name)
        if li >= 2:
            d['source'] = src; d['fixes'] = CATALOG.get(code, (0, 0, []))[2]
        if li >= 3:
            names = names_at(f, pl); touched = {}
            for s in sorted(px86.reads(ins, mod)):
                if R[s] is not None: touched[names.get(s, f'slot{s}')] = fmtval(R[s])
            d['values'] = touched
            if ins[0] in ('ld', 'st'):
                bslot = ins[3] if ins[0] == 'ld' else ins[2]; ixop = ins[4] if ins[0] == 'ld' else ins[3]; w = ins[1] // 8
                b = R[bslot]; ix = (R[ixop[1]] if ixop[0] == 'r' else ixop[1] & M64)
                if isinstance(b, Buf): d['bounds'] = f"index {ix} of {b.n // w} element(s) of {w} byte(s); buffer is {b.n} bytes"
            elif ins[0] == 'slice':
                b = R[ins[2]]; off = R[ins[3][1]] if ins[3][0] == 'r' else ins[3][1]; ln = R[ins[4][1]] if ins[4][0] == 'r' else ins[4][1]
                d['bounds'] = f'slice offset {off} length {ln} of a {b.n}-byte buffer'
            elif ins[0] == 'alu' and ins[1] in ('div', 'rem', 'udiv', 'urem'):
                d['bounds'] = f"divisor is {fmtval(R[ins[4][1]] if ins[4][0] == 'r' else ins[4][1])}"
            elif ins[0] == 'assert':
                a = R[ins[2][1]] if ins[2][0] == 'r' else ins[2][1]; b2 = R[ins[3][1]] if ins[3][0] == 'r' else ins[3][1]
                d['bounds'] = f'assert {ins[1]} failed with {fmtval(a)} and {fmtval(b2)}'
            d['stack'] = [_frame(mod, text, tr.stack[k][0], tr.stack[k][1], tr.stack[k][2]) for k in sorted(tr.stack, reverse=True) if k <= tr.depth]
        if li >= 4:
            d['stack'] = [_frame(mod, text, tr.stack[k][0], tr.stack[k][1], tr.stack[k][2], True) for k in sorted(tr.stack, reverse=True) if k <= tr.depth]
            d['last_executed'] = [f'{fn}:{ln} ({k})' for fn, ln, k in list(tr.ring)]
            d['ir'] = [f'{i:3d}{" >>" if i == pc else "   "} {f.body[i]}' for i in range(max(0, pc - 4), min(len(f.body), pc + 3))]
            if ins[0] in ('ld', 'st'):
                b = R[ins[3] if ins[0] == 'ld' else ins[2]]
                if isinstance(b, Buf):
                    ix = (R[(ins[4] if ins[0] == 'ld' else ins[3])[1]] if (ins[4] if ins[0] == 'ld' else ins[3])[0] == 'r' else (ins[4] if ins[0] == 'ld' else ins[3])[1] & M64)
                    lo = min(max(0, ix * (ins[1] // 8) - 16), b.n); d['buffer_window'] = dict(offset=lo, hex=bytes(b.mem[b.off + lo: b.off + min(b.n, lo + 48)]).hex())
    return d, _format_trap(d, li, fmt)

def _format_trap(d, li, fmt):
    if fmt == 'json': return json.dumps(d, indent=1)
    if fmt == 'ai': return json.dumps(d, separators=(',', ':'))
    if li <= 1: return f"{d['code']} {d.get('file', '?')}:{d.get('line', '?')}: {d['message']}"
    out = [f"trap[{d['code']}]: {d['message']}", f"  --> {d.get('file', '?')}:{d.get('line', '?')}  in fn {d.get('fn', '?')}"]
    if d.get('source'): out += ['   |', f"{d['line']:>3}| {d['source']}", '   |']
    if d.get('bounds'): out.append(f"  why: {d['bounds']}")
    if d.get('values'): out.append('  values: ' + ', '.join(f'{k}={v}' for k, v in d['values'].items()))
    if d.get('fixes'): out += ['  usual fixes:'] + [f'    - {x}' for x in d['fixes']]
    if d.get('stack'):
        out.append('  call stack (innermost first):')
        for fr in d['stack']:
            out.append(f"    {fr['fn']}  {fr['file']}:{fr['line']}   {fr['source']}")
            if li >= 4: out.append('      locals: ' + ', '.join(f'{k}={v}' for k, v in fr['locals'].items()))
    if d.get('last_executed'): out += ['  last executed (oldest first):', '    ' + ' -> '.join(d['last_executed'])]
    if d.get('buffer_window'): out.append(f"  buffer bytes from offset {d['buffer_window']['offset']}: {d['buffer_window']['hex']}")
    if d.get('ir'): out += ['  IR near the fault:'] + [f'    {x}' for x in d['ir']]
    return '\n'.join(out)
