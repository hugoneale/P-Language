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
        'fadd', 'fsub', 'fmul', 'fdiv', 'fsqrt', 'itof', 'ftoi', 'feq', 'flt', 'fle',
        # P7: f32 arithmetic on the low 32 bits of a slot (result zero-extended), and conversions
        'f32add', 'f32sub', 'f32mul', 'f32div', 'f32sqrt', 'ftof32', 'f32tof']
NALU1 = 30                       # ALU ops 0..29 use opcodes 0x10.. (PTH1); the rest use 0x80.. (PTH2)
UNARY = ('bswap32', 'bswap64', 'popcnt', 'fsqrt', 'itof', 'ftoi', 'f32sqrt', 'ftof32', 'f32tof')
FLOAT_OPS = ('fadd', 'fsub', 'fmul', 'fdiv', 'fsqrt', 'itof', 'ftoi', 'feq', 'flt', 'fle')
F32_OPS = ('f32add', 'f32sub', 'f32mul', 'f32div', 'f32sqrt', 'ftof32', 'f32tof')
WIDTHS = [8, 16, 32, 64]
# ---- P7 extensions
ATOMS = ['aload', 'astore', 'aadd', 'axchg', 'acas']          # 64-bit, sequentially consistent, element index, aligned
ATOM_ARGS = dict(aload=0, astore=1, aadd=1, axchg=1, acas=2)  # extra integer operands
IOS = ['inb', 'inw', 'inl', 'outb', 'outw', 'outl']           # x86 port I/O, needs !hw
SYSOPS = ['rdtsc', 'pause', 'fence', 'cli', 'sti', 'hlt']     # rdtsc/cli/sti/hlt need !hw
SYS_HW = ('rdtsc', 'cli', 'sti', 'hlt')
# bulk vector ops over whole bufs: (number of buf operands, takes an integer operand, returns a value, element bytes)
VECS = {'vadd8': (3, 0, 0, 1), 'vadd16': (3, 0, 0, 2), 'vadd32': (3, 0, 0, 4), 'vadd64': (3, 0, 0, 8),
        'vsub8': (3, 0, 0, 1), 'vsub16': (3, 0, 0, 2), 'vsub32': (3, 0, 0, 4), 'vsub64': (3, 0, 0, 8),
        'vand': (3, 0, 0, 1), 'vor': (3, 0, 0, 1), 'vxor': (3, 0, 0, 1), 'vminu8': (3, 0, 0, 1), 'vmaxu8': (3, 0, 0, 1),
        'vcopy': (2, 0, 0, 1), 'vfill8': (1, 1, 0, 1), 'vsum8': (1, 0, 1, 1), 'veq': (2, 0, 1, 1), 'vfind8': (1, 1, 1, 1)}
VECOPS = list(VECS)
# bare-metal AArch64 forms (kind 'hw'): need !hw, only the bare-metal AArch64 target accepts them.
# (op, result type, operands): 'sysreg' = named register, 'i' = integer operand, 'b' = buf operand, 'fn' = function name
HWOPS = {'mrs': ('i', ['sysreg']), 'msr': (None, ['sysreg', 'i']), 'phys': ('b', ['i', 'i']), 'addr': ('i', ['b']),
         'fnaddr': ('i', ['fn']), 'dataend': ('i', []), 'codeend': ('i', []), 'bootarg': ('i', []), 'semihost': ('i', ['i', 'i']),
         'isb': (None, []), 'dsb': (None, []), 'tlbi': (None, []), 'iciall': (None, []), 'svc': (None, []),
         'dcflush': (None, ['i']), 'wfe': (None, []), 'sev': (None, [])}
# system registers: name -> (op0, op1, CRn, CRm, op2)
SYSREGS = {'sctlr_el1': (3, 0, 1, 0, 0), 'cpacr_el1': (3, 0, 1, 0, 2), 'ttbr0_el1': (3, 0, 2, 0, 0), 'ttbr1_el1': (3, 0, 2, 0, 1),
           'tcr_el1': (3, 0, 2, 0, 2), 'esr_el1': (3, 0, 5, 2, 0), 'far_el1': (3, 0, 6, 0, 0), 'mair_el1': (3, 0, 10, 2, 0),
           'vbar_el1': (3, 0, 12, 0, 0), 'elr_el1': (3, 0, 4, 0, 1), 'spsr_el1': (3, 0, 4, 0, 0), 'sp_el0': (3, 0, 4, 1, 0),
           'currentel': (3, 0, 4, 2, 2), 'daif': (3, 3, 4, 2, 1), 'nzcv': (3, 3, 4, 2, 0), 'midr_el1': (3, 0, 0, 0, 0),
           'mpidr_el1': (3, 0, 0, 0, 5), 'id_aa64mmfr0_el1': (3, 0, 0, 7, 0), 'id_aa64isar0_el1': (3, 0, 0, 6, 0),
           'cntfrq_el0': (3, 3, 14, 0, 0), 'cntvct_el0': (3, 3, 14, 0, 2), 'cntpct_el0': (3, 3, 14, 0, 1),
           'cntv_ctl_el0': (3, 3, 14, 3, 1), 'cntv_tval_el0': (3, 3, 14, 3, 0), 'cntv_cval_el0': (3, 3, 14, 3, 2),
           'cntp_ctl_el0': (3, 3, 14, 2, 1), 'cntp_tval_el0': (3, 3, 14, 2, 0), 'cntkctl_el1': (3, 0, 14, 1, 0),
           'tpidr_el1': (3, 0, 13, 0, 4), 'hcr_el2': (3, 4, 1, 1, 0), 'vbar_el2': (3, 4, 12, 0, 0)}


def sysreg_code(name):
    """the 20-bit field of an MRS/MSR instruction for a register name or a raw s<op0>_<op1>_c<n>_c<m>_<op2>"""
    t = SYSREGS.get(name)
    if t is None:
        m = re.fullmatch(r's(\d)_(\d)_c(\d+)_c(\d+)_(\d)', name)
        if not m: return None
        t = tuple(int(x) for x in m.groups())
    o0, o1, cn, cm, o2 = t
    return ((o0 & 1) << 19) | (o1 << 16) | (cn << 12) | (cm << 8) | (o2 << 5)
NARROW = {'u8': ('zext', 8), 'u16': ('zext', 16), 'u32': ('zext', 32), 'i8': ('sext', 8), 'i16': ('sext', 16), 'i32': ('sext', 32)}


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


class Region:
    """a fixed memory region: kind 'static' (zeroed program data) or 'mmio' (device memory at a physical base, needs !hw)"""
    def __init__(self, kind, name, size, base=0):
        self.kind, self.name, self.size, self.base = kind, name, size, base


class SigT:
    """a function-pointer type and its table: handles are indexes into members (function indexes)"""
    def __init__(self, name, params, ret):
        self.name, self.params, self.ret, self.members = name, params, ret, []


class Module:
    def __init__(self):
        self.imports, self.funcs = [], []
        self.regions, self.sigs = [], []

    def region(self, name):
        for i, r in enumerate(self.regions):
            if r.name == name:
                return i
        return None

    def sig(self, name):
        for i, s in enumerate(self.sigs):
            if s.name == name:
                return i
        return None

    def sig_caps(self, si):
        return sorted({c for m in self.sigs[si].members for c in self.funcs[m].caps})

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


def _norm(x, ty):
    kind, w = NARROW[ty]
    if kind == 'zext':
        return [[x, '=', 'and', x, str((1 << w) - 1)]]
    return [[x, '=', 'shl', x, str(64 - w)], [x, '=', 'sar', x, str(64 - w)]]


def expand_narrow(lines):
    """Small integer types u8 u16 u32 i8 i16 i32 for params, locals and returns. A value of a small type always holds its
    canonical i64 form (zero- or sign-extended): it is normalised on entry and after every assignment, so arithmetic
    wraps exactly like C's uint8_t / int16_t etc. `f32` is accepted as a documenting alias of i64 (the slot holds the bits)."""
    out, narrow, rett = [], {}, None
    for n, t in lines:
        if t[0] == 'fn':
            narrow, rett, t2, entry = {}, None, [t[0], t[1]], []
            i = 2
            while i < len(t):
                x = t[i]
                if x == '->' and i + 1 < len(t):
                    r = t[i + 1]
                    if r in NARROW: rett = r; r = 'i64'
                    elif r == 'f32': r = 'i64'
                    t2 += ['->', r]; i += 2; continue
                if ':' in x and not x.startswith('!'):
                    nm, ty = x.split(':', 1)
                    if ty in NARROW: narrow[nm] = ty; entry += _norm(nm, ty); x = nm + ':i64'
                    elif ty == 'f32': x = nm + ':i64'
                t2.append(x); i += 1
            out.append((n, t2)); out += [(n, e) for e in entry]; continue
        if t[0] in ('import', 'sig'):
            out.append((n, [('i64' if (x in NARROW or x == 'f32') else x) for x in t])); continue
        if len(t) >= 3 and t[1] == '=' and ':' in t[0]:
            nm, ty = t[0].split(':', 1)
            if ty not in NARROW and ty not in ('i64', 'f32'):
                raise PError(f"line {n}: unknown type '{ty}' (small types: u8 u16 u32 i8 i16 i32; or i64, f32)")
            if ty in NARROW: narrow[nm] = ty
            t = [nm] + t[1:]
        if t[0] == 'ret' and len(t) == 2 and rett:
            out += [(n, ['__r', '=', t[1]])] + [(n, e) for e in _norm('__r', rett)] + [(n, ['ret', '__r'])]; continue
        out.append((n, t))
        if len(t) >= 3 and t[1] == '=' and t[0] in narrow:
            out += [(n, e) for e in _norm(t[0], narrow[t[0]])]
    return out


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
        if len(t) == 4 and t[1] == '=' and t[2] in ('sext8', 'sext16', 'sext32', 'zext8', 'zext16', 'zext32'):
            w = int(t[2][4:])
            if t[2][0] == 'z':
                out.append((n, [t[0], '=', 'and', t[3], str((1 << w) - 1)]))
            else:
                out += [(n, [t[0], '=', 'shl', t[3], str(64 - w)]), (n, [t[0], '=', 'sar', t[0], str(64 - w)])]
            continue
        if len(t) == 5 and t[1] == '=' and t[2] in ('add32', 'sub32', 'mul32'):
            out += [(n, [t[0], '=', t[2][:3], t[3], t[4]]), (n, [t[0], '=', 'and', t[0], '0xffffffff'])]
            continue
        if len(t) == 5 and t[1] == '=' and t[2] in ('shl32', 'shr32', 'sar32'):
            x, a, b = t[0], t[3], t[4]
            seq = [['__s', '=', 'and', b, '31']]
            if t[2] == 'shl32': seq += [[x, '=', 'shl', a, '__s'], [x, '=', 'and', x, '0xffffffff']]
            elif t[2] == 'shr32': seq += [[x, '=', 'and', a, '0xffffffff'], [x, '=', 'shr', x, '__s']]
            else: seq += [[x, '=', 'shl', a, '32'], [x, '=', 'sar', x, '32'], [x, '=', 'sar', x, '__s'], [x, '=', 'and', x, '0xffffffff']]
            out += [(n, q) for q in seq]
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
    lines = expand_sugar(expand_narrow([(n, t) for n, t in lines if t]))
    lines = expand_threads(lines)
    cur = None
    fnrefs = []
    for n, t in lines:                       # pass 1: signatures, regions, function-pointer types
        if t[0] == 'import':
            s, _ = parse_sig(t, n, 'import')
            mod.imports.append(s)
        elif t[0] == 'static':
            if len(t) != 3 or not re.fullmatch(r'(0x[0-9a-fA-F]+|\d+)', t[2]) or not (0 < int(t[2], 0) <= 1 << 30):
                raise PError(f"line {n}: static needs: static NAME SIZE (1 byte to 1 GiB)")
            if mod.region(t[1]) is not None: raise PError(f"line {n}: duplicate region '{t[1]}'")
            mod.regions.append(Region('static', t[1], int(t[2], 0)))
        elif t[0] == 'mmio':
            if len(t) != 4 or not all(re.fullmatch(r'(0x[0-9a-fA-F]+|\d+)', x) for x in t[2:]) or not (0 < int(t[3], 0) <= 1 << 30):
                raise PError(f"line {n}: mmio needs: mmio NAME PHYSICAL_BASE SIZE")
            if mod.region(t[1]) is not None: raise PError(f"line {n}: duplicate region '{t[1]}'")
            mod.regions.append(Region('mmio', t[1], int(t[3], 0), int(t[2], 0)))
        elif t[0] == 'target':
            mod.target = t[1] if len(t) > 1 else None
        elif t[0] == 'sig':
            s, _ = parse_sig(t, n, 'import')
            if s.caps: raise PError(f"line {n}: a sig has no capabilities (they come from its member functions)")
            if mod.sig(s.name) is not None: raise PError(f"line {n}: duplicate sig '{s.name}'")
            mod.sigs.append(SigT(s.name, s.params, s.ret))
        elif len(t) == 5 and t[1] == '=' and t[2] == 'fnref':
            fnrefs.append((n, t[3], t[4]))
        elif t[0] == 'fn':
            s, names = parse_sig(t, n, 'fn')
            if mod.func(s.name) is not None:
                raise PError(f"line {n}: duplicate fn '{s.name}'")
            mod.funcs.append(s)
            pending.append(names)
    for n, sg, fname in fnrefs:                # function-pointer tables: members in order of first fnref
        si, fx = mod.sig(sg), mod.func(fname)
        if si is None: raise PError(f"line {n}: unknown sig '{sg}' (declare: sig NAME TYPES -> RET)")
        if fx is None: raise PError(f"line {n}: unknown fn '{fname}'")
        S, F = mod.sigs[si], mod.funcs[fx]
        if F.params != S.params or F.ret != S.ret:
            raise PError(f"line {n}: fn '{fname}' does not match sig '{sg}'")
        if fx not in S.members: S.members.append(fx)
    _fix_thread_caps(mod)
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
        if re.fullmatch(r'-?\d+(\.\d*)?([eE][-+]?\d+)?f32', tok):
            return ('i', struct.unpack('<I', struct.pack('<f', _to_f32(float(tok[:-3]))))[0])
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
        if k in ('import', 'static', 'mmio', 'sig', 'target') and cur is None:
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
        elif k in VECS and VECS[k][2] == 0:
            nb, hasx, _, _ = VECS[k]
            if len(t) != 1 + nb + hasx: raise PError(f"line {n}: {k} takes {nb} bufs" + (" and a value" if hasx else ""))
            b.append(('vec', k, None, tuple(bufslot(x, n) for x in t[1:1 + nb]), opnd(t[1 + nb], n) if hasx else None))
        elif k in ('astore',):
            if len(t) != 4: raise PError(f"line {n}: astore BUF INDEX VALUE")
            b.append(('atom', 'astore', None, bufslot(t[1], n), opnd(t[2], n), opnd(t[3], n), None))
        elif k in ('outb', 'outw', 'outl'):
            if len(t) != 3: raise PError(f"line {n}: {k} PORT VALUE")
            b.append(('io', k, None, opnd(t[1], n), opnd(t[2], n)))
        elif k == 'target':
            mod.target = t[1] if len(t) > 1 else None
        elif k in HWOPS and HWOPS[k][0] is None and k != 'x':
            b.append(_hw(t, 0, None, mod, sym, opnd, bufslot, n, target))
        elif len(t) >= 3 and t[1] == '=' and t[2] in HWOPS and HWOPS[t[2]][0] is not None:
            b.append(_hw(t, 2, t[0], mod, sym, opnd, bufslot, n, target))
        elif k in SYSOPS and len(t) == 1 and k != 'rdtsc':
            b.append(('sys', k, None))
        elif k == 'icall':
            b.append(_icall(t, 1, None, mod, sym, opnd, bufslot, n))
        elif k == 'syscall' or (len(t) >= 3 and t[1] == '=' and t[2] == 'syscall'):
            j = 1 if k == 'syscall' else 3
            args = t[j:]
            if not 1 <= len(args) <= 7: raise PError(f"line {n}: syscall NR [up to 6 args]")
            ops = [('b', sym[x][0]) if (x in sym and sym[x][1] == 'b') else opnd(x, n) for x in args]   # a buf passes (ptr, len)
            if ops[0][0] == 'b': raise PError(f"line {n}: the syscall number must be an integer")
            if sum(2 if o[0] == 'b' else 1 for o in ops[1:]) > 6: raise PError(f"line {n}: syscall takes at most 6 argument registers (a buf uses 2)")
            b.append(('scall', None if k == 'syscall' else target(t[0], 'i', n), ops))
        elif len(t) >= 3 and t[1] == '=' and t[2] in ('static', 'mmio'):
            if len(t) != 4: raise PError(f"line {n}: x = {t[2]} NAME")
            ri = mod.region(t[3])
            if ri is None or mod.regions[ri].kind != t[2]: raise PError(f"line {n}: unknown {t[2]} region '{t[3]}'")
            b.append(('region', target(t[0], 'b', n), ri))
        elif len(t) == 5 and t[1] == '=' and t[2] == 'fnref':
            si = mod.sig(t[3])
            b.append(('set', target(t[0], 'i', n), ('i', mod.sigs[si].members.index(mod.func(t[4])))))
        elif len(t) >= 3 and t[1] == '=' and t[2] == 'icall':
            b.append(_icall(t, 3, t[0], mod, sym, opnd, bufslot, n, target))
        elif len(t) >= 3 and t[1] == '=' and t[2] in ATOMS and t[2] != 'astore':
            op = t[2]; na = ATOM_ARGS[op]
            if len(t) != 5 + na: raise PError(f"line {n}: x = {op} BUF INDEX" + " VALUE" * (na == 1) + " EXPECTED NEW" * (na == 2))
            bs, ix = bufslot(t[3], n), opnd(t[4], n)
            a_ = opnd(t[5], n) if na >= 1 else None
            c_ = opnd(t[6], n) if na == 2 else None
            b.append(('atom', op, target(t[0], 'i', n), bs, ix, a_, c_))
        elif len(t) == 4 and t[1] == '=' and t[2] in ('inb', 'inw', 'inl'):
            b.append(('io', t[2], target(t[0], 'i', n), opnd(t[3], n), None))
        elif len(t) == 3 and t[1] == '=' and t[2] == 'rdtsc':
            b.append(('sys', 'rdtsc', target(t[0], 'i', n)))
        elif len(t) >= 3 and t[1] == '=' and t[2] in VECS and VECS[t[2]][2] == 1:
            nb, hasx, _, _ = VECS[t[2]]
            if len(t) != 3 + nb + hasx: raise PError(f"line {n}: x = {t[2]} takes {nb} bufs" + (" and a value" if hasx else ""))
            bs = tuple(bufslot(x, n) for x in t[3:3 + nb])
            x_ = opnd(t[3 + nb], n) if hasx else None
            b.append(('vec', t[2], target(t[0], 'i', n), bs, x_))
        elif k in ('static', 'mmio', 'sig'):
            raise PError(f"line {n}: {k} is a top-level declaration")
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


def _hw(t, i, dst, mod, sym, opnd, bufslot, n, target=None):
    op = t[i]
    rty, kinds = HWOPS[op]
    args = t[i + 1:]
    if len(args) != len(kinds):
        raise PError(f"line {n}: {op} takes {len(kinds)} operands")
    ops = []
    for a, kd in zip(args, kinds):
        if kd == 'sysreg':
            c = sysreg_code(a)
            if c is None: raise PError(f"line {n}: unknown system register '{a}' (a name from SYSREGS or sOP0_OP1_cN_cM_OP2)")
            ops.append(('i', c))
        elif kd == 'fn':
            fx = mod.func(a)
            if fx is None: raise PError(f"line {n}: unknown fn '{a}'")
            ops.append(('i', fx))
        elif kd == 'b':
            ops.append(('r', bufslot(a, n)))
        else:
            ops.append(opnd(a, n))
    ops += [None] * (2 - len(ops))
    d = target(dst, rty, n) if dst is not None else None
    return ('hw', op, d, ops[0], ops[1])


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


def _icall(t, i, dst, mod, sym, opnd, bufslot, n, target=None):
    si = mod.sig(t[i])
    if si is None:
        raise PError(f"line {n}: unknown sig '{t[i]}'")
    S = mod.sigs[si]
    h = opnd(t[i + 1], n)
    args = t[i + 2:]
    if len(args) != len(S.params):
        raise PError(f"line {n}: sig '{S.name}' takes {len(S.params)} args, got {len(args)}")
    ops = [('r', bufslot(a, n)) if ty == 'b' else opnd(a, n) for a, ty in zip(args, S.params)]
    d = None
    if dst is not None:
        if S.ret is None:
            raise PError(f"line {n}: sig '{S.name}' returns nothing")
        d = target(dst, 'i', n)
    return ('icall', si, d, h, ops)


TASK_FN = '__task'


def expand_threads(lines):
    """`t = spawn H ARG BUF` and `r = join T` (needs !thread). H is a handle of `sig task i64 buf -> i64`.
    Adds the task sig, the thread imports and the __task trampoline the runtime enters each new thread through."""
    if not any(len(t) >= 3 and t[1] == '=' and t[2] in ('spawn', 'join') for _, t in lines):
        return lines
    out, n0 = [], lines[0][0]
    if not any(t[0] == 'sig' and len(t) > 1 and t[1] == 'task' for _, t in lines):
        out.append((n0, ['sig', 'task', 'i64', 'buf', '->', 'i64']))
    out += [(n0, ['import', 'thread.spawn', 'i64', 'i64', 'buf', '->', 'i64', '!thread']),
            (n0, ['import', 'thread.join', 'i64', '->', 'i64', '!thread'])]
    for n, t in lines:
        if len(t) >= 3 and t[1] == '=' and t[2] == 'spawn':
            if len(t) != 6: raise PError(f"line {n}: t = spawn HANDLE ARG BUF")
            t = [t[0], '=', 'call', '@thread.spawn'] + t[3:]
        elif len(t) >= 3 and t[1] == '=' and t[2] == 'join':
            if len(t) != 4: raise PError(f"line {n}: r = join THREAD")
            t = [t[0], '=', 'call', '@thread.join', t[3]]
        out.append((n, t))
    out += [(n0, ['fn', TASK_FN, 'h:i64', 'a:i64', 's:buf', '->', 'i64']), (n0, ['r', '=', 'icall', 'task', 'h', 'a', 's']),
            (n0, ['ret', 'r']), (n0, ['endfn'])]
    return out


def _fix_thread_caps(mod):
    """the trampoline holds exactly the capabilities of the task table, and spawning needs them too (plus !thread)"""
    ti, si = mod.func(TASK_FN), mod.sig('task')
    if ti is None or si is None:
        return
    caps = mod.sig_caps(si)
    mod.funcs[ti].caps = tuple(sorted(set(caps)))
    sp = mod.imp('thread.spawn')
    if sp is not None:
        mod.imports[sp].caps = tuple(sorted(set(caps) | {'thread'}))


def _to_f32(x):
    import ctypes
    return ctypes.c_float(x).value


# ---------------------------------------------------------------- verifier
def verify(mod, grant=None):
    """Check types, definite assignment, scopes, capabilities and structure.
    Returns {fn_index: (max_slots, [defined-slot set per instruction])}."""
    info = {}
    try:
        for r in mod.regions:
            if r.kind not in ('static', 'mmio') or not (0 < r.size <= 1 << 30) or not (0 <= r.base < 1 << 64):
                raise PError(f"region {r.name}: bad kind or size")
        for S in mod.sigs:
            for m in S.members:
                F = mod.funcs[m]
                if F.params != S.params or F.ret != S.ret:
                    raise PError(f"sig {S.name}: member '{F.name}' has another type")
    except (IndexError, TypeError, AttributeError):
        raise PError("malformed region or sig table")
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
        if o[0] not in ('r', 'i'):
            err(i, "a buf operand is only allowed in syscall")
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
        elif k == 'region':
            _, d, ri = ins
            if not (0 <= ri < len(mod.regions)):
                err(i, "bad region")
            if mod.regions[ri].kind == 'mmio' and 'hw' not in f.caps:
                err(i, f"mmio region '{mod.regions[ri].name}' needs capability !hw")
            setdst(i, d, 'b')
        elif k == 'icall':
            _, si, d, h, args = ins
            S = mod.sigs[si]
            need_i(i, h)
            if len(args) != len(S.params):
                err(i, "wrong argument count")
            for o, ty in zip(args, S.params):
                need_b(i, o[1]) if ty == 'b' else need_i(i, o)
            sc = set(mod.sig_caps(si))
            if not sc <= set(f.caps):
                err(i, f"indirect call through '{S.name}' may reach functions needing {sorted(sc - set(f.caps))}")
            if d is not None:
                if S.ret is None:
                    err(i, "sig returns nothing")
                setdst(i, d, 'i')
        elif k == 'atom':
            _, op, d, bs, ix, a_, c_ = ins
            if op not in ATOMS:
                err(i, "bad atomic op")
            need_b(i, bs); need_i(i, ix)
            na = ATOM_ARGS[op]
            if (a_ is not None) != (na >= 1) or (c_ is not None) != (na == 2):
                err(i, "wrong atomic operands")
            if a_ is not None: need_i(i, a_)
            if c_ is not None: need_i(i, c_)
            if (d is None) != (op == 'astore'):
                err(i, "atomic result")
            setdst(i, d, 'i')
        elif k == 'io':
            _, op, d, port, v = ins
            if op not in IOS:
                err(i, "bad io op")
            if 'hw' not in f.caps:
                err(i, f"{op} needs capability !hw")
            need_i(i, port)
            if op.startswith('in'):
                if d is None or v is not None: err(i, "in needs a result")
                setdst(i, d, 'i')
            else:
                if d is not None or v is None: err(i, "out takes a value")
                need_i(i, v)
        elif k == 'sys':
            _, op, d = ins
            if op not in SYSOPS:
                err(i, "bad sys op")
            if op in SYS_HW and 'hw' not in f.caps:
                err(i, f"{op} needs capability !hw")
            if (d is None) != (op != 'rdtsc'):
                err(i, "sys result")
            setdst(i, d, 'i')
        elif k == 'hw':
            _, op, d, a_, b_ = ins
            if op not in HWOPS:
                err(i, "bad hw op")
            if 'hw' not in f.caps:
                err(i, f"{op} needs capability !hw")
            rty, hwk = HWOPS[op]
            for o, kd in zip((a_, b_), hwk):
                if kd == 'b': need_b(i, o[1])
                elif kd == 'i': need_i(i, o)
            if (d is None) != (rty is None):
                err(i, "hw result")
            if d is not None: setdst(i, d, rty)
        elif k == 'scall':
            _, d, args = ins
            if 'os' not in f.caps:
                err(i, "syscall needs capability !os")
            if not 1 <= len(args) or sum(2 if o[0] == 'b' else 1 for o in args[1:]) > 6 or args[0][0] == 'b':
                err(i, "syscall arity")
            for o in args:
                need_b(i, o[1]) if o[0] == 'b' else need_i(i, o)
            setdst(i, d, 'i')
        elif k == 'vec':
            _, op, d, bufs, x = ins
            if op not in VECS:
                err(i, "bad vector op")
            nb, hasx, hasr, _ = VECS[op]
            if len(bufs) != nb or (x is not None) != bool(hasx) or (d is not None) != bool(hasr):
                err(i, "wrong vector operands")
            for bs in bufs: need_b(i, bs)
            if x is not None: need_i(i, x)
            setdst(i, d, 'i')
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
OPC.update(region=0x0E, icall=0x0F, vec=0x78, scall=0x79)
ALU0, IF0, ASSERT0, LD0, ST0 = 0x10, 0x30, 0x40, 0x50, 0x54
ATOM0, IO0, SYS0, ALU2 = 0x60, 0x68, 0x70, 0x80
P7_KINDS = ('region', 'icall', 'atom', 'io', 'sys', 'vec', 'scall')


def is_p7(mod):
    return bool(mod.regions or mod.sigs) or any(i[0] in P7_KINDS or (i[0] == 'alu' and ALUS.index(i[1]) >= NALU1)
                                                 for f in mod.funcs for i in f.body)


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
    if o[0] == 'b':
        return bytes([0xFE, o[1]])
    if o[0] == 'r':
        return bytes([o[1]])
    v = o[1]
    if 0 <= v <= 0xDD:                   # one byte 0x20..0xFD; 0xFE marks a buf operand, 0xFF a varint
        return bytes([0x20 + v])
    return b'\xFF' + uvar(((v << 1) ^ (v >> 63)) & M64)


def dec_op(buf, p):
    b = buf[p]; p += 1
    if b < 0x20:
        return ('r', b), p
    if b == 0xFE:
        return ('b', buf[p]), p + 1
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
            ai = ALUS.index(ins[1])
            body += bytes([ALU0 + ai if ai < NALU1 else ALU2 + ai - NALU1, ins[2]]) + enc_op(ins[3]) + enc_op(ins[4])
        elif k == 'region':
            body += bytes([OPC['region'], ins[1]]) + uvar(ins[2])
        elif k == 'icall':
            _, si, d, h, args = ins
            body += bytes([OPC['icall']]) + uvar(si) + bytes([0xFF if d is None else d]) + enc_op(h) + bytes([len(args)])
            for o in args:
                body += enc_op(o)
        elif k == 'atom':
            _, op, d, bs, ix, a_, c_ = ins
            body += bytes([ATOM0 + ATOMS.index(op), 0xFF if d is None else d, bs]) + enc_op(ix)
            body += (enc_op(a_) if a_ is not None else b'') + (enc_op(c_) if c_ is not None else b'')
        elif k == 'io':
            _, op, d, port, v = ins
            body += bytes([IO0 + IOS.index(op), 0xFF if d is None else d]) + enc_op(port) + (enc_op(v) if v is not None else b'')
        elif k == 'hw':
            raise PError("bare-metal AArch64 forms (mrs, msr, phys, ...) have no portable encoding: build with --target aarch64-bare")
        elif k == 'sys':
            body += bytes([SYS0 + SYSOPS.index(ins[1]), 0xFF if ins[2] is None else ins[2]])
        elif k == 'vec':
            _, op, d, bufs, x = ins
            body += bytes([OPC['vec'], VECOPS.index(op), 0xFF if d is None else d, len(bufs)]) + bytes(bufs) + (enc_op(x) if x is not None else b'')
        elif k == 'scall':
            _, d, args = ins
            body += bytes([OPC['scall'], 0xFF if d is None else d, len(args)]) + b''.join(enc_op(o) for o in args)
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
    v2 = is_p7(mod)
    out = bytearray(b'PTH2' if v2 else b'PTH1')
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
    if v2:
        out += uvar(len(mod.regions))
        for r in mod.regions:
            out += bytes([0 if r.kind == 'static' else 1]) + uvar(len(r.name)) + r.name.encode() + uvar(r.size) + uvar(r.base)
        out += uvar(len(mod.sigs))
        for S in mod.sigs:
            out += uvar(len(S.name)) + S.name.encode() + bytes([len(S.params)]) + bytes(1 if t == 'b' else 0 for t in S.params)
            out += bytes([2 if S.ret is None else 1]) + uvar(len(S.members)) + b''.join(uvar(m) for m in S.members)
    return bytes(out)


def decode(buf):
    if buf[:4] not in (b'PTH1', b'PTH2'):
        raise PError("not a PTH1/PTH2 binary")
    v2 = buf[:4] == b'PTH2'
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
        inv = {v: k for k, v in OPC.items() if k not in ('region', 'icall', 'vec', 'scall')}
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
                elif ALU0 <= o < ALU0 + NALU1 or (v2 and ALU2 <= o < ALU2 + len(ALUS) - NALU1):
                    d = buf[p]; p += 1; a, p = dec_op(buf, p); c, p = dec_op(buf, p)
                    body.append(('alu', ALUS[o - ALU0] if o < ALU2 else ALUS[NALU1 + o - ALU2], d, a, c))
                elif v2 and o == OPC['region']:
                    d = buf[p]; p += 1; ri, p = rvar(buf, p); body.append(('region', d, ri))
                elif v2 and o == OPC['icall']:
                    si, p = rvar(buf, p); d = None if buf[p] == 0xFF else buf[p]; p += 1
                    h, p = dec_op(buf, p); na = buf[p]; p += 1; args = []
                    for _ in range(na):
                        a, p = dec_op(buf, p); args.append(a)
                    body.append(('icall', si, d, h, args))
                elif v2 and ATOM0 <= o < ATOM0 + len(ATOMS):
                    op = ATOMS[o - ATOM0]; d = None if buf[p] == 0xFF else buf[p]; bs = buf[p + 1]; p += 2
                    ix, p = dec_op(buf, p); a_ = c_ = None
                    if ATOM_ARGS[op] >= 1: a_, p = dec_op(buf, p)
                    if ATOM_ARGS[op] == 2: c_, p = dec_op(buf, p)
                    body.append(('atom', op, d, bs, ix, a_, c_))
                elif v2 and IO0 <= o < IO0 + len(IOS):
                    op = IOS[o - IO0]; d = None if buf[p] == 0xFF else buf[p]; p += 1
                    port, p = dec_op(buf, p); v = None
                    if op.startswith('out'): v, p = dec_op(buf, p)
                    body.append(('io', op, d, port, v))
                elif v2 and SYS0 <= o < SYS0 + len(SYSOPS):
                    body.append(('sys', SYSOPS[o - SYS0], None if buf[p] == 0xFF else buf[p])); p += 1
                elif v2 and o == OPC['vec']:
                    op = VECOPS[buf[p]]; d = None if buf[p + 1] == 0xFF else buf[p + 1]; nb = buf[p + 2]; p += 3
                    bufs = tuple(buf[p:p + nb]); p += nb; x = None
                    if VECS[op][1]: x, p = dec_op(buf, p)
                    body.append(('vec', op, d, bufs, x))
                elif v2 and o == OPC['scall']:
                    d = None if buf[p] == 0xFF else buf[p]; na = buf[p + 1]; p += 2; args = []
                    for _ in range(na):
                        a, p = dec_op(buf, p); args.append(a)
                    body.append(('scall', d, args))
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
        if v2:
            n, p = rvar(buf, p)
            for _ in range(n):
                kind = buf[p]; p += 1
                if kind > 1: raise PError("bad region kind")
                ln, p = rvar(buf, p); name = buf[p:p + ln].decode(); p += ln
                size, p = rvar(buf, p); base, p = rvar(buf, p)
                mod.regions.append(Region('static' if kind == 0 else 'mmio', name, size, base))
            n, p = rvar(buf, p)
            for _ in range(n):
                ln, p = rvar(buf, p); name = buf[p:p + ln].decode(); p += ln
                npar = buf[p]; p += 1
                params = ['b' if x else 'i' for x in buf[p:p + npar]]; p += npar
                ret = None if buf[p] == 2 else 'i'; p += 1
                S = SigT(name, params, ret)
                nm, p = rvar(buf, p)
                for _ in range(nm):
                    m, p = rvar(buf, p); S.members.append(m)
                mod.sigs.append(S)
        if p != len(buf):
            raise PError("trailing bytes after module")
    except (IndexError, UnicodeDecodeError):
        raise PError("truncated or corrupt binary")
    return mod


# ---------------------------------------------------------------- portable VM
class Buf:
    def __init__(self, mem, off=0, n=None):
        self.mem, self.off, self.n = mem, off, len(mem) - off if n is None else n


def run_vm(mod, name, args, host=None, fuel=10_000_000, depth_limit=200, hook=None):
    """Reference semantics. args: ints and Buf. host: {import name: python callable}."""
    host = dict(host or {})
    state = {'fuel': fuel}
    plans = {}
    if not hasattr(mod, 'vm_regions') or len(mod.vm_regions) != len(mod.regions):
        mk = host.get('__mmio__', lambda r: bytearray(r.size))
        mod.vm_regions = [bytearray(r.size) if r.kind == 'static' else mk(r) for r in mod.regions]
    threads = {}
    if 'thread.spawn' not in host:           # the VM runs a spawned task to completion at once: a valid serialisation
        def _spawn(h, a, b):
            tid = len(threads) + 1
            threads[tid] = call(mod.func(TASK_FN), [h, a, b], 1)
            return tid
        host['thread.spawn'] = _spawn
        host['thread.join'] = lambda tid: threads.pop(tid) if tid in threads else (_ for _ in ()).throw(PTrap("join of unknown thread"))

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
            elif k == 'region':
                R[ins[1]] = Buf(mod.vm_regions[ins[2]])
            elif k == 'icall':
                _, si, d, h, a = ins
                hv, S = val(h), mod.sigs[si]
                if hv >= len(S.members):
                    raise PTrap("bad function handle")
                argv = [R[o[1]] if (o[0] == 'r' and isinstance(R[o[1]], Buf)) else val(o) for o in a]
                r = call(S.members[hv], argv, depth + 1)
                if d is not None:
                    R[d] = (r or 0) & M64
            elif k == 'atom':
                _, op, d, bs, ix, a_, c_ = ins
                b, x = R[bs], val(ix)
                if x >= b.n // 8:
                    raise PTrap("out of bounds atomic")
                o = b.off + x * 8
                if o % 8:
                    raise PTrap("misaligned atomic")
                old_ = int.from_bytes(b.mem[o:o + 8], 'little')
                new_ = {'aload': old_, 'astore': val(a_) if a_ else 0, 'aadd': (old_ + (val(a_) if a_ else 0)) & M64,
                        'axchg': val(a_) if a_ else 0}.get(op)
                if op == 'acas':
                    new_ = val(c_) if old_ == val(a_) else old_
                if op == 'astore':
                    new_ = val(a_)
                b.mem[o:o + 8] = new_.to_bytes(8, 'little')
                if d is not None:
                    R[d] = old_
            elif k == 'io':
                _, op, d, port, v = ins
                f_io = host.get('__io__')
                if f_io is None:
                    raise PTrap("no port I/O on this host")
                r = f_io(op, val(port) & 0xFFFF, None if v is None else val(v))
                if d is not None:
                    R[d] = (r or 0) & {'inb': 0xFF, 'inw': 0xFFFF, 'inl': 0xFFFFFFFF}[op]
            elif k == 'sys':
                if ins[1] == 'rdtsc':
                    R[ins[2]] = host['__rdtsc__']() if '__rdtsc__' in host else state['fuel'] ^ M64
                elif ins[1] in ('cli', 'sti', 'hlt') and '__sys__' in host:
                    host['__sys__'](ins[1])
            elif k == 'scall':
                _, d, a = ins
                f_sc = host.get('__syscall__')
                if f_sc is None:
                    raise PTrap("no system calls on this host")
                r = f_sc(*[R[o[1]] if o[0] == 'b' else val(o) for o in a])
                if d is not None:
                    R[d] = (r or 0) & M64
            elif k == 'vec':
                _, op, d, bufs, x = ins
                r = vec_op(op, [R[bsl] for bsl in bufs], None if x is None else val(x))
                if d is not None:
                    R[d] = r
            pc = nxt
        return None

    return call(mod.func(name), list(args), 0)


def vec_op(op, bufs, x):
    """reference semantics of the bulk vector ops (shared by the VM and the tests)"""
    nb, hasx, hasr, w = VECS[op]
    if op == 'vsum8':
        b = bufs[0]; return sum(b.mem[b.off:b.off + b.n]) & M64
    if op == 'vfind8':
        b = bufs[0]; i = bytes(b.mem[b.off:b.off + b.n]).find(bytes([x & 0xFF])); return b.n if i < 0 else i
    if op == 'veq':
        a, b = bufs; return int(a.n == b.n and a.mem[a.off:a.off + a.n] == b.mem[b.off:b.off + b.n])
    d = bufs[0]
    if op == 'vfill8':
        d.mem[d.off:d.off + d.n] = bytes([x & 0xFF]) * d.n; return 0
    for s_ in bufs[1:]:
        if s_.n != d.n:
            raise PTrap("vector length mismatch")
        if s_.mem is d.mem and s_.off != d.off and s_.off < d.off + d.n and d.off < s_.off + s_.n:
            raise PTrap("vector operands partially overlap")
    if d.n % w:
        raise PTrap("vector length is not a multiple of the element size")
    if op == 'vcopy':
        a = bufs[1]; d.mem[d.off:d.off + d.n] = bytes(a.mem[a.off:a.off + a.n]); return 0
    a, b = bufs[1], bufs[2]
    A, B = bytes(a.mem[a.off:a.off + a.n]), bytes(b.mem[b.off:b.off + b.n])
    out = bytearray(d.n)
    m = (1 << (8 * w)) - 1
    for i in range(0, d.n, w):
        u, v = int.from_bytes(A[i:i + w], 'little'), int.from_bytes(B[i:i + w], 'little')
        r = {'vadd': u + v, 'vsub': u - v, 'vand': u & v, 'vor': u | v, 'vxor': u ^ v, 'vminu8': min(u, v), 'vmaxu8': max(u, v)}[op.rstrip('0123456789') if not op.startswith('vm') else op]
        out[i:i + w] = (r & m).to_bytes(w, 'little')
    d.mem[d.off:d.off + d.n] = out
    return 0


def _f32(x): return struct.unpack('<f', struct.pack('<I', x & 0xFFFFFFFF))[0]
def _b32(x):
    if x != x: return 0x7FC00000                   # canonical quiet NaN, f32
    return struct.unpack('<I', struct.pack('<f', _to_f32(x)))[0]


def _f32alu(op, a, b):
    if op == 'f32tof':
        x = _f32(a); return 0x7FF8000000000000 if x != x else _b(x)
    if op == 'ftof32':
        return _b32(_f(a))
    x, y = _f32(a), _f32(b)
    if op == 'f32add': return _b32(x + y)
    if op == 'f32sub': return _b32(x - y)
    if op == 'f32mul': return _b32(x * y)
    if op == 'f32div':
        if y == 0.0:
            if x != x or x == 0.0: return 0x7FC00000
            neg = (x < 0) != ((b >> 31) & 1 == 1)
            return 0xFF800000 if neg else 0x7F800000
        return _b32(x / y)
    if op == 'f32sqrt':
        import math
        return 0x7FC00000 if x < 0 or x != x else _b32(math.sqrt(x))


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
    if op in F32_OPS: return _f32alu(op, a, b)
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
