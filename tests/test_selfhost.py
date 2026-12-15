"""Self-hosting tests: the P-Type compiler written in P-Type (selfhost/pc.p).

1. The committed seed binary rebuilds itself byte for byte (fixpoint).
2. The Python reference toolchain, running pc.p, produces the same seed (so the seed is not a hidden blob).
3. Programs compiled by the seed agree with the reference VM (hand-written cases plus a random fuzz).
4. The seed rejects unsafe programs, and compiled programs trap on out-of-bounds access, division by zero and stack overflow.
"""
import os, random, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'compiler'))
import pcore, ppre

SEED = os.path.join(ROOT, 'bootstrap', 'pc-x86_64')
PC = os.path.join(ROOT, 'selfhost', 'pc.p')
TMP = tempfile.mkdtemp()
ok = 0

def check(cond, what):
    global ok
    if not cond:
        print('FAIL:', what); sys.exit(1)
    ok += 1

def compile_with(binary, src):
    r = subprocess.run([binary], input=src.encode(), capture_output=True)
    return r.returncode, r.stdout, r.stderr.decode()

def run_elf(elf, stdin=b''):
    path = os.path.join(TMP, 'a.out')
    with open(path, 'wb') as f: f.write(elf)
    os.chmod(path, 0o755)
    r = subprocess.run([path], input=stdin, capture_output=True, timeout=20)
    return r.returncode, r.stdout

WRAP = """
static OUTB 8
fn main -> i64 !os
  b = static OUTB
  r = call f
  st64 b 0 r
  syscall 1 1 b
  ret 0
endfn
"""

def vm(src, fn='f'):
    """Reference result of fn, or 'trap'."""
    mod = pcore.parse(src); pcore.verify(mod)
    try:
        return pcore.run_vm(mod, fn, [], fuel=2_000_000) & (2**64 - 1)
    except (pcore.PError, pcore.PTrap):
        return 'trap'

def native(src):
    """Result of f compiled by the seed, or 'trap' (SIGILL), or ('reject', message)."""
    rc, elf, err = compile_with(SEED, src + WRAP)
    if rc != 0: return ('reject', err)
    rc, out = run_elf(elf)
    if rc == -4: return 'trap'
    assert rc == 0 and len(out) == 8, (rc, out)
    return int.from_bytes(out, 'little')

def agree(body, what):
    a, b = vm(body + WRAP), native(body)
    check(a == b, '%s: VM %r, self-hosted %r' % (what, a, b))

# 1. fixpoint
src = open(PC).read()
seed = open(SEED, 'rb').read()
rc, out, err = compile_with(SEED, src)
check(rc == 0 and out == seed, 'seed compiles pc.p to itself (%d, %d vs %d bytes) %s' % (rc, len(out), len(seed), err))

# 2. the reference toolchain gives the same bytes
r = subprocess.run([sys.executable, os.path.join(ROOT, 'bin', 'p'), 'run', PC, 'main', '--target', 'x86_64'],
                   input=src.encode(), capture_output=True)
ref = r.stdout
if ref.endswith(b'0\n'): ref = ref[:-2]
check(ref == seed, 'Python reference running pc.p reproduces the seed')

# 3a. hand-written programs
CASES = {
 'arith': """
fn f -> i64
  a = 7
  b = -3
  c = mul a b
  d = div c 2
  e = rem c 4
  g = udiv c 3
  h = urem c 5
  x = xor d e
  x = add x g
  x = sub x h
  ret x
endfn""",
 'shifts_rot': """
fn f -> i64
  a = 0x8000000000000123
  b = shl a 4
  c = shr a 60
  d = sar a 60
  e = rotl a 8
  g = rotr a 8
  h = rotl32 0x80000001 1
  i = rotr32 0x80000001 1
  j = bswap32 0x11223344
  k = bswap64 0x0102030405060708
  m = popcnt a
  x = add b c
  x = xor x d
  x = add x e
  x = xor x g
  x = add x h
  x = xor x i
  x = add x j
  x = xor x k
  x = add x m
  ret x
endfn""",
 'div_edge': """
fn f -> i64
  m = 0x8000000000000000
  a = div m -1
  b = rem m -1
  c = div -7 2
  d = rem -7 2
  x = add a b
  x = add x c
  x = mul x d
  ret x
endfn""",
 'control': """
fn f -> i64
  s = 0
  for i 0 100
    r = rem i 3
    if eq r 0
      s = add s i
    else
      if ult r 2
        s = sub s 1
      else
        s = add s 2
      end
    end
    if gt s 1000
      break
    end
  end
  n = 0
  while lt n 50
    n = add n 7
  end
  loop
    n = sub n 1
    if le n 10
      break
    end
  end
  for j 10 0 -2
    s = add s j
  end
  x = mul s 1000
  x = add x n
  ret x
endfn""",
 'calls_bufs': """
const N 64
static B 512
fn fill b:buf n:i64
  for i 0 n
    v = mul i i
    st64 b i v
  end
endfn
fn sum b:buf -> i64
  s = 0
  n = len b
  n = shr n 3
  for i 0 n
    v = ld64 b i
    s = add s v
  end
  ret s
endfn
fn fib n:i64 -> i64
  if lt n 2
    ret n
  end
  a = sub n 1
  b = sub n 2
  x = call fib a
  y = call fib b
  r = add x y
  ret r
endfn
fn bytes b:buf -> i64
  st8 b 3 0x1ff
  st16 b 5 0x12345
  st32 b 3 0xdeadbeef
  a = ld8 b 3
  c = ld16 b 2
  d = ld32 b 1
  r = add a c
  r = add r d
  ret r
endfn
fn f -> i64
  b = static B
  call fill b N
  w = slice b 8 80
  s = call sum w
  t = call sum b
  q = call fib 20
  u = call bytes b
  x = add s t
  x = mul x 31
  x = add x q
  x = xor x u
  ret x
endfn""",
}
for name, body in CASES.items():
    agree(body, name)

# 3b. random straight-line and branching programs (VM vs self-hosted)
OPS = ['add', 'sub', 'mul', 'and', 'or', 'xor', 'shl', 'shr', 'sar', 'div', 'rem', 'udiv', 'urem', 'rotl', 'rotr', 'rotl32', 'rotr32']
UN = ['bswap32', 'bswap64', 'popcnt']
CC = ['eq', 'ne', 'lt', 'ge', 'le', 'gt', 'ult', 'uge', 'ule', 'ugt']
rng = random.Random(7)
def opnd(vs):
    if rng.random() < 0.3:
        return str(rng.choice([0, 1, -1, 2, 3, 63, 64, 255, -9223372036854775808, rng.randrange(-1000, 1000), rng.getrandbits(63)]))
    return rng.choice(vs)
def gen():
    vs = ['a', 'b', 'c', 'd']
    out = ['fn f -> i64'] + ['  %s = %d' % (v, rng.getrandbits(62) - 2**61) for v in vs]
    depth = 0
    for _ in range(rng.randrange(10, 40)):
        k = rng.random()
        if k < 0.1 and depth < 2:
            out.append('  ' * (depth + 1) + 'if %s %s %s' % (rng.choice(CC), rng.choice(vs), opnd(vs))); depth += 1
        elif k < 0.16 and depth < 2:
            out.append('  ' * (depth + 1) + 'for %s 0 %d' % ('ij'[depth], rng.randrange(1, 6))); depth += 1
        elif k < 0.24 and depth:
            depth -= 1; out.append('  ' * (depth + 1) + 'end')
        elif k < 0.3:
            out.append('  ' * (depth + 1) + '%s = %s %s' % (rng.choice(vs), rng.choice(UN), rng.choice(vs)))
        else:
            out.append('  ' * (depth + 1) + '%s = %s %s %s' % (rng.choice(vs), rng.choice(OPS), rng.choice(vs), opnd(vs)))
    while depth:
        depth -= 1; out.append('  ' * (depth + 1) + 'end')
    out += ['  x = xor a b', '  x = add x c', '  x = xor x d', '  ret x', 'endfn']
    return '\n'.join(out) + '\n'
NF = int(os.environ.get('FUZZ', '150'))
traps = 0
for i in range(NF):
    body = gen()
    a = vm(body + WRAP)
    traps += a == 'trap'
    agree(body, 'fuzz %d\n%s' % (i, body))

# 3c. output through syscalls, and reading stdin
echo = """
static IN 4096
fn main -> i64 !os
  b = static IN
  n = syscall 0 0 b
  w = slice b 0 n
  for i 0 n
    c = ld8 w i
    if uge c 97
      if ule c 122
        c = sub c 32
        st8 w i c
      end
    end
  end
  syscall 1 1 w
  ret n
endfn
"""
rc, elf, err = compile_with(SEED, echo)
rc, out = run_elf(elf, b'hello, p-type\n')
check(rc == 14 and out == b'HELLO, P-TYPE\n', 'stdin to stdout program: %r %r' % (rc, out))

# 4a. rejections: every one of these must fail to compile
BAD = {
 'syscall without !os': 'fn main -> i64\n  x = syscall 39\n  ret x\nendfn\n',
 'callee needs a capability the caller lacks': 'fn g -> i64 !os\n  ret 1\nendfn\nfn main -> i64\n  x = call g\n  ret x\nendfn\n',
 'unknown function': 'fn main -> i64\n  x = call nope\n  ret x\nendfn\n',
 'wrong arity': 'fn g a:i64 -> i64\n  ret a\nendfn\nfn main -> i64\n  x = call g 1 2\n  ret x\nendfn\n',
 'buf used as integer': 'static S 8\nfn main -> i64\n  b = static S\n  x = add b 1\n  ret x\nendfn\n',
 'integer used as buf': 'fn main -> i64\n  b = 5\n  x = ld8 b 0\n  ret x\nendfn\n',
 'missing ret': 'fn main -> i64\n  x = 1\nendfn\n',
 'unclosed block': 'fn main -> i64\n  if eq 1 1\n  ret 0\nendfn\n',
 'break outside loop': 'fn main -> i64\n  break\n  ret 0\nendfn\n',
 'unknown name': 'fn main -> i64\n  x = add y 1\n  ret x\nendfn\n',
 'bad number': 'fn main -> i64\n  x = 12z\n  ret x\nendfn\n',
 'import (unsupported here)': 'import std.mem\nfn main -> i64\n  ret 0\nendfn\n',
 'cont inside for': 'fn main -> i64\n  for i 0 3\n    cont\n  end\n  ret 0\nendfn\n',
 'no main': 'fn g -> i64\n  ret 0\nendfn\n',
 'duplicate function': 'fn main -> i64\n  ret 0\nendfn\nfn main -> i64\n  ret 0\nendfn\n',
 'too many parameter slots': 'fn g a:buf b:buf c:buf d:i64 -> i64\n  ret d\nendfn\nfn main -> i64\n  ret 0\nendfn\n',
}
BAD.update({
 'port I/O without !hw': 'fn main -> i64\n  outb 0xe9 65\n  ret 0\nendfn\n',
 'hlt without !hw': 'fn main -> i64\n  hlt\n  ret 0\nendfn\n',
 'mmio without !hw': 'mmio V 0xb8000 4000\nfn main -> i64\n  v = mmio V\n  ret 0\nendfn\n',
 'static used as mmio': 'static S 8\nfn main -> i64 !hw\n  v = mmio S\n  ret 0\nendfn\n',
 'syscall in a bare kernel': 'target bare\nfn main -> i64 !os\n  x = syscall 39\n  ret x\nendfn\n',
 'target after code': 'static S 8\ntarget bare\nfn main -> i64\n  ret 0\nendfn\n',
})
for what, prog in BAD.items():
    rc, out, err = compile_with(SEED, prog)
    check(rc == 1 and out == b'' and err.startswith('pc: error'), 'reject %s: rc %d %r' % (what, rc, err))

# 4b. run-time traps
TRAPS = {
 'load past the end': 'static S 16\nfn main -> i64\n  b = static S\n  x = ld64 b 2\n  ret x\nendfn\n',
 'store before the start': 'static S 16\nfn main -> i64\n  b = static S\n  st8 b -1 0\n  ret 0\nendfn\n',
 'slice too long': 'static S 16\nfn main -> i64\n  b = static S\n  w = slice b 8 9\n  ret 0\nendfn\n',
 'divide by zero': 'fn main -> i64\n  z = 0\n  x = div 1 z\n  ret x\nendfn\n',
 'assert': 'fn main -> i64\n  assert eq 1 2\n  ret 0\nendfn\n',
 'stack overflow': 'fn r n:i64 -> i64\n  m = add n 1\n  x = call r m\n  ret x\nendfn\nfn main -> i64\n  x = call r 0\n  ret x\nendfn\n',
}
for what, prog in TRAPS.items():
    rc, elf, err = compile_with(SEED, prog)
    check(rc == 0, 'compiles: ' + what)
    rc, out = run_elf(elf)
    check(rc == -4, 'traps (SIGILL) on %s: rc %d' % (what, rc))

# 5. a bare-metal kernel: multiboot, its own switch to long mode, VGA text, port I/O, then QEMU power-off with the result
import shutil
booted = 'skipped (no qemu-system-x86_64)'
if shutil.which('qemu-system-x86_64'):
    rc, img, err = compile_with(SEED, open(os.path.join(ROOT, 'examples', 'bare', 'hello_kernel.p')).read())
    check(rc == 0 and img[:4] == bytes.fromhex('02b0ad1b'), 'kernel image with a multiboot header ' + err)
    kp = os.path.join(TMP, 'k.bin'); open(kp, 'wb').write(img)
    r = subprocess.run(['qemu-system-x86_64', '-kernel', kp, '-debugcon', 'stdio', '-device', 'isa-debug-exit,iobase=0xf4,iosize=4',
                        '-display', 'none', '-no-reboot'], capture_output=True, timeout=60)
    check(r.returncode == (55 << 1 | 1) and r.stdout == b'Hello from P-Type\n', 'kernel boots in QEMU: rc %d %r' % (r.returncode, r.stdout))
    booted = 'booted in QEMU'

print('selfhost: %d checks ok (fixpoint, %d programs, %d fuzz cases of which %d trap, %d rejections, %d traps, kernel %s)' % (
    ok, len(CASES), NF, traps, len(BAD), len(TRAPS), booted))
