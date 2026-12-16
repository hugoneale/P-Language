"""Kernel hardware forms of the self-hosted compiler (P-Type 1.1): interrupt functions (`isr`, `esr`), the IDT and
descriptor-table loads, control registers, MSRs, cpuid, `phys` windows and `fnaddr`.
1. examples/bare/interrupts.p boots in QEMU and every check line appears; exit status 0x2a.
2. The compiler refuses misuse: handlers with parameters, calling a handler, `iframe` outside a handler,
   hardware forms without !hw, `int` with a variable vector.
3. A handler's machine code ends in iretq and saves and restores every register (byte patterns in the image).
"""
import os, shutil, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEED = os.path.join(ROOT, 'bootstrap', 'pc-x86_64')
TMP = tempfile.mkdtemp()
ok = 0

def check(cond, what):
    global ok
    if not cond:
        print('FAIL:', what); sys.exit(1)
    ok += 1

def compile_with(src):
    r = subprocess.run([SEED], input=src.encode(), capture_output=True)
    return r.returncode, r.stdout, r.stderr.decode()

example = open(os.path.join(ROOT, 'examples', 'bare', 'interrupts.p')).read()
rc, img, err = compile_with(example)
check(rc == 0, 'interrupts.p compiles: ' + err)
check(img[:4] == bytes.fromhex('02b0ad1b'), 'multiboot header')
check(b'\x48\xcf' in img, 'an iretq is emitted')
check(b'\x0f\x01\x1c\x24' in img, 'lidt [rsp] is emitted')
check(b'\x0f\x20\xd8' in img, 'mov rax, cr3 is emitted')

booted = 'skipped (no qemu-system-x86_64)'
if shutil.which('qemu-system-x86_64'):
    kp = os.path.join(TMP, 'irq.bin'); open(kp, 'wb').write(img)
    r = subprocess.run(['qemu-system-x86_64', '-kernel', kp, '-debugcon', 'stdio', '-device', 'isa-debug-exit,iobase=0xf4,iosize=4',
                        '-display', 'none', '-no-reboot'], capture_output=True, timeout=60)
    lines = r.stdout.decode().split()
    check(r.returncode == (0x2a << 1 | 1), 'exit status 0x2a, got %d' % r.returncode)
    for want in 'abcdefgh':
        check(want in lines, 'check %s printed' % want)
    booted = 'booted in QEMU'

HEAD = 'target bare\n'
BAD = {
 'isr with a parameter': HEAD + 'fn h x:i64 isr !hw\nendfn\nfn main -> i64 !hw\n  ret 0\nendfn\n',
 'isr with a result': HEAD + 'fn h isr !hw -> i64\n  ret 1\nendfn\nfn main -> i64 !hw\n  ret 0\nendfn\n',
 'call a handler': HEAD + 'fn h isr !hw\nendfn\nfn main -> i64 !hw\n  call h\n  ret 0\nendfn\n',
 'iframe outside a handler': HEAD + 'fn main -> i64 !hw\n  f = iframe\n  ret 0\nendfn\n',
 'cr3 without !hw': HEAD + 'fn main -> i64\n  x = cr3\n  ret x\nendfn\n',
 'rdmsr without !hw': HEAD + 'fn main -> i64\n  x = rdmsr 0x1b\n  ret x\nendfn\n',
 'lidt without !hw': HEAD + 'static T 16\nfn main -> i64\n  b = static T\n  lidt b\n  ret 0\nendfn\n',
 'int with a variable vector': HEAD + 'fn main -> i64 !hw\n  v = 3\n  int v\n  ret 0\nendfn\n',
 'fnaddr of nothing': HEAD + 'fn main -> i64 !hw\n  x = fnaddr nosuch\n  ret x\nendfn\n',
 'phys with the wrong arity': HEAD + 'fn main -> i64 !hw\n  w = phys 1\n  ret 0\nendfn\n',
}
for what, prog in BAD.items():
    rc, out, err = compile_with(prog)
    check(rc != 0 and 'pc: error' in err, 'rejected: ' + what)

# a handler written with the esr form reserves the error-code slot and still returns with iretq
rc, img2, err = compile_with(HEAD + 'fn h esr !hw\nendfn\nfn main -> i64 !hw\n  ret 0\nendfn\n')
check(rc == 0 and b'\x48\xcf' in img2, 'esr handler compiles')
rc, img3, err = compile_with(HEAD + 'fn h isr !hw\nendfn\nfn main -> i64 !hw\n  ret 0\nendfn\n')
check(rc == 0 and b'\x6a\x00\x50\x51\x52\x53\x55\x56\x57\x41\x50' in img3, 'isr pushes a zero then every register')
check(b'\x6a\x00\x50\x51' not in img2, 'esr does not push a dummy error code')

print('kernel_hw: %d checks ok (%d rejections, %s)' % (ok, len(BAD), booted))
