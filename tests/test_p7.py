#!/usr/bin/env python3
"""P7 tests: globals, hardware access, atomics, threads, small types, f32, bulk vector ops, function pointers, and the
RISC-V backend. Every program runs on the reference VM and on each available native target, and the answers (results,
buffers, traps) must agree bit for bit.
Targets: x86-64 native (this host), AArch64 and RISC-V under QEMU user mode when qemu-user and the cross gcc are installed."""
import os, sys, re, random, struct, subprocess, tempfile, shutil
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'compiler'))
from pcore import *
import pcli, pa64, prv64

fails = 0
def check(name, ok, extra=''):
    global fails
    print(('PASS ' if ok else 'FAIL ') + name + (' ' + str(extra) if extra and not ok else '')); fails += (not ok)

TMP = tempfile.mkdtemp()
QEMU = {}
for arch, gcc, qemu in (('a64', 'aarch64-linux-gnu-gcc', ['qemu-aarch64', '-cpu', 'max']), ('rv', 'riscv64-linux-gnu-gcc', ['qemu-riscv64'])):
    if shutil.which(gcc) and shutil.which(qemu[0]):
        subprocess.check_call([gcc, '-O1', '-static', '-o', f'{TMP}/h_{arch}', f'{ROOT}/compiler/a64/harness.c'])
        QEMU[arch] = qemu


class Cross:
    def __init__(self, arch, mod):
        self.arch, self.mod = arch, mod
        be = pa64 if arch == 'a64' else prv64
        self.code, self.offs = be.compile_module(mod, verify(mod))
        self.pat, self.regs = list(be.compile_module.patches), list(be.compile_module.regions)
        self.path = f'{TMP}/{arch}_{id(self)}.bin'
        open(self.path, 'wb').write(self.code)

    def call(self, name, args):
        a = [('@' + bytes(x).hex()) if isinstance(x, (bytes, bytearray)) else str(s64(x)) for x in args]
        env = dict(os.environ, PITH_REGIONS=','.join(f'{o}:{self.mod.regions[r].size}' for o, r in self.regs))
        env['PITH_PATCH' if self.arch == 'a64' else 'PITH_LIT'] = ','.join(map(str, self.pat))
        r = subprocess.run(QEMU[self.arch] + [f'{TMP}/h_{self.arch}', self.path, str(self.offs[name])] + a, capture_output=True, text=True, env=env)
        if not r.stdout.startswith('RET'):
            return 'trap', None
        lines = r.stdout.split('\n')
        bufs = [bytes.fromhex(l.split()[1]) if len(l.split()) > 1 else b'' for l in lines[1:] if l.startswith('BUF')]
        return int(lines[0].split()[1]), bufs


class X86:
    def __init__(self, mod):
        self.mod, self.n = mod, pcli.Native(mod)

    def call(self, name, args):
        raw = [bytearray(x) if isinstance(x, (bytes, bytearray)) else x for x in args]
        pid = os.fork()
        if pid == 0:                                   # a trap kills the process: run in a child
            try:
                r = self.n.call(name, raw) & M64
                out = struct.pack('<Q', r) + b''.join(struct.pack('<I', len(b)) + bytes(b) for b in raw if isinstance(b, bytearray))
                os.write(wfd, out)
            finally:
                os._exit(0)
        os.waitpid(pid, 0)
        return None

    def run(self, name, args):
        global wfd
        rfd, wfd = os.pipe()
        self.call(name, args)
        os.close(wfd)
        data = b''
        while True:
            c = os.read(rfd, 1 << 20)
            if not c: break
            data += c
        os.close(rfd)
        if len(data) < 8:
            return 'trap', None
        r = struct.unpack('<Q', data[:8])[0]; p = 8; bufs = []
        while p < len(data):
            n = struct.unpack('<I', data[p:p + 4])[0]; bufs.append(data[p + 4:p + 4 + n]); p += 4 + n
        return r, bufs


def vm(mod, name, args):
    va = [Buf(bytearray(x)) if isinstance(x, (bytes, bytearray)) else x & M64 for x in args]
    try:
        r = run_vm(mod, name, va)
    except PTrap:
        return 'trap', None
    f = mod.funcs[mod.func(name)]
    return ((r or 0) & M64) if f.ret else 0, [bytes(v.mem) for v in va if isinstance(v, Buf)]


def targets(mod, threads=False):
    out = [('x86-64', X86(mod))] if pcli.host_has_native() else []
    if not threads:
        out += [(('AArch64' if a == 'a64' else 'RISC-V'), Cross(a, mod)) for a in QEMU]
    return out


def agree(label, mod, cases, threads=False):
    bad = []
    tg = targets(mod, threads)
    for name, args in cases:
        exp = vm(mod, name, args)
        void = mod.funcs[mod.func(name)].ret is None
        for tn, t in tg:
            got = t.run(name, args) if tn == 'x86-64' else t.call(name, args)
            r1, r2 = (got[0], exp[0]) if not void or got[0] == 'trap' or exp[0] == 'trap' else (0, 0)
            if r1 != r2 or (exp[1] is not None and got[1] is not None and got[1] != exp[1]):
                bad.append((tn, name, got[0], exp[0]))
    check(f'{label}: {len(cases)} cases agree on VM + {", ".join(n for n, _ in tg) or "no native target"}', not bad, bad[:3])


# ---------------------------------------------------------------- the feature tour
P7 = open(f'{ROOT}/examples/p7.p').read()
NOTHREAD = re.sub(r'fn par .*?endfn', '', P7, flags=re.S)
m = parse(NOTHREAD); verify(m)
m2 = decode(encode(m)); verify(m2)
check('PTH2: encode/decode round trip is stable', encode(m2) == encode(m))
agree('feature tour (globals, fn pointers, atomics, small types, f32, vectors, mmio)', m2, [
    ('apply', (0, 10)), ('apply', (1, 10)), ('apply', (2, 10)), ('apply', (-1, 10)), ('pick', (0,)), ('pick', (1,)),
    ('bump', (5,)), ('wrap8', (200, 100)), ('wrap8', (255, 1)), ('sx', (200,)), ('sx', (127,)), ('f32mix', (7,)),
    ('f32mix', (-3,)), ('vsum', (bytes(40), bytes(range(40)), bytes([250] * 40))), ('vsum', (bytes(3), bytes(3), bytes(4))),
    ('cas', (bytes(16),)), ('cas', (bytes(8),)), ('cas', (bytes(15),)), ('uart_put', (65,))])

# ---------------------------------------------------------------- the old programs still agree on every backend
core = parse(open(f'{ROOT}/examples/core.p').read()); verify(core)
rnd = random.Random(7); data = bytes(rnd.randrange(256) for _ in range(64))
agree('core.p (recursion, loops, bufs, division edge cases, traps)', core, [
    ('fib', (10,)), ('fib', (60,)), ('fact', (15,)), ('gcd', (1071, 462)), ('fnv1a', (data,)), ('sum64', (data,)),
    ('sum_sub', (data, 5, 20)), ('calls_in_loop', (18,)), ('sdiv', (-7, 2)), ('sdiv', (-2**63, -1)), ('srem', (-2**63, -1)),
    ('sar_mix', (-12345, 3)), ('fill', (bytes(16), 7)), ('oob', (bytes(10),)), ('oob', (bytes(101),)),
    ('sum_sub', (data, 60, 10)), ('sdiv', (1, 0)), ('tricky', (bytes(10),)), ('forever', (1,))])
bm = parse(open(f'{ROOT}/examples/bench3.p').read()); verify(bm)
Kc = [int(x, 16) for x in open(f'{ROOT}/examples/sha256_k.txt').read().split(',')]
Hc = [int(x, 16) for x in open(f'{ROOT}/examples/sha256_h.txt').read().split(',')]
ctx = struct.pack('<136I', *(Hc + [0] * 64 + Kc))
blk = b'abc' + b'\x80' + b'\0' * 52 + struct.pack('>Q', 24)
arr = struct.pack('<300Q', *[rnd.randrange(2**40) for _ in range(300)])
mat = struct.pack('<192Q', *([rnd.randrange(1000) for _ in range(128)] + [0] * 64))
agree('bench3.p kernels (SHA-256, quicksort, matmul, sieve, fnv)', bm, [
    ('sha256', (ctx, blk)), ('qsort', (arr, 0, 299)), ('matmul', (mat, 8)), ('sieve', (bytes(5000),)), ('fnv', (data, 0xcbf29ce484222325)),
    ('fib', (20,)), ('get', (data, 70)), ('rec', (0,))])
fm = parse(open(f'{ROOT}/examples/float.p').read()); verify(fm)
fb = lambda x: struct.unpack('<Q', struct.pack('<d', x))[0]
fv = [0.0, -0.0, 1.0, -1.5, 2.5, 1e300, -1e300, 5e-324, float('inf'), float('-inf'), float('nan'), 2.0**63, 7.25] + [rnd.uniform(-1e5, 1e5) for _ in range(6)]
agree('f64 ops incl. NaN, infinities, subnormals and ftoi traps', fm,
      [(fn, tuple(fb(rnd.choice(fv)) for _ in range(na))) for fn, na in (('fops', 2), ('area', 1), ('cmp', 2), ('trunc', 1)) for _ in range(12)])

# ---------------------------------------------------------------- f32
F32 = '''
fn f32all a:i64 b:i64 op:i64 -> i64
  r = 0
  switch op
  case 0
    r = f32add a b
  case 1
    r = f32sub a b
  case 2
    r = f32mul a b
  case 3
    r = f32div a b
  case 4
    r = f32sqrt a
  case 5
    r = f32tof a
  default
    r = ftof32 a
  endswitch
  ret r
endfn
'''
import ppre
fx = parse(ppre.preprocess(F32)[0]); verify(fx)
f32b = lambda x: struct.unpack('<I', struct.pack('<f', x))[0]
sv = [0.0, -0.0, 1.0, -1.0, 3.5, 1e38, -1e38, 1e-45, 1.17e-38, float('inf'), float('-inf'), float('nan'), 0.1, 16777217.0] + [rnd.uniform(-1e6, 1e6) for _ in range(6)]
cases = []
for _ in range(60):
    op = rnd.randrange(7)
    a = f32b(rnd.choice(sv)) if op != 6 else fb(rnd.choice(fv + [3.4e38, 3.5e38, 1e-46]))
    cases.append(('f32all', (a, f32b(rnd.choice(sv)), op)))
agree('f32 add/sub/mul/div/sqrt and f64<->f32 conversions (canonical NaN, overflow, subnormals)', fx, cases)

# ---------------------------------------------------------------- bulk vector ops
VOPS = [op for op in VECOPS]
src = []
for op in VOPS:
    nb, hasx, hasr, w = VECS[op]
    ps = ' '.join(f'b{j}:buf' for j in range(nb)) + (' x:i64' if hasx else '')
    args = ' '.join(f'b{j}' for j in range(nb)) + (' x' if hasx else '')
    if hasr:
        src += [f'fn t_{op} {ps} -> i64', f'  r = {op} {args}', '  ret r', 'endfn']
    else:
        src += [f'fn t_{op} {ps} -> i64', f'  {op} {args}', '  ret 0', 'endfn']
    if nb >= 2 and not hasr:     # aliasing: destination and sources are views of one buffer
        src += [f'fn a_{op} s:buf o1:i64 n:i64 -> i64', '  d = slice s 0 n', '  a = slice s o1 n',
                f'  {op} d a' + (' a' if nb == 3 else ''), '  ret 0', 'endfn']
vm_ = parse('\n'.join(src)); verify(vm_)
cases = []
for op in VOPS:
    nb, hasx, hasr, w = VECS[op]
    for n in (0, 1, 7, 8, 15, 16, 17, 31, 32, 33, 64, 100, 257):
        bufs = [bytes(rnd.randrange(256) for _ in range(n)) for _ in range(nb)]
        if op == 'veq' and n % 2: bufs[1] = bufs[0]
        if op == 'vfind8' and n: bufs[0] = bytes(x if x != 0x5A else 1 for x in bufs[0][:-1]) + b'\x5A'
        cases.append((f't_{op}', tuple(bufs) + ((0x5A,) if hasx else ())))
    if nb >= 2 and not hasr:
        cases.append((f't_{op}', (bytes(16), bytes(15)) + ((bytes(16),) if nb == 3 else ())))     # length mismatch traps
        for o1, n in ((0, 64), (8, 32), (16, 16), (4, 40), (64, 32), (32, 33)):
            cases.append((f'a_{op}', (bytes(rnd.randrange(256) for _ in range(128)), o1, n)))
agree(f'bulk vector ops: {len(VOPS)} ops x 13 lengths, plus length-mismatch and aliasing traps', vm_, cases)

# ---------------------------------------------------------------- system calls (Linux): getuid is 102 on x86-64, 174 on AArch64 and RISC-V
SC = 'fn uid nr:i64 -> i64 !os\n  r = syscall nr\n  ret r\nendfn'
sm = parse(SC); verify(sm)
got = {}
if pcli.host_has_native(): got['x86-64'] = X86(sm).run('uid', (102,))[0]
for a in QEMU: got[a] = Cross(a, sm).call('uid', (174,))[0]
check(f'syscall: getuid through the raw system-call op on {", ".join(got)} = {os.getuid()}', all(v == os.getuid() for v in got.values()), got)

# ---------------------------------------------------------------- random programs: VM vs RISC-V (AArch64 has its own fuzz in test_a64)
if 'rv' in QEMU:
    srcf = open(f'{HERE}/test_core.py').read(); ns = {}
    exec(srcf[srcf.index('def gen_prog'):srcf.index('fr = random.Random(2024)')], {'random': random}, ns)
    fr = random.Random(91); bad = n = 0
    for _ in range(25):
        pm = decode(encode(parse(ns['gen_prog'](fr, fr.randrange(6, 18))))); verify(pm)
        cr = Cross('rv', pm)
        for _ in range(3):
            xa = (fr.randrange(-2**63, 2**63), fr.randrange(-2**63, 2**63)); n += 1
            if cr.call('f', xa)[0] != vm(pm, 'f', xa)[0]: bad += 1
    check(f'RISC-V fuzz: {n} random-program runs (up to 23 live values, all ops) agree with the VM', bad == 0, bad)

# ---------------------------------------------------------------- verifier: the new rules reject what they must
def rejected(src):
    try:
        verify(parse(src)); return False
    except PError:
        return True
check('verifier: mmio without !hw is rejected', rejected('mmio U 0x1000 16\nfn f -> i64\n u = mmio U\n v = ld8 u 0\n ret v\nendfn'))
check('verifier: port I/O without !hw is rejected', rejected('fn f p:i64 -> i64\n x = inb p\n ret x\nendfn'))
check('verifier: cli without !hw is rejected', rejected('fn f\n cli\n ret\nendfn'))
check('verifier: syscall without !os is rejected', rejected('fn f -> i64\n r = syscall 39\n ret r\nendfn'))
check('verifier: indirect call that may reach !fs code from a plain fn is rejected',
      rejected('sig s i64 -> i64\nfn g x:i64 -> i64 !fs\n ret x\nendfn\nfn f h:i64 -> i64\n k = fnref s g\n r = icall s h 1\n ret r\nendfn'))
check('verifier: fnref of a function with the wrong type is rejected', rejected('sig s i64 -> i64\nfn g x:buf -> i64\n ret 0\nendfn\nfn f -> i64\n k = fnref s g\n ret k\nendfn'))
check('verifier: spawning needs !thread', rejected('fn w i:i64 s:buf -> i64\n ret i\nendfn\nfn f s:buf -> i64\n h = fnref task w\n t = spawn h 1 s\n r = join t\n ret r\nendfn'))
check('verifier: spawning a task that needs !fs needs !fs too',
      rejected('fn w i:i64 s:buf -> i64 !fs\n ret i\nendfn\nfn f s:buf -> i64 !thread\n h = fnref task w\n t = spawn h 1 s\n r = join t\n ret r\nendfn'))
# hostile binaries: a PTH2 with a sig member of the wrong type, or a region index out of range
mm = parse('sig s i64 -> i64\nfn g x:i64 -> i64\n ret x\nendfn\nfn f h:i64 -> i64\n k = fnref s g\n r = icall s h 1\n ret r\nendfn')
mm.funcs[0].params = ['b']
try: verify(mm); ok = False
except PError: ok = True
check('verifier: a function table whose member has another type is rejected', ok)
b = bytearray(encode(parse('static S 8\nfn f -> i64\n g = static S\n v = ld64 g 0\n ret v\nendfn')))
b[b.index(bytes([0x0E])) + 2] = 9
try: verify(decode(bytes(b))); ok = False
except PError: ok = True
check('verifier: a binary naming a region that does not exist is rejected', ok)
fz = random.Random(5); okc = 0
base = encode(m)
for _ in range(400):
    x = bytearray(base)
    for _ in range(fz.randrange(1, 4)):
        x[fz.randrange(4, len(x))] = fz.randrange(256)
    try:
        mm = decode(bytes(x)); verify(mm); okc += 1
    except PError:
        pass
    except Exception as e:
        okc = -10**6; print('decoder crashed:', type(e).__name__, e); break
check(f'decoder+verifier: 400 corrupted PTH2 binaries never crash the toolchain ({okc} still verified)', okc >= 0)

# ---------------------------------------------------------------- threads (x86-64 native: real OS threads)
TH = '''
fn worker id:i64 s:buf -> i64
  for i 0 200000
    x = aadd s 0 1
  end
  ret id
endfn
fn racy id:i64 s:buf -> i64          ; plain load + store: updates can be lost, memory stays safe
  for i 0 200000
    v = ld64 s 1
    v = add v 1
    st64 s 1 v
  end
  ret id
endfn
fn par4 s:buf -> i64 !thread
  h = fnref task worker
  t1 = spawn h 1 s
  t2 = spawn h 2 s
  t3 = spawn h 3 s
  t4 = spawn h 4 s
  a = join t1
  b = join t2
  c = join t3
  d = join t4
  r = add a b
  r = add r c
  r = add r d
  ret r
endfn
fn race4 s:buf -> i64 !thread
  h = fnref task racy
  t1 = spawn h 1 s
  t2 = spawn h 2 s
  t3 = spawn h 3 s
  t4 = spawn h 4 s
  a = join t1
  b = join t2
  c = join t3
  d = join t4
  r = ld64 s 1
  ret r
endfn
fn badjoin s:buf -> i64 !thread
  r = join 77
  ret r
endfn
'''
tm = parse(TH); verify(tm)
if pcli.host_has_native():
    x = X86(tm)
    buf = bytes(16)
    r, bufs = x.run('par4', (buf,))
    check('threads: 4 OS threads x 200,000 atomic adds = exactly 800,000, joins return each task result',
          r == 10 and bufs and struct.unpack('<Q', bufs[0][:8])[0] == 800000, (r, bufs and struct.unpack('<Q', bufs[0][:8])))
    r, bufs = x.run('race4', (buf,))
    print(f'info: the same count with plain (non-atomic) load/store gave {r} of 800,000: real parallelism, no crash')
    check('threads: joining an unknown thread traps', x.run('badjoin', (buf,))[0] == 'trap')
    check('threads: VM runs the same program (serialised) with the same answer', vm(tm, 'par4', (buf,))[0] == 10)

# ---------------------------------------------------------------- the runtime bytes are reproducible from the assembly sources
if all(shutil.which(t) for t in ('nasm', 'aarch64-linux-gnu-as', 'riscv64-linux-gnu-as')):
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import build_rt, prt
    check('runtime: compiler/prt.py equals a fresh build of compiler/rt/*.asm|s', build_rt.render(build_rt.build()) == open(os.path.join(ROOT, 'compiler', 'prt.py')).read())

shutil.rmtree(TMP)
print('\nfailures:', fails); sys.exit(1 if fails else 0)
