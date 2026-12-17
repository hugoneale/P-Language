"""P-Type 1.2 compiler forms for SMP and user space (self-hosted `pc`):
1. Atomics (`aload`, `astore`, `aadd`, `axchg`, `acas`) compile and give the reference results, trap on a bad index or a
   misaligned address, and are refused with the wrong number of operands.
2. `target user` writes a flat NeOS user image: header (magic, sizes, bases), rip-relative stack check, `int 0x80`
   for `syscall`, an exit through syscall 0, and refuses misuse.
Atomics in a real SMP kernel (spinlocks across four CPUs) are tested in the NeOS repository (tests/test_smp.py).
"""
import os, struct, subprocess, sys, tempfile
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

def run(src):
    rc, out, err = compile_with(src)
    check(rc == 0, 'compiles: ' + err)
    p = os.path.join(TMP, 'a.out'); open(p, 'wb').write(out); os.chmod(p, 0o755)
    return subprocess.run([p], capture_output=True).returncode

# 1. atomics
ATOMS = """
static S 64
fn main -> i64 !os
  s = static S
  a = aadd s 0 5
  b = aadd s 0 7
  c = aload s 0
  astore s 1 100
  d = axchg s 1 9
  e = acas s 1 9 77
  f = acas s 1 9 55
  g = aload s 1
  x = mul c 1000000
  y = mul d 10000
  x = add x y
  y = mul g 100
  x = add x y
  x = add x a
  x = add x b
  x = add x e
  x = add x f
  ret x
endfn
"""
want = (12 * 1000000 + 100 * 10000 + 77 * 100 + 0 + 5 + 9 + 77) % 256
check(run(ATOMS) == want, 'atomics give the reference results')
SIGILL = -4
OOB = "static S 64\nfn main -> i64 !os\n  s = static S\n  x = aload s 8\n  ret x\nendfn\n"
check(run(OOB) == SIGILL, 'aload past the end traps')
MIS = "static S 64\nfn main -> i64 !os\n  s = static S\n  t = slice s 4 16\n  x = aload t 0\n  ret x\nendfn\n"
check(run(MIS) == SIGILL, 'aload at a misaligned address traps')
for what, body in {'aadd with too few operands': '  x = aadd s 0\n',
                   'acas with too few operands': '  x = acas s 0 1\n',
                   'astore with a result': '  x = astore s 0 1\n'}.items():
    rc, out, err = compile_with("static S 64\nfn main -> i64 !os\n  s = static S\n" + body + "  ret 0\nendfn\n")
    check(rc != 0 and 'pc: error' in err, 'rejected: ' + what)

# 2. user target
USER = """target user
static BUF 64
fn main -> i64 !os
  b = static BUF
  st64 b 0 7
  r = syscall 1 1 b 8
  ret 42
endfn
"""
rc, img, err = compile_with(USER)
check(rc == 0, 'user program compiles: ' + err)
magic, ver, csize, dsize, cbase, dbase = struct.unpack('<IIIIQQ', img[:32])
check(magic == 0x5253554e and ver == 1, 'header magic and version')
check(csize == len(img), 'header code size matches the file')
check(cbase == 0x8000000000 and dbase == 0x8000100000, 'code and data bases')
check(0 < dsize <= 0x1000, 'data size covers the statics')
check(b'\xcd\x80' in img, 'syscall is int 0x80')
check(b'\x0f\x05' not in img, 'no syscall instruction')
check(b'\x48\x89\x05' in img and b'\x48\x3b\x25' in img, 'stack limit is rip-relative')
check(b'\x48\x89\xc7\x31\xc0\xcd\x80\xeb\xfe' in img, 'main result goes to exit (syscall 0)')
rc, out, err = compile_with("target user\nfn main -> i64\n  r = syscall 1\n  ret r\nendfn\n")
check(rc != 0, 'syscall needs !os in user programs too')
rc, out, err = compile_with("fn a -> i64\n  ret 1\nendfn\ntarget user\nfn main -> i64\n  ret 1\nendfn\n")
check(rc != 0 and 'pc: error' in err, 'target must come first')
big = "target user\nstatic B 20000000\nfn main -> i64\n  ret 1\nendfn\n"
rc, out, err = compile_with(big)
check(rc != 0, 'more than 16 MiB of statics is refused')

# the same user program as a Linux program would use `syscall`: the plain target is unchanged
rc, lin, err = compile_with(USER.replace('target user\n', ''))
check(rc == 0 and b'\x0f\x05' in lin and lin[:4] == b'\x7fELF', 'without a target line the output is still a Linux ELF')

print('kernel_smp: %d checks ok (atomics, user target header and entry, rejections)' % ok)
