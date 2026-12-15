"""P-Type RISC-V backend (RV64GC user code, LP64D ABI). Same verified IR and the same semantics as x86-64 and AArch64,
tested under QEMU (qemu-riscv64).

Registers: params arrive in a0-a5. All 24 slots get a register (a0-a7, t3-t6 caller-saved; s0-s11 callee-saved), so
there is no spilling. t0-t2 are scratch. Return value in a0. Traps are `ebreak` (SIGTRAP), one per function.
Every conditional jump is a short inverted branch over a `jal`, so functions of any size work (+-1 MiB).
64-bit constants that do not fit lui+addiw, region addresses and the stack limit are 8-byte literals in the code
(`auipc; ld; j`), which a loader patches in place.
Atomics use the A extension (amoadd/amoswap/amoor .aqrl, lr/sc for compare-and-swap): sequentially consistent.
Floating point uses the D and F extensions; RISC-V already produces the canonical NaN, so no fix-ups are needed.
Not supported: host calls (imports) and port I/O (x86 only; use mmio).
"""
import struct
from pcore import PError, s64
from px86 import analyse, reads, writes

ZERO, RA, SP = 0, 1, 2
T0, T1, T2 = 5, 6, 7
CALLER = [10, 11, 12, 13, 14, 15, 16, 17, 28, 29, 30, 31]
CALLEE = [8, 9, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27]
M64 = (1 << 64) - 1


def R_(f7, rs2, rs1, f3, rd, op): return (f7 << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | (rd << 7) | op
def I_(imm, rs1, f3, rd, op): return ((imm & 0xFFF) << 20) | (rs1 << 15) | (f3 << 12) | (rd << 7) | op
def S_(imm, rs2, rs1, f3, op=0x23): return (((imm >> 5) & 0x7F) << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | ((imm & 0x1F) << 7) | op
def B_(off, rs2, rs1, f3):
    o = off & 0x1FFF
    return (((o >> 12) & 1) << 31) | (((o >> 5) & 0x3F) << 25) | (rs2 << 20) | (rs1 << 15) | (f3 << 12) | (((o >> 1) & 0xF) << 8) | (((o >> 11) & 1) << 7) | 0x63
def J_(off, rd):
    o = off & 0x1FFFFF
    return (((o >> 20) & 1) << 31) | (((o >> 1) & 0x3FF) << 21) | (((o >> 11) & 1) << 20) | (((o >> 12) & 0xFF) << 12) | (rd << 7) | 0x6F


# branch condition -> (funct3, swap operands)
BR = dict(eq=(0, False), ne=(1, False), lt=(4, False), ge=(5, False), ult=(6, False), uge=(7, False),
          gt=(4, True), le=(5, True), ugt=(6, True), ule=(7, True))
INV = dict(eq='ne', ne='eq', lt='ge', ge='lt', gt='le', le='gt', ult='uge', uge='ult', ule='ugt', ugt='ule')
ALU_R = dict(add=(0, 0), sub=(0x20, 0), shl=(0, 1), shr=(0, 5), sar=(0x20, 5), xor=(0, 4), or_=(0, 6), and_=(0, 7),
             mul=(1, 0), div=(1, 4), udiv=(1, 5), rem=(1, 6), urem=(1, 7))
ALU_I = dict(add=0, xor=4, or_=6, and_=7)


class Gen:
    def __init__(self, mod, fi, info, stack_limit):
        self.mod, self.f, self.fi = mod, mod.funcs[fi], fi
        self.maxs, self.live = info
        self.stack_limit = stack_limit
        self.w = []
        self.labels, self.fix, self.callfix = {}, [], []
        self.regfix, self.tabfix, self.rtfix = [], [], []
        self.n = 0
        self.TRAP, self.EPI = self.lab(), self.lab()

    # ---- plumbing
    def e(self, word): self.w.append(word & 0xFFFFFFFF)
    def lab(self):
        self.n += 1
        return self.n
    def bind(self, l): self.labels[l] = len(self.w)
    def j(self, l):
        self.fix.append((len(self.w), l)); self.e(J_(0, ZERO))
    def br(self, cc, ra, rb, l):
        """branch to l if ra cc rb: inverted short branch over a jal"""
        f3, sw = BR[INV[cc]]
        a, b = (rb, ra) if sw else (ra, rb)
        self.e(B_(8, b, a, f3)); self.j(l)
    def R(self, slot): return self.home[slot]

    def mov(self, rd, rs):
        if rd != rs: self.e(I_(0, rs, 0, rd, 0x13))            # addi rd, rs, 0

    def lit64(self, rd, v=0):
        """rd = 8-byte literal (patchable). Returns the word index of the literal."""
        self.e(0x17 | (rd << 7))                                 # auipc rd, 0
        self.e(I_(12, rd, 3, rd, 0x03))                          # ld rd, 12(rd)
        self.e(J_(12, ZERO))                                     # j +12
        v &= M64
        self.e(v & 0xFFFFFFFF); self.e(v >> 32)
        return len(self.w) - 2

    def mov_imm(self, rd, v):
        v = s64(v)
        if -2048 <= v < 2048:
            self.e(I_(v, ZERO, 0, rd, 0x13)); return
        if -2**31 <= v < 2**31:
            hi = ((v + 0x800) >> 12) & 0xFFFFF
            lo = v - (s64(hi << 12) if hi < 0x80000 else s64((hi << 12) | ~0xFFFFFFFF))
            lo = ((v - ((((v + 0x800) >> 12)) << 12)))
            self.e((hi << 12) | (rd << 7) | 0x37)               # lui
            self.e(I_(lo, rd, 0, rd, 0x1B))                     # addiw
            return
        self.lit64(rd, v)

    def val(self, o, scratch):
        if o[0] == 'r': return self.R(o[1])
        if o[1] == 0: return ZERO
        self.mov_imm(scratch, o[1]); return scratch

    def load(self, rd, o):
        if o[0] == 'i': self.mov_imm(rd, o[1])
        else: self.mov(rd, self.R(o[1]))

    def zext32(self, rd, rs):
        self.e(I_(32, rs, 1, rd, 0x13)); self.e(I_(32, rd, 5, rd, 0x13))    # slli 32 ; srli 32

    # ---- arithmetic
    def falu(self, op, D, a, b):
        ra = self.val(a, T0)
        if op == 'itof':
            self.e(0xD2200053 | (ra << 15) | (7 << 12))                         # fcvt.d.l f0, ra
            self.e(0xE2000053 | D << 7); return                                 # fmv.x.d D, f0
        self.e(0xF2000053 | (ra << 15))                                         # fmv.d.x f0, ra
        if op == 'fsqrt':
            self.e(R_(0x2D, 0, 0, 7, 0, 0x53))
        elif op == 'ftoi':
            self.e(R_(0x51, 0, 0, 2, T0, 0x53))                                 # feq.d t0, f0, f0
            self.br('eq', T0, ZERO, self.TRAP)                                  # NaN
            self.e(0xC2201053 | (T0 << 7))                                      # fcvt.l.d t0, f0, rtz (saturates)
            self.e(I_(1, ZERO, 0, T1, 0x13)); self.e(I_(63, T1, 1, T1, 0x13))   # t1 = 1 << 63
            self.br('eq', T0, T1, self.TRAP)
            self.e(I_(-1, T1, 0, T1, 0x13))                                     # t1 = INT64_MAX
            self.br('eq', T0, T1, self.TRAP)
            self.mov(D, T0); return
        else:
            rb = self.val(b, T1)
            self.e(0xF2000053 | (rb << 15) | (1 << 7))                          # fmv.d.x f1, rb
            if op in ('fadd', 'fsub', 'fmul', 'fdiv'):
                self.e(R_({'fadd': 0x01, 'fsub': 0x05, 'fmul': 0x09, 'fdiv': 0x0D}[op], 1, 0, 7, 0, 0x53))
            else:
                self.e(R_(0x51, 1, 0, {'feq': 2, 'flt': 1, 'fle': 0}[op], D, 0x53)); return
        self.e(0xE2000053 | (D << 7))                                           # fmv.x.d D, f0

    def f32alu(self, op, D, a, b):
        ra = self.val(a, T0)
        if op == 'ftof32':
            self.e(0xF2000053 | (ra << 15))                                     # fmv.d.x f0
            self.e(R_(0x20, 1, 0, 7, 0, 0x53))                                  # fcvt.s.d f0, f0
        else:
            self.e(0xF0000053 | (ra << 15))                                     # fmv.w.x f0
        if op == 'f32tof':
            self.e(R_(0x21, 0, 0, 0, 0, 0x53))                                  # fcvt.d.s f0, f0
            self.e(0xE2000053 | (D << 7)); return
        if op == 'f32sqrt':
            self.e(R_(0x2C, 0, 0, 7, 0, 0x53))
        elif op != 'ftof32':
            rb = self.val(b, T1)
            self.e(0xF0000053 | (rb << 15) | (1 << 7))
            self.e(R_({'f32add': 0x00, 'f32sub': 0x04, 'f32mul': 0x08, 'f32div': 0x0C}[op], 1, 0, 7, 0, 0x53))
        self.e(0xE0000053 | (D << 7))                                           # fmv.x.w D, f0 (sign-extends)
        self.zext32(D, D)

    def alu(self, op, d, a, b):
        D = self.R(d)
        key = {'and': 'and_', 'or': 'or_'}.get(op, op)
        if op in ('fadd', 'fsub', 'fmul', 'fdiv', 'fsqrt', 'itof', 'ftoi', 'feq', 'flt', 'fle'):
            return self.falu(op, D, a, b)
        if op in ('f32add', 'f32sub', 'f32mul', 'f32div', 'f32sqrt', 'ftof32', 'f32tof'):
            return self.f32alu(op, D, a, b)
        if op in ('div', 'rem', 'udiv', 'urem'):
            rb = self.val(b, T1)
            self.br('eq', rb, ZERO, self.TRAP)
            ra = self.val(a, T0)
            f7, f3 = ALU_R[op]
            self.e(R_(f7, rb, ra, f3, D, 0x33)); return             # RISC-V: MIN/-1 = MIN, rem 0: the P rule
        if op == 'and' and b[0] == 'i' and b[1] == 0xFFFFFFFF:
            self.zext32(D, self.val(a, T0)); return
        if op in ('rotl', 'rotr', 'rotl32', 'rotr32'):
            self.load(T2, a); self.load(T1, b)
            wide = op in ('rotl', 'rotr')
            first, second = (1, 5) if op.startswith('rotl') else (5, 1)          # sll/srl order
            opc = 0x33 if wide else 0x3B
            self.e(R_(0, T1, T2, first, T0, opc))
            self.e(R_(0x20, T1, ZERO, 0, T1, 0x33))                              # t1 = -b
            self.e(R_(0, T1, T2, second, T1, opc))
            self.e(R_(0, T1, T0, 6, D, 0x33))                                    # or
            if not wide: self.zext32(D, D)
            return
        if op in ('bswap32', 'bswap64'):
            n = 4 if op == 'bswap32' else 8
            self.load(T2, a)
            self.mov(T0, ZERO)
            for i in range(n):
                self.e(I_(8 * i, T2, 5, T1, 0x13) if i else I_(0, T2, 0, T1, 0x13))   # srli t1, t2, 8i
                self.e(I_(0xFF, T1, 7, T1, 0x13))                                      # andi 255
                sh = 8 * (n - 1 - i)
                if sh: self.e(I_(sh, T1, 1, T1, 0x13))                                 # slli
                self.e(R_(0, T1, T0, 6, T0, 0x33))                                     # or
            self.mov(D, T0); return
        if op == 'popcnt':
            self.load(T2, a)
            consts = (0x5555555555555555, 0x3333333333333333, 0x0F0F0F0F0F0F0F0F, 0x0101010101010101)
            self.e(I_(1, T2, 5, T0, 0x13)); self.mov_imm(T1, consts[0]); self.e(R_(0, T1, T0, 7, T0, 0x33))
            self.e(R_(0x20, T0, T2, 0, T2, 0x33))                                # x -= (x>>1)&m1
            self.mov_imm(T1, consts[1])
            self.e(R_(0, T1, T2, 7, T0, 0x33)); self.e(I_(2, T2, 5, T2, 0x13)); self.e(R_(0, T1, T2, 7, T2, 0x33))
            self.e(R_(0, T2, T0, 0, T2, 0x33))                                   # x = (x&m2) + ((x>>2)&m2)
            self.e(I_(4, T2, 5, T0, 0x13)); self.e(R_(0, T0, T2, 0, T2, 0x33))
            self.mov_imm(T1, consts[2]); self.e(R_(0, T1, T2, 7, T2, 0x33))
            self.mov_imm(T1, consts[3]); self.e(R_(1, T1, T2, 0, T2, 0x33))      # mul
            self.e(I_(56, T2, 5, D, 0x13)); return
        if op in ('shl', 'shr', 'sar') and b[0] == 'i':
            ra = self.val(a, T0); k = b[1] & 63
            f3 = 1 if op == 'shl' else 5
            imm = k | (0x400 if op == 'sar' else 0)
            self.e(I_(imm, ra, f3, D, 0x13)); return
        if op in ALU_I and b[0] == 'i' and -2048 <= s64(b[1]) < 2048:
            ra = self.val(a, T0)
            self.e(I_(s64(b[1]), ra, ALU_I[key], D, 0x13)); return
        if op == 'sub' and b[0] == 'i' and -2047 <= s64(b[1]) <= 2048:
            ra = self.val(a, T0)
            self.e(I_(-s64(b[1]), ra, 0, D, 0x13)); return
        ra = self.val(a, T0); rb = self.val(b, T1)
        f7, f3 = ALU_R[key]
        self.e(R_(f7, rb, ra, f3, D, 0x33))

    # ---- memory
    def bounds(self, bs, idx, w):
        ln = self.R(bs + 1)
        k = {1: 0, 2: 1, 4: 2, 8: 3}[w]
        ri = self.val(idx, T1)
        if k:
            self.e(I_(k, ln, 5, T0, 0x13)); lim = T0                  # srli t0, len, k
        else:
            lim = ln
        self.br('uge', ri, lim, self.TRAP)
        return ri

    def addr(self, base, ri, k):
        if k:
            self.e(I_(k, ri, 1, T0, 0x13)); self.e(R_(0, T0, base, 0, T0, 0x33))
        else:
            self.e(R_(0, ri, base, 0, T0, 0x33))
        return T0

    # ---- calls
    def push(self, r):
        self.e(I_(-16, SP, 0, SP, 0x13)); self.e(S_(0, r, SP, 3))
    def pop(self, r):
        self.e(I_(0, SP, 3, r, 0x03)); self.e(I_(16, SP, 0, SP, 0x13))

    def save_live(self, idx):
        saved = sorted(s_ for s_ in self.live[idx] if self.home.get(s_) in CALLER and s_ in self.saves[idx])
        for s_ in saved: self.push(self.R(s_))
        return saved

    def restore_and_result(self, saved, d):
        self.mov(T0, 10)
        for s_ in reversed(saved): self.pop(self.R(s_))
        if d is not None: self.mov(self.R(d), T0)

    def move_args(self, flat, regs=None):
        regs = regs or [10 + j for j in range(len(flat))]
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

    def call(self, ins, idx):
        _, ti, d, args = ins
        saved = self.save_live(idx)
        self.move_args(self.flat(args, self.mod.funcs[ti].params))
        self.callfix.append((len(self.w), ti)); self.e(J_(0, RA))       # jal ra, fn
        self.restore_and_result(saved, d)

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
            self.br('uge', T0, T1, self.TRAP)
            self.tabfix.append((len(self.w), si))
            self.e(0x17 | (T1 << 7)); self.e(I_(0, T1, 0, T1, 0x13))           # auipc t1 + addi t1 -> table
            self.e(I_(2, T0, 1, T0, 0x13)); self.e(R_(0, T0, T1, 0, T0, 0x33))  # t0 = t1 + h*4
            self.e(I_(0, T0, 2, T0, 0x03))                                       # lw t0, 0(t0)
            self.e(R_(0, T0, T1, 0, T1, 0x33))                                   # t1 = target
            saved = self.save_live(idx)
            self.move_args(self.flat(args, self.mod.sigs[si].params))
            self.e(I_(0, T1, 0, RA, 0x67))                                       # jalr ra, 0(t1)
            self.restore_and_result(saved, d)
        elif k == 'atom':
            _, op, d, bs, ix, a_, c_ = ins
            ri = self.bounds(bs, ix, 8)
            ad = self.addr(self.R(bs), ri, 3)
            self.e(I_(7, ad, 7, T1, 0x13)); self.br('ne', T1, ZERO, self.TRAP)  # aligned?
            AMO = lambda f5, rd, rs2: self.e((f5 << 27) | (3 << 25) | (rs2 << 20) | (T0 << 15) | (3 << 12) | (rd << 7) | 0x2F)
            if op == 'aload':
                AMO(0x08, self.R(d), ZERO)                                       # amoor.d.aqrl d, zero, (t0)
            elif op == 'astore':
                AMO(0x01, ZERO, self.val(a_, T1))                                # amoswap.d.aqrl zero, v, (t0)
            elif op == 'aadd':
                AMO(0x00, self.R(d), self.val(a_, T1))
            elif op == 'axchg':
                AMO(0x01, self.R(d), self.val(a_, T1))
            else:
                self.load(T1, a_); self.push(T1)                                 # expected lives on the stack
                self.load(T2, c_)
                D = self.R(d)
                top, done = len(self.w), self.lab()
                self.e(I_(0, SP, 3, T1, 0x03))                                   # ld t1, 0(sp)
                self.e((0x02 << 27) | (3 << 25) | (T0 << 15) | (3 << 12) | (D << 7) | 0x2F)   # lr.d.aqrl D, (t0)
                self.br('ne', D, T1, done)
                self.e((0x03 << 27) | (1 << 25) | (T2 << 20) | (T0 << 15) | (3 << 12) | (T1 << 7) | 0x2F)  # sc.d.rl t1, t2, (t0)
                here = len(self.w)
                self.e(B_((top - here) * 4, ZERO, T1, 1))                        # bnez t1, top
                self.bind(done)
                self.e(I_(16, SP, 0, SP, 0x13))
        elif k == 'io':
            raise PError("port I/O exists only on x86; on RISC-V use an mmio region")
        elif k == 'sys':
            _, op, d = ins
            if op == 'rdtsc': self.e(0xC0102073 | (self.R(d) << 7))             # rdtime
            else: self.e({'pause': 0x0100000F, 'fence': 0x0330000F, 'cli': 0x10017073, 'sti': 0x10016073, 'hlt': 0x10500073}[op])
        elif k == 'scall':
            _, d, args = ins
            self.load(T2, args[0])
            saved = self.save_live(idx)
            self.move_args([x for o in args[1:] for x in ([('r', self.R(o[1])), ('r', self.R(o[1] + 1))] if o[0] == 'b' else self.flat([o], ['i']))])
            self.mov(17, T2)
            self.e(0x00000073)                                                    # ecall
            self.restore_and_result(saved, d)
        elif k == 'vec':
            _, op, d, bufs, x = ins
            saved = self.save_live(idx)
            fl = []
            for b_ in bufs: fl += [('r', self.R(b_)), ('r', self.R(b_ + 1))]
            if x is not None: fl += self.flat([x], ['i'])
            self.move_args(fl)
            self.rtfix.append((len(self.w), op)); self.e(J_(0, RA))
            self.restore_and_result(saved, d)
            if d is None:
                self.br('ne', T0, ZERO, self.TRAP)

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
        self.home = {i: 10 + i for i in range(nparam)}
        has_call = any(i[0] in ('call', 'callh', 'icall', 'scall', 'vec') for i in body)
        free = [r for r in CALLER + CALLEE if r not in self.home.values()]
        free.sort(key=(lambda r: r in CALLER) if has_call else (lambda r: r not in CALLER))
        for sl in sorted((s_ for s_ in slots if s_ >= nparam), key=lambda s_: (-weight.get(s_, 0), s_)):
            if not free: raise PError(f"fn {f.name}: out of registers")
            self.home[sl] = free.pop(0)

    def gen(self):
        f, body = self.f, self.f.body
        self.saves, self.nochk = analyse(self.mod, f)
        self.allocate()
        blocks = []
        has_call = any(i[0] in ('call', 'icall', 'vec') for i in body)
        for i, ins in enumerate(body):
            k = ins[0]
            if k == 'set':
                self.load(self.R(ins[1]), ins[2])
            elif k == 'alu':
                self.alu(ins[1], ins[2], ins[3], ins[4])
            elif k == 'ld':
                _, w, d, bs, ix = ins
                kk = {8: 0, 16: 1, 32: 2, 64: 3}[w]
                ri = self.val(ix, T1) if i in self.nochk else self.bounds(bs, ix, w // 8)
                ad = self.addr(self.R(bs), ri, kk)
                self.e(I_(0, ad, {8: 4, 16: 5, 32: 6, 64: 3}[w], self.R(d), 0x03))   # lbu lhu lwu ld
            elif k == 'st':
                _, w, bs, ix, v = ins
                kk = {8: 0, 16: 1, 32: 2, 64: 3}[w]
                ri = self.val(ix, T1) if i in self.nochk else self.bounds(bs, ix, w // 8)
                ad = self.addr(self.R(bs), ri, kk)
                rv = self.val(v, T1)
                self.e(S_(0, rv, ad, kk))
            elif k == 'len':
                self.mov(self.R(ins[1]), self.R(ins[2] + 1))
            elif k == 'slice':
                _, d, bs, off, n = ins
                P, L = self.R(bs), self.R(bs + 1)
                ro = self.val(off, T1)
                self.br('ult', L, ro, self.TRAP)                                  # off > len
                self.e(R_(0x20, ro, L, 0, T0, 0x33))                              # t0 = len - off
                rn = self.val(n, T2)
                self.br('ugt', rn, T0, self.TRAP)                                 # n > len - off
                self.e(R_(0, ro, P, 0, T0, 0x33))                                 # t0 = ptr + off
                self.load(self.R(d + 1), n)
                self.mov(self.R(d), T0)
            elif k == 'call':
                self.call(ins, i)
            elif k == 'callh':
                raise PError("host calls are not supported by the RISC-V backend yet")
            elif k in ('region', 'icall', 'atom', 'io', 'sys', 'scall', 'vec'):
                self.p7(ins, i)
            elif k == 'loop':
                top, end = self.lab(), self.lab(); self.bind(top); blocks.append(['loop', top, end])
            elif k == 'if':
                els = self.lab()
                ra = self.val(ins[2], T0); rb = self.val(ins[3], T1)
                self.br(INV[ins[1]], ra, rb, els)
                blocks.append(['if', els, None])
            elif k == 'else':
                bl = blocks[-1]; bl[2] = self.lab(); self.j(bl[2]); self.bind(bl[1]); bl[1] = None
            elif k == 'end':
                bl = blocks.pop()
                if bl[0] == 'loop':
                    self.j(bl[1]); self.bind(bl[2])
                else:
                    if bl[1] is not None: self.bind(bl[1])
                    if bl[2] is not None: self.bind(bl[2])
            elif k in ('break', 'cont'):
                lp = [x for x in blocks if x[0] == 'loop'][-1]
                self.j(lp[2] if k == 'break' else lp[1])
            elif k == 'assert':
                ra = self.val(ins[2], T0); rb = self.val(ins[3], T1)
                self.br(INV[ins[1]], ra, rb, self.TRAP)
            elif k == 'ret':
                if ins[1] is not None: self.load(10, ins[1])
                if i != len(body) - 1: self.j(self.EPI)
            elif k == 'trap':
                self.j(self.TRAP)
        self.bind(self.EPI)
        used = sorted({r for r in self.home.values() if r in CALLEE})
        saves = used + ([RA] if has_call else [])
        for r in reversed(saves): self.pop(r)
        self.e(0x00008067)                                                        # ret
        self.bind(self.TRAP)
        self.e(0x00100073)                                                        # ebreak
        pro = []
        for r in saves:
            pro += [I_(-16, SP, 0, SP, 0x13), S_(0, r, SP, 3)]
        self.limit_at = None
        if has_call:
            pro += [0x17 | (T0 << 7), I_(12, T0, 3, T0, 0x03), J_(12, ZERO), 0, 0]  # t0 = stack limit literal
            self.limit_at = len(pro) - 2
            # bltu sp, t0 -> trap: inverted bgeu sp, t0, +8 ; jal trap
            pro.append(B_(8, T0, SP, 7))
            here = len(pro)
            pro.append(('jtrap',))
        n = len(pro)
        out = []
        for x in pro:
            if isinstance(x, tuple):
                out.append(J_((n + self.labels[self.TRAP] - len(out)) * 4, ZERO))
            else:
                out.append(x)
        for at, l in self.fix:
            self.w[at] = J_((self.labels[l] - at) * 4, self.w[at] >> 7 & 0x1F)
        self.callfix = [(at + n, t) for at, t in self.callfix]
        self.regfix = [(at + n, t) for at, t in self.regfix]
        self.tabfix = [(at + n, t) for at, t in self.tabfix]
        self.rtfix = [(at + n, t) for at, t in self.rtfix]
        return out + self.w


def compile_module(mod, info, stack_limit=0):
    """Returns (code bytes, {fn name: byte offset}). compile_module.patches: byte offsets of 8-byte stack-limit literals;
    compile_module.regions: [(byte offset of an 8-byte address literal, region index)]."""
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
        blob, rt_offs = prt.blob('riscv64')
        rt_base = len(words)
        words += list(struct.unpack(f'<{len(blob) // 4}I', blob))
    for g, base in gens:
        for at, t in g.callfix:
            words[base + at] = J_((offs[t] - (base + at)) * 4, RA)
        for at, si in g.tabfix:
            off = (tables[si] - (base + at)) * 4
            hi = ((off + 0x800) >> 12) & 0xFFFFF
            lo = off - (((off + 0x800) >> 12) << 12)
            words[base + at] = 0x17 | (T1 << 7) | (hi << 12)
            words[base + at + 1] = I_(lo, T1, 0, T1, 0x13)
        for at, op in g.rtfix:
            words[base + at] = J_((rt_base + rt_offs[op] // 4 - (base + at)) * 4, RA)
    compile_module.patches = [4 * (base + g.limit_at) for g, base in gens if g.limit_at is not None]
    compile_module.regions = [(4 * (base + at), ri) for g, base in gens for at, ri in g.regfix]
    return struct.pack(f'<{len(words)}I', *words), {f.name: 4 * o for f, o in zip(mod.funcs, offs)}
