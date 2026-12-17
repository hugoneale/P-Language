"""P x86-64 backend (SysV). Input: verified module + verifier info. Output: raw machine code.

Conventions: a per-function register allocator (weights = uses x 10^loop depth) gives each slot a register or a frame
home; params keep their SysV registers; spilled slots are staged through r13/r14 per instruction. Params arrive in slots 0.. (SysV order), result in rax. Slots 0-7 are caller-saved (the caller
pushes the live ones it still needs), slots 8-9 and r13-r15 are callee-saved. rax and r15 are scratch. Every buf access and
slice is bounds-checked inline; every failure jumps to one ud2 per function.
"""
import struct
from pcore import PError, s64, MAXREG

RAX, RCX, RDX, RSP, R15 = 0, 1, 2, 4, 15
ARG = [7, 6, 2, 1, 8, 9]                               # rdi rsi rdx rcx r8 r9: where params arrive, args are passed
CALLER_SAVED = {7, 6, 2, 1, 8, 9, 10, 11}
CALLEE_SAVED = [3, 12, 13, 14]                         # rbx r12 r13 r14
STAGE = {100: 13, 101: 14}                             # r13, r14 stage spilled slots (10+) while an instruction runs
CC = dict(p=0xA, eq=0x4, ne=0x5, lt=0xC, ge=0xD, le=0xE, gt=0xF, ult=0x2, uge=0x3, ule=0x6, ugt=0x7)
INV = dict(eq='ne', ne='eq', lt='ge', ge='lt', gt='le', le='gt', ult='uge', uge='ult', ule='ugt', ugt='ule')
F32 = ('f32add', 'f32sub', 'f32mul', 'f32div', 'f32sqrt', 'ftof32', 'f32tof')
FOPS = ('fadd', 'fsub', 'fmul', 'fdiv', 'fsqrt', 'itof', 'ftoi', 'feq', 'flt', 'fle')
ALU_RR = dict(add=0x01, sub=0x29, and_=0x21, or_=0x09, xor=0x31)
ALU_EXT = dict(add=0, or_=1, and_=4, sub=5, xor=6, cmp=7)
i8 = lambda v: -128 <= v < 128
i32 = lambda v: -2**31 <= v < 2**31


def rex(w, r, x, b, force=False):
    v = 0x40 | (w << 3) | ((r >> 3) << 2) | ((x >> 3) << 1) | (b >> 3)
    return bytes([v]) if (v != 0x40 or force) else b''


def modrm(mod, reg, rm):
    return bytes([(mod << 6) | ((reg & 7) << 3) | (rm & 7)])


# ---------------------------------------------------------------- analyses (run on verified IR in the backend,
# never trusted from the binary): dead-save elimination and bounds-check elision.
def reads(ins, mod):
    k, r = ins[0], set()
    def o(x):
        if x is not None and x[0] == 'r':
            r.add(x[1])
    if k == 'set': o(ins[2])
    elif k == 'alu': o(ins[3]); o(ins[4])
    elif k == 'ld': r.update((ins[3], ins[3] + 1)); o(ins[4])
    elif k == 'st': r.update((ins[2], ins[2] + 1)); o(ins[3]); o(ins[4])
    elif k == 'len': r.update((ins[2], ins[2] + 1))
    elif k == 'slice': r.update((ins[2], ins[2] + 1)); o(ins[3]); o(ins[4])
    elif k in ('call', 'callh'):
        sig = (mod.funcs if k == 'call' else mod.imports)[ins[1]]
        for a, ty in zip(ins[3], sig.params):
            r.update((a[1], a[1] + 1) if ty == 'b' else ((a[1],) if a[0] == 'r' else ()))
    elif k in ('if', 'assert'): o(ins[2]); o(ins[3])
    elif k == 'ret' and ins[1] is not None: o(ins[1])
    elif k == 'icall':
        o(ins[3])
        S = mod.sigs[ins[1]] if getattr(mod, 'sigs', None) else None
        for j, a in enumerate(ins[4]):
            if a[0] == 'r':
                r.add(a[1])
                if S is None or S.params[j] == 'b': r.add(a[1] + 1)      # without the sig: conservative
    elif k == 'atom': r.update((ins[3], ins[3] + 1)); o(ins[4]); o(ins[5]); o(ins[6])
    elif k == 'io': o(ins[3]); o(ins[4])
    elif k == 'hw': o(ins[3]); o(ins[4])
    elif k == 'scall':
        for a in ins[2]:
            if a[0] == 'b': r.update((a[1], a[1] + 1))
            else: o(a)
    elif k == 'vec':
        for b in ins[3]: r.update((b, b + 1))
        o(ins[4])
    return r


WDST = {'set': 1, 'alu': 2, 'ld': 2, 'len': 1, 'call': 2, 'callh': 2, 'icall': 2, 'atom': 2, 'io': 2, 'sys': 2, 'scall': 1, 'vec': 2}


def writes(ins):
    k = ins[0]
    if k in WDST:
        d = ins[WDST[k]]
        return {d} if d is not None else set()
    if k in ('slice', 'region'):
        return {ins[1], ins[1] + 1}
    if k == 'hw':
        d = ins[2]
        return set() if d is None else ({d, d + 1} if ins[1] == 'phys' else {d})
    return set()


def block_ends(body):
    end, els, stack = {}, {}, []
    for i, ins in enumerate(body):
        if ins[0] in ('loop', 'if'):
            stack.append(i)
        elif ins[0] == 'else':
            els[stack[-1]] = i
        elif ins[0] == 'end':
            end[stack.pop()] = i
    return end, els


def analyse(mod, f):
    """Returns (saves, nochk): per-call slots that must be saved, and ld/st indexes whose check is provably redundant."""
    body = f.body
    end, els = block_ends(body)
    # enclosing loop range (outermost) per instruction, for liveness across back edges
    outer, depth, start = {}, 0, None
    for i, ins in enumerate(body):
        if ins[0] == 'loop':
            if depth == 0: start = i
            depth += 1
        if depth: outer[i] = start
        if ins[0] == 'end' and any(body[j][0] == 'loop' and end[j] == i for j in end):
            depth -= 1
    saves = {}
    for i, ins in enumerate(body):
        if ins[0] in ('call', 'callh', 'icall', 'scall', 'vec') or (ins[0] == 'hw' and ins[1] == 'semihost'):
            lo = outer.get(i, i + 1)
            lo_end = max([end[j] for j in end if j == outer.get(i, -1)] or [i])
            used = set()
            for j in range(i + 1, len(body)):
                used |= reads(body[j], mod)
            if i in outer:
                for j in range(outer[i], lo_end + 1):
                    used |= reads(body[j], mod)
            dw = writes(ins)
            saves[i] = used - dw
    # bounds-check elision. alias[n] = (buf, k) means n == len(buf) >> k. safe[(i, buf)] = k means i <u len(buf) >> k,
    # which covers any access whose element size is at most 8<<k bytes... i.e. element index i is in range for widths up to 1<<k... see need().
    nochk, alias, safe, stack = set(), {}, {}, []

    def kill(sl):
        for x in [x for x in alias if x == sl or alias[x][0] == sl]:
            del alias[x]
        for p in [p for p in safe if sl == p[0] or sl + 1 == p[1] or sl == p[1]]:
            del safe[p]

    def diverges(a, b):
        return b > a and body[b - 1][0] in ('break', 'cont', 'ret', 'trap')

    def learn(idx, nref):
        if idx[0] == 'r' and nref[0] == 'r' and nref[1] in alias:
            buf, k = alias[nref[1]]
            safe[(idx[1], buf)] = max(safe.get((idx[1], buf), -1), k)

    def need(bits):
        return {8: 0, 16: 1, 32: 2, 64: 3}[bits]

    for i, ins in enumerate(body):
        k = ins[0]
        if k == 'loop':
            for j in range(i, end[i] + 1):
                for w_ in writes(body[j]):
                    kill(w_)
            stack.append((dict(alias), dict(safe)))
        elif k == 'if':
            stack.append((dict(alias), dict(safe)))
            if ins[1] == 'ult':
                learn(ins[2], ins[3])
        elif k == 'else':
            alias.clear(); safe.clear()
            alias.update(stack[-1][0]); safe.update(stack[-1][1])
        elif k == 'end':
            alias.clear(); safe.clear()
            a0, s0 = stack.pop()
            alias.update(a0); safe.update(s0)
            j0 = [j for j in end if end[j] == i][0]
            for j in range(j0, i + 1):
                for w_ in writes(body[j]):
                    kill(w_)
            if body[j0][0] == 'if' and j0 not in els and diverges(j0, i) and body[j0][1] == 'uge':
                learn(body[j0][2], body[j0][3])
        else:
            if k == 'ld' and ins[4][0] == 'r' and safe.get((ins[4][1], ins[3]), -1) >= need(ins[1]) : nochk.add(i)
            if k == 'st' and ins[3][0] == 'r' and safe.get((ins[3][1], ins[2]), -1) >= need(ins[1]): nochk.add(i)
            new_alias = None
            if k == 'len':
                new_alias = (ins[1], (ins[2], 0))
            elif k == 'alu' and ins[3][0] == 'r' and ins[3][1] in alias and ins[4][0] == 'i':
                bf, k0 = alias[ins[3][1]]
                v = ins[4][1]
                if ins[1] == 'shr' and 0 <= v < 8:
                    new_alias = (ins[2], (bf, k0 + v))
                elif ins[1] == 'udiv' and v in (1, 2, 4, 8, 16, 32, 64, 128):
                    new_alias = (ins[2], (bf, k0 + v.bit_length() - 1))
            for w_ in writes(ins):
                kill(w_)
            if new_alias:
                alias[new_alias[0]] = new_alias[1]
    return saves, nochk


OPTS = dict(wbase=10, elide=True, pref='auto', wrap=True, split=True, fuse=True, rotate=False, align=False, b32=False)       # backend knobs; the self-tuner searches these per function


class FnGen:
    def __init__(self, mod, fi, info, host_addr, stack_limit, opts=None):
        self.opts = dict(OPTS, **(opts or {}))
        self.mod, self.f, self.fi = mod, mod.funcs[fi], fi
        self.maxs, self.live = info
        self.host_addr, self.stack_limit = host_addr, stack_limit
        self.c = bytearray()
        self.labels, self.fix, self.callfix = {}, [], []
        self.regfix, self.tabfix, self.rtfix, self.tlsfix = [], [], [], []
        self.n = 0
        self.r15 = False
        self.staged = False
        self.TRAP, self.EPI = self.lab(), self.lab()

    # -- plumbing
    def lab(self):
        self.n += 1
        return self.n

    def bind(self, l):
        self.labels[l] = len(self.c)

    def b32(self, n, start=None):
        """Intel's JCC erratum (Skylake and later): a branch, or a fused compare-and-branch, that crosses or ends on
        a 32-byte boundary is not cached and runs much slower. Pad with NOPs so it does not (the body starts on a
        32-byte boundary, see gen). start: where a fused compare begins, if NOPs must go in front of it."""
        if not self.opts.get("b32", False) or self.opts.get('aligned_stack'):
            return
        at = len(self.c) if start is None else start
        end = len(self.c) + n
        if at // 32 != (end - 1) // 32 or end % 32 == 0:
            pad = nops(-at % 32)
            self.c[at:at] = pad
            self.b32_used = True

    def jmp(self, l):
        self.b32(5)
        self.c += b'\xE9\0\0\0\0'; self.fix.append((len(self.c) - 4, l))

    def jcc(self, cc, l):
        fused = getattr(self, 'cmp_end', -1) == len(self.c)
        self.b32(6, self.cmp_at if fused else None)
        self.c += bytes([0x0F, 0x80 | CC[cc]]) + b'\0\0\0\0'; self.fix.append((len(self.c) - 4, l))

    def R(self, slot):
        return STAGE[slot] if slot >= 100 else self.home[slot]

    # -- spilled slots (10+) live in the frame at [rbp - 8*(slot-9)]
    def spill_ld(self, r, sl):
        self.c += rex(1, r, 0, 5) + b'\x8B' + modrm(1, r, 5) + struct.pack('<b', self.spill_disp[sl])

    def spill_st(self, sl, r):
        self.c += rex(1, r, 0, 5) + b'\x89' + modrm(1, r, 5) + struct.pack('<b', self.spill_disp[sl])

    def stage(self, ins):
        """Rewrite an instruction so every operand is in a register: spilled slots are loaded into r13/r14 first
        and a spilled destination is stored back afterwards. Returns (loads, ins, store)."""
        k = ins[0]
        rf = {'set': [2], 'alu': [3, 4], 'ld': [4], 'st': [3, 4], 'slice': [3, 4], 'if': [2, 3], 'assert': [2, 3], 'ret': [1],
              'atom': [4, 5, 6], 'io': [3, 4], 'vec': [4]}.get(k, [])
        df = WDST.get(k)
        ins, pseudo = list(ins), {}
        for f in rf:
            o = ins[f]
            if o is not None and o[0] == 'r' and o[1] in self.spill_disp:
                if o[1] not in pseudo:
                    pseudo[o[1]] = 100 + len(pseudo)
                ins[f] = ('r', pseudo[o[1]])
        post = None
        if df is not None and ins[df] is not None and ins[df] in self.spill_disp:
            sl = ins[df]
            p = pseudo.get(sl) or next((q for q in (100, 101) if q not in pseudo.values()), 100)
            ins[df] = p
            post = (sl, p)
        if pseudo or post:
            self.staged = True
        return [(p, sl) for sl, p in pseudo.items()], tuple(ins), post

    def par_move(self, moves):
        """moves: [(dst reg, ('r', reg) | ('i', v) | ('m', slot))]; resolves overlaps and cycles through rax."""
        pend = [(d, s) for d, s in moves if not (s[0] == 'r' and s[1] == d)]
        while pend:
            srcs = {s[1] for _, s in pend if s[0] == 'r'}
            for n, (d, s) in enumerate(pend):
                if d not in srcs:
                    if s[0] == 'r': self.mov_rr(d, s[1])
                    elif s[0] == 'i': self.mov_imm(d, s[1])
                    else: self.spill_ld(d, s[1])
                    pend.pop(n)
                    break
            else:
                d = pend[0][0]
                self.mov_rr(RAX, d)
                pend = [(dd, ('r', RAX) if (ss[0] == 'r' and ss[1] == d) else ss) for dd, ss in pend]

    # -- instruction helpers
    def mov_rr(self, d, s):
        if d != s:
            self.c += rex(1, s, 0, d) + b'\x89' + modrm(3, s, d)

    def mov_imm(self, r, v):
        v = s64(v)
        if v == 0:
            self.c += rex(0, r, 0, r) + b'\x31' + modrm(3, r, r)
        elif 0 < v < 2**32:
            self.c += rex(0, 0, 0, r) + bytes([0xB8 | (r & 7)]) + struct.pack('<I', v)
        elif i32(v):
            self.c += rex(1, 0, 0, r) + b'\xC7' + modrm(3, 0, r) + struct.pack('<i', v)
        else:
            self.c += rex(1, 0, 0, r) + bytes([0xB8 | (r & 7)]) + struct.pack('<q', v)

    def load(self, r, o):                      # operand -> specific register
        if o[0] == 'i':
            self.mov_imm(r, o[1])
        else:
            self.mov_rr(r, self.R(o[1]))

    def rop(self, o, scratch):                 # operand -> ('r', reg) | ('i', small int)
        if o[0] == 'r':
            return ('r', self.R(o[1]))
        if i32(s64(o[1])):
            return ('i', s64(o[1]))
        if scratch == R15:
            self.r15 = True
        self.mov_imm(scratch, o[1])
        return ('r', scratch)

    def ri(self, ext, d, v):                   # op r/m64, imm
        if i8(v):
            self.c += rex(1, 0, 0, d) + b'\x83' + modrm(3, ext, d) + struct.pack('<b', v)
        else:
            self.c += rex(1, 0, 0, d) + b'\x81' + modrm(3, ext, d) + struct.pack('<i', v)

    def push(self, r):
        self.c += rex(0, 0, 0, r) + bytes([0x50 | (r & 7)])

    def pop(self, r):
        self.c += rex(0, 0, 0, r) + bytes([0x58 | (r & 7)])

    def cmp(self, a, b):
        self.cmp_at = len(self.c)
        if a[0] == 'i':
            self.mov_imm(RAX, a[1]); ra = RAX
        else:
            ra = self.R(a[1])
        bb = self.rop(b, R15)
        self.cmp_at = len(self.c)                       # where the flag-setting instruction starts (fuses with jcc)
        if bb[0] == 'i':
            self.ri(7, ra, bb[1])
        else:
            self.c += rex(1, bb[1], 0, ra) + b'\x39' + modrm(3, bb[1], ra)
        self.cmp_end = len(self.c)

    # -- memory operand: [base + idx*w] (idx reg) or [base + imm]
    def mem(self, opc, reg, base, idx, w, pre=b'', force=False, w64=0):
        if idx[0] == 'r':
            x = self.R(idx[1])
            self.c += pre + rex(w64, reg, x, base, force) + opc + modrm(1, reg, 4)
            self.c += bytes([({1: 0, 2: 1, 4: 2, 8: 3}[w] << 6) | ((x & 7) << 3) | (base & 7), 0])
        else:
            disp = idx[1] * w
            self.c += pre + rex(w64, reg, 0, base, force) + opc
            mod = 0 if (disp == 0 and base & 7 != 5) else (1 if i8(disp) else 2)
            self.c += modrm(mod, reg, base & 7 if base & 7 != 4 else 4)
            if base & 7 == 4:
                self.c += b'\x24'
            if mod == 1:
                self.c += struct.pack('<b', disp)
            elif mod == 2:
                self.c += struct.pack('<i', disp)

    def bounds(self, bufslot, idx, w):
        """trap unless idx < len/w (unsigned)."""
        ln = self.R(bufslot + 1)
        k = {1: 0, 2: 1, 4: 2, 8: 3}[w]
        if idx[0] == 'i':
            need = (idx[1] + 1) * w
            if need < 2**31:
                self.ri(7, ln, need)                         # len >= (idx+1)*w, one compare
                self.jcc('ult', self.TRAP)
            else:
                self.mov_rr(RAX, ln)
                if k:
                    self.c += rex(1, 0, 0, RAX) + b'\xC1' + modrm(3, 5, RAX) + bytes([k])
                self.ri(7, RAX, idx[1])
                self.jcc('ule', self.TRAP)
        else:
            x = self.R(idx[1])
            if k == 0:
                self.c += rex(1, ln, 0, x) + b'\x39' + modrm(3, ln, x)          # cmp idx, len
            else:
                self.mov_rr(RAX, ln)
                self.c += rex(1, 0, 0, RAX) + b'\xC1' + modrm(3, 5, RAX) + bytes([k])
                self.c += rex(1, RAX, 0, x) + b'\x39' + modrm(3, RAX, x)        # cmp idx, rax
            self.jcc('uge', self.TRAP)

    # -- floating point: f64 values are i64 bit patterns; SSE2 scalar ops in xmm0/xmm1
    def movq_x(self, x, r):                              # movq xmmX, r64
        self.c += b'\x66' + rex(1, x, 0, r) + b'\x0F\x6E' + modrm(3, x, r)

    def falu(self, op, D, a, b):
        self.load(RAX, a)
        if op == 'itof':
            self.c += b'\xF2' + rex(1, 0, 0, RAX) + b'\x0F\x2A' + modrm(3, 0, RAX)   # cvtsi2sd xmm0, rax
            self.c += b'\x66' + rex(1, 0, 0, D) + b'\x0F\x7E' + modrm(3, 0, D)
            return
        self.movq_x(0, RAX)
        if op == 'fsqrt':
            self.c += b'\xF2\x0F\x51' + modrm(3, 0, 0)
        elif op == 'ftoi':
            self.c += b'\x66\x0F\x2E' + modrm(3, 0, 0)                            # ucomisd xmm0, xmm0 (NaN -> PF)
            self.jcc('p', self.TRAP)
            self.c += b'\xF2' + rex(1, RAX, 0, 0) + b'\x0F\x2C' + modrm(3, RAX, 0)   # cvttsd2si rax, xmm0
            self.mov_imm(R15, -2**63)
            self.c += rex(1, R15, 0, RAX) + b'\x39' + modrm(3, R15, RAX)            # cmp rax, r15
            self.jcc('eq', self.TRAP)
            self.mov_rr(D, RAX); return
        else:
            self.load(RAX, b); self.movq_x(1, RAX)
            if op in ('fadd', 'fsub', 'fmul', 'fdiv'):
                self.c += b'\xF2\x0F' + bytes([{'fadd': 0x58, 'fsub': 0x5C, 'fmul': 0x59, 'fdiv': 0x5E}[op]]) + modrm(3, 0, 1)
            else:
                if op == 'feq':
                    self.c += b'\x66\x0F\x2E' + modrm(3, 0, 1)                    # ucomisd xmm0, xmm1
                    self.c += b'\xB8\0\0\0\0' + b'\x0F\x94\xC0'                  # mov eax,0 ; sete al
                    self.c += b'\x41\xBF\0\0\0\0'                              # mov r15d, 0 (keeps flags)
                    self.c += b'\x41\x0F\x9B\xC7'                                  # setnp r15b
                    self.c += b'\x44\x21\xF8'                                      # and eax, r15d
                else:                                                                # b > a  /  b >= a, unordered -> false
                    self.c += b'\x66\x0F\x2E' + modrm(3, 1, 0)                    # ucomisd xmm1, xmm0
                    self.c += b'\xB8\0\0\0\0' + (b'\x0F\x97\xC0' if op == 'flt' else b'\x0F\x93\xC0')  # seta / setae al
                self.mov_rr(D, RAX); return
        if op in ('fadd', 'fsub', 'fmul', 'fdiv', 'fsqrt'):                          # canonical NaN: same bits on every architecture
            self.c += b'\x66\x0F\x2E' + modrm(3, 0, 0) + b'\x7B\x0F'                 # ucomisd xmm0,xmm0 ; jnp +15
            self.c += rex(1, 0, 0, RAX) + b'\xB8' + struct.pack('<Q', 0x7FF8000000000000)
            self.c += b'\x66' + rex(1, 0, 0, RAX) + b'\x0F\x6E' + modrm(3, 0, RAX)
        self.c += b'\x66' + rex(1, 0, 0, D) + b'\x0F\x7E' + modrm(3, 0, D)         # movq D, xmm0

    def f32alu(self, op, D, a, b):
        self.load(RAX, a)
        if op == 'ftof32':
            self.c += b'\x66\x48\x0F\x6E\xC0' + b'\xF2\x0F\x5A\xC0'             # movq xmm0,rax ; cvtsd2ss xmm0,xmm0
        else:
            self.c += b'\x66\x0F\x6E\xC0'                                         # movd xmm0, eax
        if op == 'f32tof':
            self.c += b'\xF3\x0F\x5A\xC0'                                         # cvtss2sd xmm0, xmm0
            self.c += b'\x66\x0F\x2E\xC0\x7B\x0F'                                 # ucomisd ; jnp +15
            self.c += b'\x48\xB8' + struct.pack('<Q', 0x7FF8000000000000) + b'\x66\x48\x0F\x6E\xC0'
            self.c += b'\x66' + rex(1, 0, 0, D) + b'\x0F\x7E' + modrm(3, 0, D)     # movq D, xmm0
            return
        if op == 'f32sqrt':
            self.c += b'\xF3\x0F\x51\xC0'
        elif op != 'ftof32':
            self.load(RAX, b)
            self.c += b'\x66\x0F\x6E\xC8'                                         # movd xmm1, eax
            self.c += b'\xF3\x0F' + bytes([{'f32add': 0x58, 'f32sub': 0x5C, 'f32mul': 0x59, 'f32div': 0x5E}[op]]) + b'\xC1'
        self.c += b'\x0F\x2E\xC0\x7B\x09' + b'\xB8\x00\x00\xC0\x7F' + b'\x66\x0F\x6E\xC0'   # canonical f32 NaN
        self.c += b'\x66' + rex(0, 0, 0, D) + b'\x0F\x7E' + modrm(3, 0, D)         # movd D, xmm0 (zero-extends)

    # -- instructions
    def alu(self, op, d, a, b):
        D = self.R(d)
        key = {'and': 'and_', 'or': 'or_'}.get(op, op)
        if op in ('div', 'rem', 'udiv', 'urem'):
            return self.divop(op, D, a, b)
        ROT = {'shl': (4, 1, 63), 'shr': (5, 1, 63), 'sar': (7, 1, 63), 'rotl': (0, 1, 63), 'rotr': (1, 1, 63),
               'rotl32': (0, 0, 31), 'rotr32': (1, 0, 31)}
        if op in ROT:
            ext, w, mask = ROT[op]
            if b[0] == 'i':
                self.load(D, a)
                self.c += rex(w, 0, 0, D) + b'\xC1' + modrm(3, ext, D) + bytes([b[1] & mask])
            else:
                self.load(RAX, a)
                self.push(RCX); self.mov_rr(RCX, self.R(b[1]))
                self.c += rex(w, 0, 0, RAX) + b'\xD3' + modrm(3, ext, RAX)
                self.pop(RCX); self.mov_rr(D, RAX)
            return
        if op in FOPS:
            return self.falu(op, D, a, b)
        if op in F32:
            return self.f32alu(op, D, a, b)
        if op in ('bswap32', 'bswap64'):
            self.load(D, a)
            self.c += rex(1 if op == 'bswap64' else 0, 0, 0, D) + b'\x0F' + bytes([0xC8 | (D & 7)])
            return
        if op == 'popcnt':
            if a[0] == 'i':
                self.mov_imm(RAX, a[1]); ra = RAX
            else:
                ra = self.R(a[1])
            self.c += b'\xF3' + rex(1, D, 0, ra) + b'\x0F\xB8' + modrm(3, D, ra)
            return
        if op == 'and' and b[0] == 'i' and b[1] == 0xFFFFFFFF:        # x & 0xffffffff is a 32-bit mov
            if a[0] == 'i':
                self.mov_imm(D, a[1] & 0xFFFFFFFF)
            else:
                ra = self.R(a[1]); self.c += rex(0, ra, 0, D) + b'\x89' + modrm(3, ra, D)
            return
        comm = op != 'sub'
        bb = self.rop(b, R15)
        if bb[0] == 'r' and bb[1] == D and not (a[0] == 'r' and self.R(a[1]) == D):
            if comm:                                   # d = d op a
                a, bb = b, self.rop(a, R15)
            else:                                      # sub with d == b: go through rax
                self.load(RAX, a)
                self.c += rex(1, D, 0, RAX) + b'\x29' + modrm(3, D, RAX)
                self.mov_rr(D, RAX)
                return
        self.load(D, a)
        if op == 'mul':
            if bb[0] == 'r':
                self.c += rex(1, D, 0, bb[1]) + b'\x0F\xAF' + modrm(3, D, bb[1])
            elif i8(bb[1]):
                self.c += rex(1, D, 0, D) + b'\x6B' + modrm(3, D, D) + struct.pack('<b', bb[1])
            else:
                self.c += rex(1, D, 0, D) + b'\x69' + modrm(3, D, D) + struct.pack('<i', bb[1])
        elif bb[0] == 'r':
            self.c += rex(1, bb[1], 0, D) + bytes([ALU_RR[key]]) + modrm(3, bb[1], D)
        else:
            self.ri(ALU_EXT[key], D, bb[1])

    def divop(self, op, D, a, b):
        self.r15 = True
        signed = op in ('div', 'rem')
        self.push(RDX)
        self.load(R15, b)
        self.c += b'\x4D\x85\xFF'                      # test r15, r15
        self.jcc('eq', self.TRAP)
        self.load(RAX, a)
        if signed:
            gen, done = self.lab(), self.lab()
            self.c += b'\x49\x83\xFF\xFF'              # cmp r15, -1
            self.jcc('ne', gen)
            if op == 'div':
                self.c += b'\x48\xF7\xD8'              # neg rax
            else:
                self.c += b'\x31\xC0'                  # xor eax, eax
            self.jmp(done)
            self.bind(gen)
            self.c += b'\x48\x99\x49\xF7\xFF'          # cqo ; idiv r15
        else:
            self.c += b'\x31\xD2\x49\xF7\xF7'          # xor edx,edx ; div r15
        if op in ('rem', 'urem'):
            self.c += b'\x48\x89\xD0'                  # mov rax, rdx
        if signed:
            self.bind(done)
        self.pop(RDX)
        self.mov_rr(D, RAX)

    def call(self, ins, k, idx):
        _, ti, d, args = ins
        saved = sorted(s for s in self.live[idx] if s in self.home and self.home[s] in CALLER_SAVED and s in self.saves[idx])
        for s in saved:
            self.push(self.R(s))
        sig = (self.mod.funcs if k == 'call' else self.mod.imports)[ti]
        flat = []
        for o, ty in zip(args, sig.params):
            if ty == 'b':
                flat += [('r', self.R(o[1])), ('r', self.R(o[1] + 1))]
            elif o[0] == 'i':
                flat.append(('i', o[1]))
            elif o[1] in self.spill_disp:
                flat.append(('m', o[1]))
            else:
                flat.append(('r', self.R(o[1])))
        self.par_move([(ARG[j], src) for j, src in enumerate(flat)])
        if k == 'call':
            self.b32(5)
            self.c += b'\xE8\0\0\0\0'
            self.callfix.append((len(self.c) - 4, ti))
        else:
            name = self.mod.imports[ti].name
            if name not in self.host_addr:
                raise PError(f"no host function bound for import '{name}'")
            self.r15 = True
            self.mov_imm(R15, self.host_addr[name])
            self.c += b'\x48\x89\xE0\x48\x83\xE4\xF0\x50\x50'    # mov rax,rsp; and rsp,-16; push rax; push rax
            self.c += b'\x41\xFF\xD7'                            # call r15
            self.c += b'\x48\x8B\x24\x24'                        # mov rsp,[rsp]
        for s in reversed(saved):
            self.pop(self.R(s))
        if d is not None:
            self.mov_rr(self.R(d), RAX)

    # ---------------------------------------------------------------- P7: regions, indirect calls, atomics, I/O, vectors
    def movabs(self, r, v=0):
        self.c += rex(1, 0, 0, r) + bytes([0xB8 | (r & 7)]) + struct.pack('<Q', v & (2**64 - 1))
        return len(self.c) - 8

    def region(self, ins):
        _, d, ri = ins
        at = self.movabs(self.R(d))                       # base address, patched by the loader
        self.regfix.append((at, ri))
        self.mov_imm(self.R(d + 1), self.mod.regions[ri].size)

    def save_live(self, idx):
        saved = sorted(s for s in self.live[idx] if s in self.home and self.home[s] in CALLER_SAVED and s in self.saves[idx])
        for s_ in saved:
            self.push(self.R(s_))
        return saved

    def restore_live(self, saved):
        for s_ in reversed(saved):
            self.pop(self.R(s_))

    def flat_args(self, args, params):
        flat = []
        for o, ty in zip(args, params):
            if ty == 'b':
                flat += [('r', self.R(o[1])), ('r', self.R(o[1] + 1))]
            elif o[0] == 'i':
                flat.append(('i', o[1]))
            elif o[1] in self.spill_disp:
                flat.append(('m', o[1]))
            else:
                flat.append(('r', self.R(o[1])))
        return flat

    def icall(self, ins, idx):
        _, si, d, h, args = ins
        self.r15 = True
        if h[0] == 'i': self.mov_imm(R15, h[1])
        elif h[1] in self.spill_disp: self.spill_ld(R15, h[1])
        else: self.mov_rr(R15, self.R(h[1]))
        n = len(self.mod.sigs[si].members)
        self.c += b'\x49\x81\xFF' + struct.pack('<i', n)        # cmp r15, n
        self.jcc('uge', self.TRAP)
        self.c += b'\x48\x8D\x05\0\0\0\0'                    # lea rax, [rip + table]
        self.tabfix.append((len(self.c) - 4, si))
        self.c += b'\x4E\x63\x3C\xB8'                          # movsxd r15, [rax + r15*4]
        self.c += b'\x49\x01\xC7'                              # add r15, rax
        saved = self.save_live(idx)
        self.par_move([(ARG[j], src) for j, src in enumerate(self.flat_args(args, self.mod.sigs[si].params))])
        self.c += b'\x41\xFF\xD7'                              # call r15
        self.restore_live(saved)
        if d is not None:
            self.mov_rr(self.R(d), RAX)

    def addr8(self, bs, ix):
        """rax = &buf[ix] (8-byte elements), bounds- and alignment-checked"""
        self.bounds(bs, ix, 8)
        self.mem(b'\x8D', RAX, self.R(bs), ix, 8, w64=1)       # lea rax, [base + ix*8]
        self.c += b'\xA8\x07'                                  # test al, 7
        self.jcc('ne', self.TRAP)

    def atom(self, ins):
        _, op, d, bs, ix, a_, c_ = ins
        self.r15 = True
        self.addr8(bs, ix)
        if op == 'aload':
            D = self.R(d); self.c += rex(1, D, 0, 0) + b'\x8B' + modrm(0, D, 0)          # mov D, [rax]
        elif op in ('astore', 'axchg', 'aadd'):
            self.load(R15, a_)
            if op == 'aadd':
                self.c += b'\xF0\x4C\x0F\xC1\x38'                                     # lock xadd [rax], r15
            else:
                self.c += b'\x4C\x87\x38'                                             # xchg [rax], r15 (implicitly locked)
            if d is not None:
                self.mov_rr(self.R(d), R15)
        elif op == 'acas':
            self.mov_rr(R15, RAX)
            self.load(RAX, a_)
            self.push(RCX)
            if c_[0] == 'r' and self.R(c_[1]) == RCX:
                pass
            else:
                self.load(RCX, c_)
            self.c += b'\xF0\x49\x0F\xB1\x0F'                                         # lock cmpxchg [r15], rcx
            self.pop(RCX)
            self.mov_rr(self.R(d), RAX)

    def io(self, ins):
        _, op, d, port, v = ins
        self.push(RDX)
        if op.startswith('out'):
            self.load(RAX, v)
            self.load(RDX, port)
            self.c += {'outb': b'\xEE', 'outw': b'\x66\xEF', 'outl': b'\xEF'}[op]
            self.pop(RDX)
        else:
            self.load(RDX, port)
            self.c += {'inb': b'\xEC\x0F\xB6\xC0', 'inw': b'\x66\xED\x0F\xB7\xC0', 'inl': b'\xED'}[op]
            self.pop(RDX)
            self.mov_rr(self.R(d), RAX)

    def sysop(self, ins):
        _, op, d = ins
        if op == 'rdtsc':
            self.push(RDX)
            self.c += b'\x0F\x31\x48\xC1\xE2\x20\x48\x09\xD0'    # rdtsc ; shl rdx,32 ; or rax,rdx
            self.pop(RDX)
            self.mov_rr(self.R(d), RAX)
        else:
            self.c += {'pause': b'\xF3\x90', 'fence': b'\x0F\xAE\xF0', 'cli': b'\xFA', 'sti': b'\xFB', 'hlt': b'\xF4'}[op]

    def scall(self, ins, idx):
        _, d, args = ins
        self.r15 = True
        nr = args[0]
        if nr[0] == 'i': self.mov_imm(R15, nr[1])
        elif nr[1] in self.spill_disp: self.spill_ld(R15, nr[1])
        else: self.mov_rr(R15, self.R(nr[1]))
        saved = self.save_live(idx)
        regs = [7, 6, 2, 10, 8, 9]
        flat = []
        for o in args[1:]:
            flat += [('r', self.R(o[1])), ('r', self.R(o[1] + 1))] if o[0] == 'b' else self.flat_args([o], ['i'])
        self.par_move([(regs[j], src) for j, src in enumerate(flat)])
        self.mov_rr(RAX, R15)
        self.c += b'\x0F\x05'                                       # syscall
        self.restore_live(saved)
        if d is not None:
            self.mov_rr(self.R(d), RAX)

    def vec(self, ins, idx):
        _, op, d, bufs, x = ins
        saved = self.save_live(idx)
        flat = []
        for b_ in bufs:
            flat += [('r', self.R(b_)), ('r', self.R(b_ + 1))]
        if x is not None:
            flat += self.flat_args([x], ['i'])
        self.par_move([(ARG[j], src) for j, src in enumerate(flat)])
        self.c += b'\xE8\0\0\0\0'
        self.rtfix.append((len(self.c) - 4, op))
        self.restore_live(saved)
        if d is not None:
            self.mov_rr(self.R(d), RAX)
        else:
            self.c += b'\x48\x85\xC0'                              # test rax, rax: nonzero = the helper refused (trap)
            self.jcc('ne', self.TRAP)

    def allocate(self):
        f, body = self.f, self.f.body
        nparam = sum(2 if t == 'b' else 1 for t in f.params)
        bufslots, weight, depth, kinds = set(), {}, 0, []
        for t_, sl in zip(f.params, [sum(2 if u == 'b' else 1 for u in f.params[:i]) for i in range(len(f.params))]):
            if t_ == 'b': bufslots.update((sl, sl + 1))
        for ins in body:
            k = ins[0]
            if k in ('loop', 'if'): kinds.append(k); depth += (k == 'loop')
            elif k == 'end': depth -= (kinds.pop() == 'loop')
            wgt = self.opts['wbase'] ** min(depth, 4)
            if k in ('ld', 'st', 'len', 'slice'):
                b = ins[3] if k == 'ld' else ins[2]
                bufslots.update((b, b + 1))
                if k == 'slice': bufslots.update((ins[1], ins[1] + 1))
            if k in ('call', 'callh'):
                sg = (self.mod.funcs if k == 'call' else self.mod.imports)[ins[1]]
                for o, t_ in zip(ins[3], sg.params):
                    if t_ == 'b': bufslots.update((o[1], o[1] + 1))
            if k == 'icall':
                for o, t_ in zip(ins[4], self.mod.sigs[ins[1]].params):
                    if t_ == 'b': bufslots.update((o[1], o[1] + 1))
            if k == 'region': bufslots.update((ins[1], ins[1] + 1))
            if k == 'scall':
                for a_ in ins[2]:
                    if a_[0] == 'b': bufslots.update((a_[1], a_[1] + 1))
            if k == 'atom': bufslots.update((ins[3], ins[3] + 1))
            if k == 'vec':
                for b_ in ins[3]: bufslots.update((b_, b_ + 1))
            for sl in reads(ins, self.mod) | writes(ins):
                weight[sl] = weight.get(sl, 0) + wgt
        slots = set(weight) | set(range(nparam))
        many = max(slots, default=-1) + 1 > 12
        full, reduced = [7, 6, 2, 1, 8, 9, 10, 11, 3, 12, 13, 14], [7, 6, 2, 1, 8, 9, 10, 11, 3, 12]
        # with more than 12 slots, r13/r14 are kept back to stage spilled values; but once registers are shared
        # the slots may all fit, so try the whole register file first and keep r13/r14 back only if something spills
        pools = ([full, reduced] if self.opts.get('share', True) else [reduced]) if many else [full]
        for pool in pools:
            self.home = {i: ARG[i] for i in range(nparam)}
            has_call = any(i[0] in ('call', 'callh', 'icall', 'scall', 'vec') for i in body)
            free = [r for r in pool if r not in self.home.values()]
            pref = self.opts['pref']
            callee_first = (pref == 'callee') or (pref == 'auto' and has_call)
            order = (lambda r: r in CALLER_SAVED) if callee_first else (lambda r: r not in CALLER_SAVED)
            free.sort(key=order)                                  # with calls prefer callee-saved regs, without prefer caller-saved
            rest = sorted((sl for sl in slots if sl >= nparam), key=lambda sl: (sl not in bufslots, -weight.get(sl, 0), sl))
            self.spill_disp = {}
            crossing = set()
            inloop, d_ = set(), 0
            for j, ins in enumerate(body):
                if ins[0] == 'loop': d_ += 1
                if d_: inloop.add(j)
                if ins[0] == 'end' and d_ and any(b[0] == 'loop' for b in body[:0]): pass
            lp = []
            for j, ins in enumerate(body):                        # which instructions sit inside a loop
                if ins[0] in ('loop', 'if'): lp.append(ins[0])
                elif ins[0] == 'end': lp.pop()
                if 'loop' in lp: inloop.add(j)
                else: inloop.discard(j)
            for i_, sv in self.saves.items():
                if i_ in inloop:
                    crossing |= sv; continue
                killed, depth, live = set(), 0, set()             # straight scan: read before written => live across the call
                for ins in body[i_ + 1:]:
                    live |= (reads(ins, self.mod) - killed)
                    if ins[0] in ('if', 'loop'): depth += 1
                    elif ins[0] == 'end': depth -= 1
                    if depth < 0: depth = 0
                    if depth == 0 and ins[0] not in ('else', 'end'):
                        killed |= writes(ins)
                    if ins[0] in ('ret', 'trap') and depth == 0: break
                crossing |= (live & sv)
            split = self.opts.get('split', False) and pref == 'auto'
            iv = self.intervals(rest, bufslots) if self.opts.get('share', True) else {}
            shared = {}                                           # register -> intervals of the slots that live in it
            for sl in rest:
                if sl in iv:                                      # a register whose values are all dead wherever this
                    mine = iv[sl]                                 # one is live can hold it too
                    reg = next((r for r, used in shared.items() if not (used & mine)
                                and (not split or (r not in CALLER_SAVED) == (sl in crossing))), None)
                    if reg is not None:
                        shared[reg] = shared[reg] | mine; self.home[sl] = reg; continue
                if free and split:
                    # a value live across a call wants a callee-saved register; one that is not wants a caller-saved one,
                    # so it costs no push/pop in the prologue (this is what makes short recursive functions cheap)
                    want_callee = sl in crossing
                    pick = next((r for r in free if (r not in CALLER_SAVED) == want_callee), free[0])
                    free.remove(pick)
                    self.home[sl] = pick
                elif free:
                    self.home[sl] = free.pop(0)
                elif sl in bufslots:
                    raise PError(f"fn {f.name}: too many live bufs for the register file")
                else:
                    self.spill_disp[sl] = -8 * (len(self.spill_disp) + 1)
                if sl in iv and sl in self.home:
                    shared[self.home[sl]] = iv[sl]
            if not self.spill_disp:
                break

    def intervals(self, slots, bufslots):
        """Where each integer slot is live, as a set of instruction indexes, from a backward liveness pass over
        the control-flow graph of the structured body (loops, if/else, break, cont, ret). A slot occupies an
        instruction if it is live into it or written by it, so a value born where another dies never shares
        its register. Two slots whose sets are disjoint are never live at the same time and can share."""
        body = self.f.body
        end, els = block_ends(body)
        opener = {e: s_ for s_, e in end.items()}
        else_of = {e: s_ for s_, e in els.items()}
        loop_of, stack = {}, []
        for j, ins in enumerate(body):
            if ins[0] == 'loop': stack.append(j)
            loop_of[j] = stack[-1] if stack else None
            if ins[0] == 'end' and body[opener[j]][0] == 'loop': stack.pop()
        n = len(body)
        succ = []
        for j, ins in enumerate(body):
            k = ins[0]
            if k == 'if':
                succ.append([j + 1, els[j] + 1 if j in els else end[j]])
            elif k == 'else':
                succ.append([end[else_of[j]]])
            elif k == 'end':
                succ.append([opener[j]] if body[opener[j]][0] == 'loop' else [j + 1])
            elif k == 'break':
                succ.append([end[loop_of[j]] + 1])
            elif k == 'cont':
                succ.append([loop_of[j]])
            elif k in ('ret', 'trap'):
                succ.append([])
            else:
                succ.append([j + 1])
        succ = [[t for t in ss if t < n] for ss in succ]
        rd = [reads(ins, self.mod) for ins in body]
        wr = [writes(ins) for ins in body]
        live = [set() for _ in range(n)]
        changed = True
        while changed:
            changed = False
            for j in range(n - 1, -1, -1):
                out = set()
                for t in succ[j]: out |= live[t]
                new = rd[j] | (out - wr[j])
                if new != live[j]:
                    live[j] = new; changed = True
        want = {sl for sl in slots if sl not in bufslots}
        occ = {sl: set() for sl in want}
        for j in range(n):
            for sl in (live[j] | wr[j]) & want:
                occ[sl].add(j)
        return {sl: frozenset(v) for sl, v in occ.items() if v}

    def early_exit(self):
        """Shrink-wrapping: a function that starts with `if cc a b / ret x / end` on its integer parameters
        tests that before saving registers or checking the stack, so the early return (often half of all
        calls, as in recursion) costs a compare, a branch and ret. The path makes no call and touches no
        callee-saved register, so the stack check and the saves are not needed on it."""
        body, f = self.f.body, self.f
        if not self.opts.get('wrap', True) or len(body) < 4:
            return b''
        if not (body[0][0] == 'if' and body[1][0] == 'ret' and body[2][0] == 'end'):
            return b''
        ints, sl = set(), 0
        for t in f.params:
            if t == 'i':
                ints.add(sl)
            sl += 2 if t == 'b' else 1
        def okop(o, small):
            if o is None: return True
            if o[0] == 'r': return o[1] in ints
            return o[0] == 'i' and (not small or i32(s64(o[1])))
        _, cc, a, b = body[0]
        if not (okop(a, False) and okop(b, True) and okop(body[1][1], False)):
            return b''
        saved, self.c = self.c, bytearray()
        self.cmp(a, b)
        tail = bytearray()
        self.c, cmpb = tail, self.c
        if body[1][1] is not None:
            self.load(RAX, body[1][1])
        tail += b'\xC3'
        self.c = saved
        return bytes(cmpb) + bytes([0x0F, 0x80 | CC[INV[cc]]]) + struct.pack('<i', len(tail)) + bytes(tail)

    def gen(self):
        f, body = self.f, self.f.body
        self.saves, self.nochk = analyse(self.mod, f)
        if not self.opts['elide']:
            self.nochk = set()
        self.allocate()
        blocks, has_call = [], any(i[0] in ('call', 'icall') for i in body)
        cache = {}                                          # staging reg -> spilled slot it currently mirrors
        fast = self.early_exit()
        fused = set()                                       # `if / break|cont / end` emitted as one conditional jump
        for i, ins in enumerate(body):
            if fast and i < 3 or i in fused:
                continue
            if ins[0] in ('loop', 'else', 'end'):
                cache.clear()
            pre, ins, post = self.stage(ins)
            for p, sl in pre:
                if cache.get(p) != sl:
                    self.spill_ld(self.R(p), sl)
                    cache[p] = sl
            k = ins[0]
            if k == 'set':
                self.load(self.R(ins[1]), ins[2])
            elif k == 'alu':
                self.alu(ins[1], ins[2], ins[3], ins[4])
            elif k == 'ld':
                _, w, d, bs, ix = ins
                if i not in self.nochk:
                    self.bounds(bs, ix, w // 8)
                D, B = self.R(d), self.R(bs)
                opc = {8: b'\x0F\xB6', 16: b'\x0F\xB7', 32: b'\x8B', 64: b'\x8B'}[w]
                self.mem(opc, D, B, ix, w // 8, w64=1 if w == 64 else 0)
            elif k == 'st':
                _, w, bs, ix, v = ins
                if i not in self.nochk:
                    self.bounds(bs, ix, w // 8)
                if v[0] == 'i' and (w < 64 or i32(s64(v[1]))):
                    # a constant goes straight into memory (mov byte [base+ix], imm): no register, no extra mov
                    imm = {8: struct.pack('<B', v[1] & 0xFF), 16: struct.pack('<H', v[1] & 0xFFFF),
                           32: struct.pack('<I', v[1] & 0xFFFFFFFF), 64: struct.pack('<i', s64(v[1]))}[w]
                    self.mem(b'\xC6' if w == 8 else b'\xC7', 0, self.R(bs), ix, w // 8, pre=b'\x66' if w == 16 else b'',
                             w64=1 if w == 64 else 0)
                    self.c += imm
                else:
                    if v[0] == 'i':
                        self.mov_imm(RAX, v[1]); V = RAX
                    else:
                        V = self.R(v[1])
                    opc = b'\x88' if w == 8 else b'\x89'
                    self.mem(opc, V, self.R(bs), ix, w // 8, pre=b'\x66' if w == 16 else b'', force=(w == 8),
                             w64=1 if w == 64 else 0)
            elif k == 'len':
                self.mov_rr(self.R(ins[1]), self.R(ins[2] + 1))
            elif k == 'slice':
                self.r15 = True
                _, d, bs, off, n = ins
                P, L = self.R(bs), self.R(bs + 1)
                self.mov_rr(RAX, L)
                o = self.rop(off, R15) if off[0] == 'i' else ('r', self.R(off[1]))
                if o[0] == 'i':
                    self.ri(5, RAX, o[1])
                else:
                    self.c += rex(1, o[1], 0, RAX) + b'\x29' + modrm(3, o[1], RAX)
                self.jcc('ult', self.TRAP)                    # off > len
                if n[0] == 'i':
                    self.ri(7, RAX, n[1])
                else:
                    self.c += rex(1, self.R(n[1]), 0, RAX) + b'\x39' + modrm(3, self.R(n[1]), RAX)
                self.jcc('ult', self.TRAP)                    # n > len - off
                self.mov_rr(R15, P)
                if o[0] == 'i':
                    if o[1]:
                        self.ri(0, R15, o[1])
                else:
                    self.c += rex(1, o[1], 0, R15) + b'\x01' + modrm(3, o[1], R15)
                self.load(RAX, n)
                self.mov_rr(self.R(d), R15)
                self.mov_rr(self.R(d + 1), RAX)
            elif k in ('call', 'callh'):
                self.call(ins, k, i)
            elif k == 'region':
                self.region(ins)
            elif k == 'icall':
                self.icall(ins, i)
            elif k == 'atom':
                self.atom(ins)
            elif k == 'io':
                self.io(ins)
            elif k == 'sys':
                self.sysop(ins)
            elif k == 'scall':
                self.scall(ins, i)
            elif k == 'vec':
                self.vec(ins, i)
            elif k == 'loop' and self.opts.get('rotate', True) and i + 3 < len(body) and body[i + 1][0] == 'if' \
                    and body[i + 2][0] == 'break' and body[i + 3][0] == 'end':
                # loop rotation: the exit test moves to the bottom, so each turn costs one branch back to the top
                # instead of a jump back plus a test; entry jumps straight to the test (cont goes there too)
                test, top, end = self.lab(), self.lab(), self.lab()
                self.jmp(test); self.bind(top)
                blocks.append(['loop', test, end, body[i + 1], top])
                fused.update((i + 1, i + 2, i + 3))
            elif k == 'loop':
                top, end = self.lab(), self.lab()
                if self.opts.get("align", False) and not self.opts.get('aligned_stack'):
                    self.c += nops(-len(self.c) % FN_ALIGN)   # loop tops on 32-byte boundaries (the prologue is padded
                self.bind(top); blocks.append(['loop', top, end])   # to 16 too, so this is the real address)
            elif k == 'if' and self.opts.get('fuse', True) and i + 2 < len(body) and body[i + 1][0] in ('break', 'cont') \
                    and body[i + 2][0] == 'end' and any(b[0] == 'loop' for b in blocks):
                lp = [b for b in blocks if b[0] == 'loop'][-1]     # a loop exit test: one not-taken branch per turn
                self.cmp(ins[2], ins[3])                            # instead of a taken branch around a jmp
                self.jcc(ins[1], lp[2] if body[i + 1][0] == 'break' else lp[1])
                fused.update((i + 1, i + 2))
            elif k == 'if':
                els = self.lab()
                self.cmp(ins[2], ins[3])
                self.jcc(INV[ins[1]], els)
                blocks.append(['if', els, None])
            elif k == 'else':
                b = blocks[-1]
                b[2] = self.lab(); self.jmp(b[2]); self.bind(b[1]); b[1] = None
            elif k == 'end':
                b = blocks.pop()
                if b[0] == 'loop' and len(b) == 5:
                    self.bind(b[1])
                    pre_, t_, _ = self.stage(b[3])
                    for p_, sl_ in pre_:
                        self.spill_ld(self.R(p_), sl_)
                    self.cmp(t_[2], t_[3])
                    self.jcc(INV[t_[1]], b[4])
                    self.bind(b[2])
                elif b[0] == 'loop':
                    self.jmp(b[1]); self.bind(b[2])
                else:
                    if b[1] is not None:
                        self.bind(b[1])
                    if b[2] is not None:
                        self.bind(b[2])
            elif k in ('break', 'cont'):
                lp = [b for b in blocks if b[0] == 'loop'][-1]
                self.jmp(lp[2] if k == 'break' else lp[1])
            elif k == 'assert':
                self.cmp(ins[2], ins[3])
                self.jcc(INV[ins[1]], self.TRAP)
            elif k == 'ret':
                if ins[1] is not None:
                    self.load(RAX, ins[1])
                if i != len(body) - 1:
                    self.jmp(self.EPI)
            elif k == 'trap':
                self.jmp(self.TRAP)
            if post:
                self.spill_st(post[0], self.R(post[1]))
                for q in [q for q, v in cache.items() if v == post[0]]:
                    del cache[q]
                cache[post[1]] = post[0]
            if ins[0] in ('break', 'cont', 'ret', 'trap'):
                cache.clear()
        self.bind(self.EPI)
        nsp = len(self.spill_disp)
        used = set(self.home.values()) | ({13, 14} if self.staged else set())
        saves = [r for r in CALLEE_SAVED if r in used] + ([R15] if self.r15 else [])
        for r in reversed(saves):
            self.pop(r)
        if nsp:
            self.c += b'\xC9'                                    # leave
        self.c += b'\xC3'
        self.bind(self.TRAP)
        self.c += b'\x0F\x0B'
        for at, l in self.fix:
            self.c[at:at + 4] = struct.pack('<i', self.labels[l] - (at + 4))
        pro = bytearray()
        if nsp:
            pro += b'\x55\x48\x89\xE5' + b'\x48\x83\xEC' + bytes([8 * nsp])        # push rbp; mov rbp,rsp; sub rsp,8*nsp
        for r in saves:
            pro += rex(0, 0, 0, r) + bytes([0x50 | (r & 7)])
        self.limit_at = None
        self.tls_at = None
        if has_call and self.opts.get('aligned_stack'):
            # task stacks are 1 MiB blocks aligned to 1 MiB: trap unless rsp >= block base + 64 KiB
            pro += b'\x48\x89\xE0' + b'\x48\x25\x00\x00\xF0\xFF' + b'\x48\x05\x00\x00\x01\x00'   # mov rax,rsp; and rax,-1MiB; add rax,64KiB
            pro += b'\x48\x39\xC4' + b'\x0F\x82' + struct.pack('<i', self.labels[self.TRAP])
        elif has_call:
            self.limit_at = len(pro) + 2
            pro += rex(1, 0, 0, RAX) + bytes([0xB8]) + struct.pack('<Q', self.stack_limit & (2**64 - 1))
            pro += b'\x48\x39\xC4' + b'\x0F\x82' + struct.pack('<i', self.labels[self.TRAP])
        if fast:                                              # shrink-wrapped early exit runs before the prologue
            if self.limit_at is not None:
                self.limit_at += len(fast)
            pro = bytearray(fast) + pro
        if (self.opts.get("align", False) and any(b[0] == 'loop' for b in body) or getattr(self, 'b32_used', False)) and not self.opts.get('aligned_stack'):
            pro += nops(-len(pro) % FN_ALIGN)           # keeps body offsets congruent to real addresses
        # prologue length changes absolute call fixup offsets
        self.callfix = [(at + len(pro), t) for at, t in self.callfix]
        self.regfix = [(at + len(pro), t) for at, t in self.regfix]
        self.tabfix = [(at + len(pro), t) for at, t in self.tabfix]
        self.rtfix = [(at + len(pro), t) for at, t in self.rtfix]
        return bytes(pro) + bytes(self.c)


FN_ALIGN = 16
import os as _os, json as _json
if _os.environ.get('PTYPE_X86'):                                 # experiments: PTYPE_X86='{"b32": false, "fn_align": 16}'
    _x = _json.loads(_os.environ['PTYPE_X86']); FN_ALIGN = _x.pop('fn_align', FN_ALIGN); OPTS.update(_x)
NOPS = {1: b'\x90', 2: b'\x66\x90', 3: b'\x0f\x1f\x00', 4: b'\x0f\x1f\x40\x00', 5: b'\x0f\x1f\x44\x00\x00',
        6: b'\x66\x0f\x1f\x44\x00\x00', 7: b'\x0f\x1f\x80\x00\x00\x00\x00', 8: b'\x0f\x1f\x84\x00\x00\x00\x00\x00',
        9: b'\x66\x0f\x1f\x84\x00\x00\x00\x00\x00'}


def nops(n):
    out = b''
    while n > 0:
        k = min(n, 9); out += NOPS[k]; n -= k
    return out


def compile_module(mod, info, host_addr=None, stack_limit=0, fn_opts=None, aligned_stack=False):
    """Returns (code, {fn name: offset}). Side outputs on compile_module:
      patches      byte offsets of 8-byte stack limits (absolute mode)
      aligned_stack=True: no patches; every P stack must be a 1 MiB-aligned 1 MiB block (the task runtime, threads)
      regions      [(byte offset of an 8-byte address, region index)] the loader fills with each region's base"""
    host_addr = host_addr or {}
    gens, code, offs = [], bytearray(), []
    for fi in range(len(mod.funcs)):
        o = dict((fn_opts or {}).get(mod.funcs[fi].name) or {})
        if aligned_stack: o['aligned_stack'] = True
        g = FnGen(mod, fi, info[fi], host_addr, stack_limit, o)
        body = g.gen()
        while len(code) % FN_ALIGN: code.append(0xCC)             # every function starts on a 16-byte boundary: the
                                                                  # speed of a hot loop no longer depends on the size
                                                                  # of the functions in front of it (it moved fib by 14 %)
        offs.append(len(code)); gens.append((g, len(code)))
        code += body
    tables = {}
    for si, S in enumerate(getattr(mod, 'sigs', [])):            # function-pointer tables: int32 offsets from the table
        while len(code) % 4: code.append(0xCC)
        tables[si] = len(code)
        for m in S.members:
            code += struct.pack('<i', offs[m] - tables[si])
    rt_base, rt_offs = None, {}
    if any(g.rtfix for g, _ in gens):
        import prt
        blob, rt_offs = prt.blob('x86_64')
        while len(code) % 16: code.append(0xCC)
        rt_base = len(code); code += blob
    for g, base in gens:
        for at, t in g.callfix:
            rel = offs[t] - (base + at + 4)
            code[base + at:base + at + 4] = struct.pack('<i', rel)
        for at, si in g.tabfix:
            code[base + at:base + at + 4] = struct.pack('<i', tables[si] - (base + at + 4))
        for at, op in g.rtfix:
            code[base + at:base + at + 4] = struct.pack('<i', rt_base + rt_offs[op] - (base + at + 4))
    compile_module.patches = [base + g.limit_at for g, base in gens if g.limit_at is not None]
    compile_module.regions = [(base + at, ri) for g, base in gens for at, ri in g.regfix]
    return bytes(code), {f.name: o for f, o in zip(mod.funcs, offs)}
