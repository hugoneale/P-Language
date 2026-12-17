"""Bare-metal AArch64 image builder (`p build FILE -o OUT --target aarch64-bare`).

Turns a verified module into a flat kernel image that QEMU's `virt` machine (or any loader that follows the Linux
arm64 boot protocol: x0 = device tree) can start with `-kernel`. There is no assembler, linker or linker script: the
boot stub, the exception vectors and the image header are generated here, the same way the self-hosted x86-64 `pc`
generates its multiboot stub for `target bare`.

Image layout (load address IMG_BASE = RAM base + 0x80000, the Image text_offset):

    +0x0000  arm64 Image header (64 bytes, `b stub` first)
    +0x0040  boot stub: drop EL2 to EL1 if needed, FP/SIMD on, stack, VBAR_EL1, zero statics, remember x0, bl main
    +0x0400  8-byte cell with the x0 the loader passed (the device tree address): `x = bootarg`
    +0x0800  exception vector table (16 entries x 0x80, as the architecture wants, 2 KiB aligned)
    +0x1000  common exception path: save a 288-byte frame on the stack, call exc_handler, restore, eret
    +0x2000  program code (every P-Type function, no padding between them)
    after    statics (zeroed by the stub, 16-byte aligned, in declaration order), then the boot stack

Exception frame (what `exc_handler frame kind` receives; 36 words at `frame`):
    words 0-30 x0..x30, 31 ELR_EL1, 32 SPSR_EL1, 33 ESR_EL1, 34 FAR_EL1, 35 SP_EL0.
`kind` is the vector index 0-15 (4 = current EL / SPx synchronous, 5 = IRQ, 6 = FIQ, 7 = SError, 8-11 lower EL
AArch64, 12-15 lower EL AArch32). The handler returns the address of the frame to resume: normally its argument,
or another thread's saved frame, which is how the NeOS scheduler switches context (no assembly in the kernel).

Hardware forms of the language (`mrs`, `msr`, `phys`, `fnaddr`, ...) are in docs/COMPILER-INTERNALS.md.
"""
import struct
from pcore import PError, sysreg_code
import pa64

RAM_BASE = 0x40000000
TEXT_OFFSET = 0x80000
IMG_BASE = RAM_BASE + TEXT_OFFSET
STUB_OFF, CELL_OFF, VEC_OFF, COMMON_OFF, CODE_OFF = 0x40, 0x400, 0x800, 0x1000, 0x2000
FRAME = 288
STACK = 0x10000


class Asm:
    """just enough of an AArch64 assembler for the stub and the exception path"""
    def __init__(self, base):
        self.base, self.w, self.labels, self.fix = base, [], {}, []

    def pc(self):
        return self.base + 4 * len(self.w)

    def e(self, word):
        self.w.append(word & 0xFFFFFFFF)

    def label(self, name):
        self.labels[name] = len(self.w)

    def mov_imm(self, rd, v):
        v &= (1 << 64) - 1
        first = True
        for hw in range(4):
            part = (v >> (16 * hw)) & 0xFFFF
            if part == 0 and not (first and hw == 3):
                continue
            self.e((0xD2800000 if first else 0xF2800000) | (hw << 21) | (part << 5) | rd)
            first = False

    def b(self, target):
        self.fix.append((len(self.w), target, 'b')); self.e(0x14000000)

    def bl_abs(self, addr):
        self.e(0x94000000 | (((addr - self.pc()) >> 2) & 0x3FFFFFF))

    def bcond(self, cc, target):
        self.fix.append((len(self.w), target, 'c')); self.e(0x54000000 | cc)

    def adr(self, rd, target):
        self.fix.append((len(self.w), target, 'a')); self.e(0x10000000 | rd)

    def mrs(self, rt, name): self.e(0xD5300000 | sysreg_code(name) | rt)
    def msr(self, name, rt): self.e(0xD5100000 | sysreg_code(name) | rt)

    def resolve(self):
        for at, t, kind in self.fix:
            off = self.labels[t] - at
            if kind == 'b': self.w[at] |= off & 0x3FFFFFF
            elif kind == 'c': self.w[at] |= (off & 0x7FFFF) << 5
            else: self.w[at] |= ((off & 3) << 29) | (((off >> 2) & 0x7FFFF) << 5)   # adr, +-1 MiB
        return struct.pack(f'<{len(self.w)}I', *self.w)


def stp(rt, rt2, rn, off): return 0xA9000000 | (((off // 8) & 0x7F) << 15) | (rt2 << 10) | (rn << 5) | rt
def ldp(rt, rt2, rn, off): return 0xA9400000 | (((off // 8) & 0x7F) << 15) | (rt2 << 10) | (rn << 5) | rt
def str_(rt, rn, off): return 0xF9000000 | ((off // 8) << 10) | (rn << 5) | rt
def ldr_(rt, rn, off): return 0xF9400000 | ((off // 8) << 10) | (rn << 5) | rt


def build(mod, info, exc='exc_handler', entry='main'):
    """Returns (image bytes, symbol map {name: address}, layout dict)."""
    code, offs = pa64.compile_module(mod, info, stack_limit=0)
    symbols, regions = list(pa64.compile_module.symbols), list(pa64.compile_module.regions)
    if entry not in offs:
        raise PError(f"bare image: no fn {entry}")
    code_end = IMG_BASE + CODE_OFF + len(code)
    # statics follow the code, mmio regions keep their physical base
    cur = (code_end + 0xFFF) & ~0xFFF
    data_start, addr_of = cur, {}
    for ri, r in enumerate(mod.regions):
        if r.kind == 'static':
            addr_of[ri] = cur
            cur = (cur + r.size + 15) & ~15
        else:
            addr_of[ri] = r.base
    data_end = (cur + 15) & ~15
    stack_top = data_end + STACK
    dataend = (stack_top + 0xFFF) & ~0xFFF
    cell = IMG_BASE + CELL_OFF
    img = bytearray(code)
    fn_addr = {n: IMG_BASE + CODE_OFF + o for n, o in offs.items()}
    for at, ri in regions:
        img[at:at + 8] = struct.pack('<Q', addr_of[ri])
    for at, key in symbols:
        v = {'dataend': dataend, 'codeend': data_start, 'bootarg': cell}.get(key[0]) if key[0] != 'fn' else fn_addr[mod.funcs[key[1]].name]
        img[at:at + 8] = struct.pack('<Q', v)
    # ---- boot stub
    a = Asm(IMG_BASE + STUB_OFF)
    a.e(0xAA0003E0 | 19)                                      # mov x19, x0 (device tree)
    a.mrs(1, 'currentel')
    a.e(0xF1000000 | (8 << 10) | (1 << 5) | 31)               # cmp x1, #8 (EL2?)
    a.bcond(1, 'el1')                                         # b.ne el1
    a.mov_imm(1, 1 << 31); a.msr('hcr_el2', 1)                # EL1 runs AArch64
    a.mov_imm(1, 0x3C5); a.e(0xD51C4001)                      # spsr_el2 = EL1h, DAIF masked  (msr spsr_el2, x1)
    a.adr(1, 'el1'); a.e(0xD51C4021)                          # elr_el2 = el1                 (msr elr_el2, x1)
    a.e(0xD69F03E0)                                           # eret
    a.label('el1')
    a.mov_imm(1, 3 << 20); a.msr('cpacr_el1', 1); a.e(0xD5033FDF)   # FP/SIMD on, isb
    a.mov_imm(1, stack_top); a.e(0x9100003F)                   # mov sp, x1
    a.mov_imm(1, IMG_BASE + VEC_OFF); a.msr('vbar_el1', 1); a.e(0xD5033FDF)
    a.mov_imm(1, data_start); a.mov_imm(2, data_end)
    a.label('zero'); a.e(0xA8810000 | (31 << 10) | (1 << 5) | 31)   # stp xzr, xzr, [x1], #16
    a.e(0xEB000000 | (2 << 16) | (1 << 5) | 31)               # cmp x1, x2
    a.bcond(3, 'zero')                                        # b.lo zero
    a.mov_imm(1, cell); a.e(str_(19, 1, 0))                   # remember the device tree address
    a.bl_abs(fn_addr[entry])
    a.label('hang'); a.e(0xD503207F); a.b('hang')             # wfi; b hang
    stub = a.resolve()
    assert len(stub) <= CELL_OFF - STUB_OFF, "boot stub too large"
    # ---- common exception path
    c = Asm(IMG_BASE + COMMON_OFF)
    for r in range(2, 30, 2): c.e(stp(r, r + 1, 31, 8 * r))
    c.e(str_(30, 31, 240))
    c.mrs(2, 'elr_el1'); c.mrs(3, 'spsr_el1'); c.e(stp(2, 3, 31, 248))
    c.mrs(2, 'esr_el1'); c.mrs(3, 'far_el1'); c.e(stp(2, 3, 31, 264))
    c.mrs(2, 'sp_el0'); c.e(str_(2, 31, 280))
    c.e(0x910003E0)                                           # mov x0, sp
    if exc in fn_addr: c.bl_abs(fn_addr[exc])
    else: c.label('spin'); c.b('spin')
    c.e(0x9100001F)                                           # mov sp, x0
    c.e(ldr_(2, 31, 280)); c.msr('sp_el0', 2)
    c.e(ldp(2, 3, 31, 248)); c.msr('elr_el1', 2); c.msr('spsr_el1', 3)
    for r in range(2, 30, 2): c.e(ldp(r, r + 1, 31, 8 * r))
    c.e(ldr_(30, 31, 240))
    c.e(ldp(0, 1, 31, 0))
    c.e(0x910003FF | (FRAME << 10))                           # add sp, sp, #288
    c.e(0xD69F03E0)                                           # eret
    common = c.resolve()
    assert len(common) <= CODE_OFF - COMMON_OFF
    # ---- vectors
    vec = bytearray()
    for k in range(16):
        v = Asm(IMG_BASE + VEC_OFF + 0x80 * k)
        v.e(0xD1000000 | (FRAME << 10) | (31 << 5) | 31)      # sub sp, sp, #288
        v.e(stp(0, 1, 31, 0))
        v.e(0xD2800000 | (k << 5) | 1)                        # mov x1, #k
        v.e(0x14000000 | (((IMG_BASE + COMMON_OFF - v.pc()) >> 2) & 0x3FFFFFF))
        vec += v.resolve().ljust(0x80, b'\0')
    total = (CODE_OFF + len(code))
    out = bytearray(total)
    hdr = struct.pack('<IIQQQQQQII', 0x14000000 | (STUB_OFF >> 2), 0xD503201F, TEXT_OFFSET, dataend - IMG_BASE, 0, 0, 0, 0, 0x644D5241, 0)
    out[0:64] = hdr
    out[STUB_OFF:STUB_OFF + len(stub)] = stub
    out[VEC_OFF:VEC_OFF + len(vec)] = vec
    out[COMMON_OFF:COMMON_OFF + len(common)] = common
    out[CODE_OFF:] = img
    layout = dict(base=IMG_BASE, code=IMG_BASE + CODE_OFF, code_end=code_end, data_start=data_start, data_end=data_end,
                  stack_top=stack_top, dataend=dataend, regions={mod.regions[ri].name: v for ri, v in addr_of.items()})
    return bytes(out), fn_addr, layout
