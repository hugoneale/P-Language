"""P AArch64 backend (AAPCS64). Same verified IR as the x86-64 backend, same semantics, tested under QEMU.

Registers: params arrive in x0-x5. All 24 slots get a register (x0-x7, x9-x15 caller-saved; x19-x28 callee-saved), so
there is no spilling. x16/x17 are scratch. Return value in x0. Traps are `brk #0`, one per function.
Not yet supported: host calls (imports) and port I/O (x86 only; use mmio). Atomics use ARMv8.1 LSE instructions.
"""
import struct
from pcore import PError, s64
from px86 import analyse, reads, writes

SP, XZR = 31, 31
T0, T1 = 16, 17
CALLER = [0, 1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15]
CALLEE = list(range(19, 29))
COND = dict(vs=6, mi=4, ls=9, hi=8, cs=2, cc=3, eq=0, ne=1, uge=2, ult=3, ugt=8, ule=9, ge=10, lt=11, gt=12, le=13)
INV = dict(eq='ne', ne='eq', lt='ge', ge='lt', gt='le', le='gt', ult='uge', uge='ult', ule='ugt', ugt='ule')
RR = dict(add=0x8B000000, sub=0xCB000000, and_=0x8A000000, or_=0xAA000000, xor=0xCA000000)
VAR = dict(shl=0x9AC02000, shr=0x9AC02400, sar=0x9AC02800, rotr=0x9AC02C00)


class Gen:
    def __init__(self, mod, fi, info, stack_limit):
        self.mod, self.f, self.fi = mod, mod.funcs[fi], fi
        self.maxs, self.live = info
        self.stack_limit = stack_limit
        self.w = []                       # instruction words
        self.labels, self.fix, self.callfix = {}, [], []
        self.regfix, self.tabfix, self.rtfix, self.symfix = [], [], [], []
        self.n = 0
        self.TRAP, self.EPI = self.lab(), self.lab()

    # ---- plumbing
    def e(self, word):
        self.w.append(word & 0xFFFFFFFF)

    def lab(self):
        self.n += 1
        return self.n

    def bind(self, l):
        self.labels[l] = len(self.w)

    def b(self, l):
        self.fix.append((len(self.w), l, 'b')); self.e(0x14000000)

    def bcc(self, cc, l):
        self.fix.append((len(self.w), l, 'c')); self.e(0x54000000 | COND[cc])

    def cbz(self, r, l):
        self.fix.append((len(self.w), l, 'z')); self.e(0xB4000000 | r)

    def R(self, slot):
        return self.home[slot]

    # ---- instructions
    def mov_imm(self, rd, v):
        v &= (1 << 64) - 1
        if v < 0x10000:
            self.e(0xD2800000 | (v << 5) | rd); return
        if (~v & ((1 << 64) - 1)) < 0x10000:
            self.e(0x92800000 | ((~v & 0xFFFF) << 5) | rd); return
        first = True
        for hw in range(4):
            part = (v >> (16 * hw)) & 0xFFFF
            if part == 0 and not (first and hw == 3 and v == 0):
                continue
            self.e((0xD2800000 if first else 0xF2800000) | (hw << 21) | (part << 5) | rd)
            first = False
        if first:
            self.e(0xD2800000 | rd)

    def mov(self, rd, rm):
        if rd != rm:
            self.e(0xAA0003E0 | (rm << 16) | rd)

    def val(self, o, scratch):
        """operand -> register (immediates are materialised into scratch)."""
        if o[0] == 'r':
            return self.R(o[1])
        self.mov_imm(scratch, o[1]); return scratch

    def load(self, rd, o):
        if o[0] == 'i': self.mov_imm(rd, o[1])
        else: self.mov(rd, self.R(o[1]))

    def cmp(self, a, b):
        ra = self.val(a, T0)
        if b[0] == 'i' and 0 <= b[1] < 4096:
            self.e(0xF1000000 | (b[1] << 10) | (ra << 5) | XZR)          # subs xzr, ra, #imm
        else:
            rb = self.val(b, T1)
            self.e(0xEB000000 | (rb << 16) | (ra << 5) | XZR)             # subs xzr, ra, rb

    def lsr_imm(self, rd, rn, k):
        self.e(0xD340FC00 | (k << 16) | (rn << 5) | rd)

    def falu(self, op, D, a, b):
        ra = self.val(a, T0)
        if op == 'itof':
            self.e(0x9E620000 | (ra << 5))                                    # scvtf d0, ra
            self.e(0x9E660000 | D); return                                    # fmov D, d0
        self.e(0x9E670000 | (ra << 5))                                        # fmov d0, ra
        if op == 'fsqrt':
            self.e(0x1E61C000)                                                # fsqrt d0, d0
        elif op == 'ftoi':
            self.e(0x1E602000)                                                # fcmp d0, d0
            self.bcc('vs', self.TRAP)                                         # NaN
            self.e(0x9E780000 | T0)                                           # fcvtzs x16, d0 (saturating)
            for lim in (-2**63, 2**63 - 1):
                self.mov_imm(T1, lim); self.e(0xEB000000 | (T1 << 16) | (T0 << 5) | XZR); self.bcc('eq', self.TRAP)
            self.mov(D, T0); return
        else:
            rb = self.val(b, T1)
            self.e(0x9E670000 | (rb << 5) | 1)                                # fmov d1, rb
            if op in ('fadd', 'fsub', 'fmul', 'fdiv'):
                self.e({'fadd': 0x1E612800, 'fsub': 0x1E613800, 'fmul': 0x1E610800, 'fdiv': 0x1E611800}[op] | (1 << 16))
            else:
                self.e(0x1E612000)                                            # fcmp d0, d1
                cc = {'feq': 0, 'flt': 4, 'fle': 9}[op]                       # eq / mi / ls: unordered gives false
                self.e(0x9A9F07E0 | ((cc ^ 1) << 12) | T0)                    # cset x16, cc
                self.mov(D, T0); return
        if op in ('fadd', 'fsub', 'fmul', 'fdiv', 'fsqrt'):                   # canonical NaN
            self.e(0x1E602000); self.e(0x54000000 | (3 << 5) | 7)             # fcmp d0,d0 ; b.vc +3
            self.e(0xD2E00000 | (0x7FF8 << 5) | T0); self.e(0x9E670000 | (T0 << 5))   # movz x16,#0x7ff8,lsl 48 ; fmov d0,x16
        self.e(0x9E660000 | D)                                                # fmov D, d0

    def f32alu(self, op, D, a, b):
        ra = self.val(a, T0)
        if op == 'ftof32':
            self.e(0x9E670000 | (ra << 5))                                    # fmov d0, ra
            self.e(0x1E624000)                                                # fcvt s0, d0
        else:
            self.e(0x1E270000 | (ra << 5))                                    # fmov s0, wa
        if op == 'f32tof':
            self.e(0x1E22C000)                                                # fcvt d0, s0
            self.e(0x1E602000); self.e(0x54000000 | (3 << 5) | 7)             # fcmp d0,d0 ; b.vc +3
            self.e(0xD2E00000 | (0x7FF8 << 5) | T0); self.e(0x9E670000 | (T0 << 5))
            self.e(0x9E660000 | D); return
        if op == 'f32sqrt':
            self.e(0x1E21C000)                                                # fsqrt s0, s0
        elif op != 'ftof32':
            rb = self.val(b, T1)
            self.e(0x1E270000 | (rb << 5) | 1)                                # fmov s1, wb
            self.e({'f32add': 0x1E202800, 'f32sub': 0x1E203800, 'f32mul': 0x1E200800, 'f32div': 0x1E201800}[op] | (1 << 16))
        self.e(0x1E202000); self.e(0x54000000 | (3 << 5) | 7)                 # fcmp s0,s0 ; b.vc +3
        self.e(0x52A00000 | (0x7FC0 << 5) | T0); self.e(0x1E270000 | (T0 << 5))   # canonical f32 NaN
        self.e(0x1E260000 | D)                                                # fmov wD, s0 (zero-extends)

    # ---- P7
    def lit64(self, rd):
        """ldr rd, =<patched 64-bit value>: returns the word index of the literal"""
        self.e(0x58000040 | rd); self.e(0x14000003); self.e(0); self.e(0)
        return len(self.w) - 2

    def save_live(self, idx):
        saved = sorted(s_ for s_ in self.live[idx] if self.home.get(s_) in CALLER and s_ in self.saves[idx])
        for s_ in saved:
            self.e(0xF81F0FE0 | self.R(s_))
        return saved

    def restore_and_result(self, saved, d):
        self.mov(T0, 0)
        for s_ in reversed(saved):
            self.e(0xF84107E0 | self.R(s_))
        if d is not None:
            self.mov(self.R(d), T0)

    def move_args(self, flat, regs=None):
        regs = regs or list(range(len(flat)))
        pend = [(regs[j], s_) for j, s_ in enumerate(flat) if not (s_[0] == 'r' and s_[1] == regs[j])]
        while pend:
            srcs = {s_[1] for _, s_ in pend if s_[0] == 'r'}
            for n, (j, s_) in enumerate(pend):
                if j not in srcs:
                    if s_[0] == 'r': self.mov(j, s_[1])
                    else: self.mov_imm(j, s_[1])
                    pend.pop(n); break
            else:
                j = pend[0][0]
                self.mov(T0, j)
                pend = [(jj, ('r', T0) if (ss[0] == 'r' and ss[1] == j) else ss) for jj, ss in pend]

    def flat(self, args, params):
        out = []
        for o, ty in zip(args, params):
            if ty == 'b': out += [('r', self.R(o[1])), ('r', self.R(o[1] + 1))]
            elif o[0] == 'i': out.append(('i', o[1]))
            else: out.append(('r', self.R(o[1])))
        return out

    def p7(self, ins, idx):
        k = ins[0]
        if k == 'region':
            _, d, ri = ins
            self.regfix.append((self.lit64(self.R(d)), ri))
            self.mov_imm(self.R(d + 1), self.mod.regions[ri].size)
        elif k == 'icall':
            _, si, d, h, args = ins
            self.load(T0, h)
            self.mov_imm(T1, len(self.mod.sigs[si].members))
            self.e(0xEB000000 | (T1 << 16) | (T0 << 5) | XZR)                # cmp x16, x17
            self.bcc('uge', self.TRAP)
            self.tabfix.append((len(self.w), si)); self.e(0x10000000 | T1)    # adr x17, table
            self.e(0xB8A07800 | (T0 << 16) | (T1 << 5) | T0)                  # ldrsw x16, [x17, x16, lsl #2]
            self.e(0x8B000000 | (T0 << 16) | (T1 << 5) | T1)                  # add x17, x17, x16
            saved = self.save_live(idx)
            self.move_args(self.flat(args, self.mod.sigs[si].params))
            self.e(0xD63F0220)                                                # blr x17
            self.restore_and_result(saved, d)
        elif k == 'atom':
            _, op, d, bs, ix, a_, c_ = ins
            ri = self.bounds(bs, ix, 8)
            self.e(0x8B000000 | (ri << 16) | (3 << 10) | (self.R(bs) << 5) | T0)   # x16 = base + ix*8
            self.e(0xF240081F | (T0 << 5))                                    # tst x16, #7
            self.bcc('ne', self.TRAP)
            if op == 'aload':
                self.e(0xC8DFFC00 | (T0 << 5) | self.R(d))                    # ldar
            elif op == 'astore':
                self.e(0xC89FFC00 | (T0 << 5) | self.val(a_, T1))             # stlr
            elif op in ('aadd', 'axchg'):
                rv = self.val(a_, T1)
                self.e((0xF8E00000 if op == 'aadd' else 0xF8E08000) | (rv << 16) | (T0 << 5) | 8)   # ldaddal / swpal rv, x8
                self.mov(self.R(d), 8)
            else:
                self.load(8, a_)
                rn = self.val(c_, T1)
                self.e(0xC8E0FC00 | (8 << 16) | (T0 << 5) | rn)              # casal x8, rn, [x16]
                self.mov(self.R(d), 8)
        elif k == 'io':
            raise PError("port I/O exists only on x86; on AArch64 use an mmio region")
        elif k == 'hw':
            self.hw(ins, idx)
        elif k == 'sys':
            _, op, d = ins
            if op == 'rdtsc': self.e(0xD53BE040 | self.R(d))                  # mrs xD, cntvct_el0
            else: self.e({'pause': 0xD503203F, 'fence': 0xD5033BBF, 'cli': 0xD50342DF, 'sti': 0xD50342FF, 'hlt': 0xD503207F}[op])
        elif k == 'scall':
            _, d, args = ins
            self.load(8, args[0])
            saved = self.save_live(idx)
            self.move_args([x for o in args[1:] for x in ([('r', self.R(o[1])), ('r', self.R(o[1] + 1))] if o[0] == 'b' else self.flat([o], ['i']))])
            self.e(0xD4000001)                                                # svc #0
            self.restore_and_result(saved, d)
        elif k == 'vec':
            _, op, d, bufs, x = ins
            saved = self.save_live(idx)
            fl = []
            for b_ in bufs: fl += [('r', self.R(b_)), ('r', self.R(b_ + 1))]
            if x is not None: fl += self.flat([x], ['i'])
            self.move_args(fl)
            self.rtfix.append((len(self.w), op)); self.e(0x94000000)          # bl helper
            self.restore_and_result(saved, d)
            if d is None:
                self.fix.append((len(self.w), self.TRAP, 'z')); self.e(0xB5000000 | T0)   # cbnz x16, trap

    BARRIER = {'isb': 0xD5033FDF, 'dsb': 0xD5033F9F, 'tlbi': 0xD508871F, 'iciall': 0xD508751F, 'svc': 0xD4000001,
               'wfe': 0xD503205F, 'sev': 0xD503209F}

    def hw(self, ins, idx):
        """bare-metal forms (the bare target only): system registers, raw address windows, barriers, semihosting"""
        _, op, d, a, b = ins
        if op in self.BARRIER:
            self.e(self.BARRIER[op])
        elif op == 'mrs':
            self.e(0xD5300000 | a[1] | self.R(d))
        elif op == 'msr':
            rv = self.val(b, T0)
            self.e(0xD5100000 | a[1] | rv)
        elif op == 'phys':
            ra = self.val(a, T0)
            self.mov(T0, ra)
            self.load(T1, b)
            self.mov(self.R(d + 1), T1)
            self.mov(self.R(d), T0)
        elif op == 'addr':
            self.mov(self.R(d), self.R(a[1]))
        elif op in ('fnaddr', 'dataend', 'codeend', 'bootarg'):
            at = self.lit64(self.R(d))
            self.symfix.append((at, ('fn', a[1]) if op == 'fnaddr' else (op, 0)))
            if op == 'bootarg':
                self.e(0xF9400000 | (self.R(d) << 5) | self.R(d))             # ldr xD, [xD]
        elif op == 'dcflush':
            self.e(0xD50B7E20 | self.val(a, T0))                              # dc civac, xA
        elif op == 'semihost':
            saved = self.save_live(idx)
            self.move_args([('i', a[1]) if a[0] == 'i' else ('r', self.R(a[1])),
                            ('i', b[1]) if b[0] == 'i' else ('r', self.R(b[1]))])
            self.e(0xD45E0000)                                                # hlt #0xf000
            self.restore_and_result(saved, d)
        else:
            raise PError(f"unknown bare-metal op {op}")

    def alu(self, op, d, a, b):
        D = self.R(d)
        key = {'and': 'and_', 'or': 'or_'}.get(op, op)
        if op in ('div', 'rem', 'udiv', 'urem'):
            return self.divop(op, D, a, b)
        if op in ('fadd', 'fsub', 'fmul', 'fdiv', 'fsqrt', 'itof', 'ftoi', 'feq', 'flt', 'fle'):
            return self.falu(op, D, a, b)
        if op in ('f32add', 'f32sub', 'f32mul', 'f32div', 'f32sqrt', 'ftof32', 'f32tof'):
            return self.f32alu(op, D, a, b)
        if op in ('bswap32', 'bswap64'):
            ra = self.val(a, T0)
            self.e((0x5AC00800 if op == 'bswap32' else 0xDAC00C00) | (ra << 5) | D); return
        if op == 'popcnt':
            ra = self.val(a, T0)
            self.mov(T0, ra)
            self.mov_imm(D, 0x5555555555555555)
            self.e(0x8A400000 | (T0 << 16) | (1 << 10) | (D << 5) | T1)   # and x17, D, x16, lsr #1
            self.e(0xCB000000 | (T1 << 16) | (T0 << 5) | T0)               # sub x16, x16, x17
            self.mov_imm(D, 0x3333333333333333)
            self.e(0x8A400000 | (T0 << 16) | (2 << 10) | (D << 5) | T1)   # and x17, D, x16, lsr #2
            self.e(0x8A000000 | (D << 16) | (T0 << 5) | T0)                # and x16, x16, D
            self.e(0x8B000000 | (T1 << 16) | (T0 << 5) | T0)               # add x16, x16, x17
            self.e(0x8B400000 | (T0 << 16) | (4 << 10) | (T0 << 5) | T0)   # add x16, x16, x16, lsr #4
            self.mov_imm(D, 0x0F0F0F0F0F0F0F0F)
            self.e(0x8A000000 | (D << 16) | (T0 << 5) | T0)
            self.mov_imm(D, 0x0101010101010101)
            self.e(0x9B007C00 | (D << 16) | (T0 << 5) | T0)                # mul x16, x16, D
            self.lsr_imm(D, T0, 56); return
        if op == 'and' and b[0] == 'i' and b[1] == 0xFFFFFFFF:
            if a[0] == 'i': self.mov_imm(D, a[1] & 0xFFFFFFFF)
            else: self.e(0x2A0003E0 | (self.R(a[1]) << 16) | D)             # mov wD, wA (zero-extends)
            return
        if op in ('rotl', 'rotr', 'rotl32', 'rotr32'):
            ra = self.val(a, T0)
            wide = op in ('rotl', 'rotr')
            rb = self.val(b, T1)
            if op in ('rotl', 'rotl32'):
                self.e(0xCB000000 | (rb << 16) | (XZR << 5) | T1)           # x17 = -b
                rb = T1
            self.e((0x9AC02C00 if wide else 0x1AC02C00) | (rb << 16) | (ra << 5) | D)
            return
        if op in VAR:
            ra = self.val(a, T0); rb = self.val(b, T1)
            self.e(VAR[op] | (rb << 16) | (ra << 5) | D); return
        if op == 'mul':
            ra = self.val(a, T0); rb = self.val(b, T1)
            self.e(0x9B007C00 | (rb << 16) | (ra << 5) | D); return
        ra = self.val(a, T0)
        if b[0] == 'i' and op in ('add', 'sub') and 0 <= b[1] < 4096:
            self.e((0x91000000 if op == 'add' else 0xD1000000) | (b[1] << 10) | (ra << 5) | D); return
        rb = self.val(b, T1)
        self.e(RR[key] | (rb << 16) | (ra << 5) | D)

    def divop(self, op, D, a, b):
        signed, rem = op in ('div', 'rem'), op in ('rem', 'urem')
        if a[0] == 'i' and b[0] == 'i':
            self.mov_imm(T0, a[1]); self.mov_imm(T1, b[1]); ra, rb, q = T0, T1, D
        elif a[0] == 'i':
            self.mov_imm(T0, a[1]); ra, rb, q = T0, self.R(b[1]), T1
        elif b[0] == 'i':
            self.mov_imm(T1, b[1]); ra, rb, q = self.R(a[1]), T1, T0
        else:
            ra, rb, q = self.R(a[1]), self.R(b[1]), T0
        self.cbz(rb, self.TRAP)
        self.e((0x9AC00C00 if signed else 0x9AC00800) | (rb << 16) | (ra << 5) | q)
        if rem:
            self.e(0x9B008000 | (rb << 16) | (ra << 10) | (q << 5) | D)       # msub D, q, rb, ra
        else:
            self.mov(D, q)

    def mem(self, w, load, rt, base, idx):
        size = {8: 0, 16: 1, 32: 2, 64: 3}[w]
        word = 0x38200800 | (size << 30) | ((1 if load else 0) << 22) | (idx << 16) | (3 << 13) | ((1 if size else 0) << 12) | (base << 5) | rt
        self.e(word)

    def bounds(self, bs, idx, w):
        ln = self.R(bs + 1)
        k = {1: 0, 2: 1, 4: 2, 8: 3}[w]
        ri = self.val(idx, T1)
        if k:
            self.lsr_imm(T0, ln, k); lim = T0
        else:
            lim = ln
        self.e(0xEB000000 | (lim << 16) | (ri << 5) | XZR)                   # cmp idx, lim
        self.bcc('uge', self.TRAP)
        return ri

    def call(self, ins, idx):
        _, ti, d, args = ins
        if ins[0] == 'callh':
            raise PError("host calls are not supported by the AArch64 backend yet")
        sig = self.mod.funcs[ti]
        saved = sorted(s for s in self.live[idx] if self.home[s] in CALLER and s in self.saves[idx])
        for s in saved:
            self.e(0xF81F0FE0 | self.R(s))                                    # str xs, [sp, #-16]!
        flat = []
        for o, ty in zip(args, sig.params):
            if ty == 'b': flat += [('r', self.R(o[1])), ('r', self.R(o[1] + 1))]
            elif o[0] == 'i': flat.append(('i', o[1]))
            else: flat.append(('r', self.R(o[1])))
        pend = [(j, s) for j, s in enumerate(flat) if not (s[0] == 'r' and s[1] == j)]
        while pend:
            srcs = {s[1] for _, s in pend if s[0] == 'r'}
            for n, (j, s) in enumerate(pend):
                if j not in srcs:
                    if s[0] == 'r': self.mov(j, s[1])
                    else: self.mov_imm(j, s[1])
                    pend.pop(n); break
            else:
                j = pend[0][0]
                self.mov(T0, j)
                pend = [(jj, ('r', T0) if (ss[0] == 'r' and ss[1] == j) else ss) for jj, ss in pend]
        self.callfix.append((len(self.w), ti)); self.e(0x94000000)            # bl
        self.mov(T0, 0)                                                       # result (x0 may be a restored slot)
        for s in reversed(saved):
            self.e(0xF84107E0 | self.R(s))                                    # ldr xs, [sp], #16
        if d is not None:
            self.mov(self.R(d), T0)

    def allocate(self):
        f, body = self.f, self.f.body
        nparam = sum(2 if t == 'b' else 1 for t in f.params)
        weight, depth, kinds = {}, 0, []
        for ins in body:
            k = ins[0]
            if k in ('loop', 'if'): kinds.append(k); depth += (k == 'loop')
            elif k == 'end': depth -= (kinds.pop() == 'loop')
            for sl in reads(ins, self.mod) | writes(ins):
                weight[sl] = weight.get(sl, 0) + 10 ** min(depth, 4)
        slots = set(weight) | set(range(nparam))
        self.home = {i: i for i in range(nparam)}
        has_call = any(i[0] in ('call', 'callh', 'icall', 'scall', 'vec') for i in body)
        free = [r for r in CALLER + CALLEE if r not in self.home.values()]
        free.sort(key=(lambda r: r in CALLER) if has_call else (lambda r: r not in CALLER))
        for sl in sorted((s for s in slots if s >= nparam), key=lambda s: (-weight.get(s, 0), s)):
            if not free: raise PError(f"fn {f.name}: out of registers")
            self.home[sl] = free.pop(0)

    def gen(self):
        f, body = self.f, self.f.body
        self.saves, self.nochk = analyse(self.mod, f)
        self.allocate()
        blocks, has_call = [], any(i[0] in ('call', 'icall', 'vec') for i in body)
        for i, ins in enumerate(body):
            k = ins[0]
            if k == 'set':
                self.load(self.R(ins[1]), ins[2])
            elif k == 'alu':
                self.alu(ins[1], ins[2], ins[3], ins[4])
            elif k == 'ld':
                _, w, d, bs, ix = ins
                ri = self.val(ix, T1) if i in self.nochk else self.bounds(bs, ix, w // 8)
                self.mem(w, True, self.R(d), self.R(bs), ri)
            elif k == 'st':
                _, w, bs, ix, v = ins
                ri = self.val(ix, T1) if i in self.nochk else self.bounds(bs, ix, w // 8)
                rv = self.val(v, T0)
                self.mem(w, False, rv, self.R(bs), ri)
            elif k == 'len':
                self.mov(self.R(ins[1]), self.R(ins[2] + 1))
            elif k == 'slice':
                _, d, bs, off, n = ins
                P, L = self.R(bs), self.R(bs + 1)
                ro = self.val(off, T1)
                self.e(0xEB000000 | (ro << 16) | (L << 5) | T0)               # subs x16, len, off
                self.bcc('ult', self.TRAP)
                rn = self.val(n, T1) if n[0] == 'i' else self.R(n[1])
                if n[0] == 'i': self.mov_imm(T1, n[1]); rn = T1
                ro2 = self.R(off[1]) if off[0] == 'r' else None
                self.e(0xEB000000 | (T0 << 16) | (rn << 5) | XZR)             # cmp n, x16
                self.bcc('ugt', self.TRAP)
                # new ptr = ptr + off  (off may have been materialised in x17 above; redo safely)
                if off[0] == 'i': self.mov_imm(T0, off[1]); ro2 = T0
                self.e(0x8B000000 | (ro2 << 16) | (P << 5) | T0)              # x16 = ptr + off
                self.load(self.R(d + 1), n)
                self.mov(self.R(d), T0)
            elif k == 'call':
                self.call(ins, i)
            elif k == 'callh':
                raise PError("host calls are not supported by the AArch64 backend yet")
            elif k in ('region', 'icall', 'atom', 'io', 'sys', 'scall', 'vec', 'hw'):
                self.p7(ins, i)
            elif k == 'loop':
                top, end = self.lab(), self.lab(); self.bind(top); blocks.append(['loop', top, end])
            elif k == 'if':
                els = self.lab(); self.cmp(ins[2], ins[3]); self.bcc(INV[ins[1]], els); blocks.append(['if', els, None])
            elif k == 'else':
                bl = blocks[-1]; bl[2] = self.lab(); self.b(bl[2]); self.bind(bl[1]); bl[1] = None
            elif k == 'end':
                bl = blocks.pop()
                if bl[0] == 'loop':
                    self.b(bl[1]); self.bind(bl[2])
                else:
                    if bl[1] is not None: self.bind(bl[1])
                    if bl[2] is not None: self.bind(bl[2])
            elif k in ('break', 'cont'):
                lp = [x for x in blocks if x[0] == 'loop'][-1]
                self.b(lp[2] if k == 'break' else lp[1])
            elif k == 'assert':
                self.cmp(ins[2], ins[3]); self.bcc(INV[ins[1]], self.TRAP)
            elif k == 'ret':
                if ins[1] is not None: self.load(0, ins[1])
                if i != len(body) - 1: self.b(self.EPI)
            elif k == 'trap':
                self.b(self.TRAP)
        self.bind(self.EPI)
        used = sorted({r for r in self.home.values() if r in CALLEE})
        saves = used + ([30] if has_call else [])
        for r in reversed(saves):
            self.e(0xF84107E0 | r)                                            # ldr xr, [sp], #16
        self.e(0xD65F03C0)                                                    # ret
        self.bind(self.TRAP)
        self.e(0xD4200000)                                                    # brk #0
        for at, l, kind in self.fix:
            off = self.labels[l] - at
            if kind == 'b': self.w[at] |= off & 0x3FFFFFF
            else: self.w[at] |= (off & 0x7FFFF) << 5
        pro = []
        for r in saves:
            pro.append(0xF81F0FE0 | r)                                        # str xr, [sp, #-16]!
        self.limit_at = None
        if has_call:
            self.limit_at = len(pro)
            lim = self.stack_limit & ((1 << 64) - 1)
            pro.append(0xD2800000 | ((lim & 0xFFFF) << 5) | T0)
            for hw in (1, 2, 3):
                pro.append(0xF2800000 | (hw << 21) | (((lim >> (16 * hw)) & 0xFFFF) << 5) | T0)
            pro += [0x910003E0 | T1, 0xEB000000 | (T0 << 16) | (T1 << 5) | XZR]   # mov x17, sp ; cmp x17, x16
            # b.lo trap: offset from this instruction to the trap word
            here = len(pro)
            pro.append(0x54000000 | COND['ult'])
            tgt = len(pro) + self.labels[self.TRAP]
            pro[here] |= ((tgt - here) & 0x7FFFF) << 5
        self.callfix = [(at + len(pro), t) for at, t in self.callfix]
        self.regfix = [(at + len(pro), t) for at, t in self.regfix]
        self.symfix = [(at + len(pro), t) for at, t in self.symfix]
        self.tabfix = [(at + len(pro), t) for at, t in self.tabfix]
        self.rtfix = [(at + len(pro), t) for at, t in self.rtfix]
        return pro + self.w


def compile_module(mod, info, stack_limit=0):
    """Returns (code bytes, {fn name: byte offset}); compile_module.patches lists byte offsets of 4-word limit loads."""
    gens, words, offs = [], [], []
    for fi in range(len(mod.funcs)):
        g = Gen(mod, fi, info[fi], stack_limit)
        ws = g.gen()
        offs.append(len(words)); gens.append((g, len(words)))
        words += ws
    tables = {}
    for si, S in enumerate(getattr(mod, 'sigs', [])):
        tables[si] = len(words)
        words += [((offs[m] - tables[si]) * 4) & 0xFFFFFFFF for m in S.members]
    rt_base = rt_offs = None
    if any(g.rtfix for g, _ in gens):
        import prt
        blob, rt_offs = prt.blob('aarch64')
        rt_base = len(words)
        words += list(struct.unpack(f'<{len(blob) // 4}I', blob))
    for g, base in gens:
        for at, t in g.callfix:
            words[base + at] = 0x94000000 | ((offs[t] - (base + at)) & 0x3FFFFFF)
        for at, si in g.tabfix:                                    # adr: byte offset, immlo bits 29-30, immhi bits 5-23
            off = (tables[si] - (base + at)) * 4
            words[base + at] |= ((off & 3) << 29) | (((off >> 2) & 0x7FFFF) << 5)
        for at, op in g.rtfix:
            words[base + at] = 0x94000000 | ((rt_base + rt_offs[op] // 4 - (base + at)) & 0x3FFFFFF)
    compile_module.patches = [4 * (base + g.limit_at) for g, base in gens if g.limit_at is not None]
    compile_module.symbols = [(4 * (base + at), key) for g, base in gens for at, key in g.symfix]
    compile_module.regions = [(4 * (base + at), ri) for g, base in gens for at, ri in g.regfix]
    return struct.pack(f'<{len(words)}I', *words), {f.name: 4 * o for f, o in zip(mod.funcs, offs)}
