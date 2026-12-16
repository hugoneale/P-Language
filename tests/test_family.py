"""The P-Type family: every sister language and library, checked end to end.

tP  `p test` runs tests on the VM and natively, compares fuzz targets, and fails loudly.
sP  device maps compile, and every class of bad register map or access is refused.
qP  query loops give the same answers as hand-written loops.
xP  `p x` runs a script.
mP  the boot chime builds with the self-hosted compiler, is a valid WAV, and both compilers agree byte for byte.
nP  packets built in P-Type pass Python's checksum and CRC.
aP  the XOR network is exact; a shape mismatch traps in the VM and natively.
cP, wP, uP, nP, aP  library tests in tP form (VM and native).
Every library builds with the self-hosted compiler.
"""
import os, struct, subprocess, sys, tempfile, wave, zlib
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEED = os.path.join(ROOT, 'bootstrap', 'pc-x86_64')
P = [sys.executable, os.path.join(ROOT, 'bin', 'p')]
TMP = tempfile.mkdtemp()
ok = 0
def check(c, what):
    global ok
    if not c: print('FAIL:', what); sys.exit(1)
    ok += 1
def src(*names): return ''.join(open(os.path.join(ROOT, n)).read() for n in names)
def tmpfile(name, text):
    f = os.path.join(TMP, name); open(f, 'w').write(text); return f
def p(*args, **kw): return subprocess.run(P + list(args), capture_output=True, **kw)
def selfhost(text, name):
    r = subprocess.run([SEED], input=text.encode(), capture_output=True)
    check(r.returncode == 0, f'self-hosted compiler builds {name}: {r.stderr.decode()}')
    exe = os.path.join(TMP, name); open(exe, 'wb').write(r.stdout); os.chmod(exe, 0o755)
    return exe

# ---- tP
r = p('test', os.path.join(ROOT, 'examples/family/tp.p'))
check(r.returncode == 0 and b'0 failures' in r.stdout, 'tP example passes ' + r.stdout.decode()[-300:])
check(r.stdout.count(b'agree') >= 2, 'fuzz targets compare VM and native')
bad = tmpfile('bad.p', '''fn twice a:i64 -> i64
  b = add a a
  ret b
endfn
fn wrong a:i64 -> i64
  b = mul a 2
  if eq a 77
    b = 0
  end
  ret b
endfn
test twice_ok
  v = call twice 21
  expect eq v 42
endtest
test wrong_value
  v = call twice 2
  expect eq v 5
endtest
''')
r = p('test', bad)
check(r.returncode == 1 and b'FAIL test wrong_value' in r.stdout and b'PASS test twice_ok' in r.stdout, 'tP reports a failing test and exits 1')

# ---- sP
r = p('check', os.path.join(ROOT, 'examples/family/sp.p'))
check(r.returncode == 0, 'sP example checks ' + r.stderr.decode())
DEV = 'device U port 0x3f8\n  reg DATA 0 1\n  reg LSR 5 1 ro\n  reg CTL 6 1 wo\nend\ndevice T mmio 0xfee00000 0x40\n  reg A 0 4\nend\n'
FN = 'fn f -> i64 !hw\n{}\n  ret 0\nendfn\n'
neg = {
    'misaligned': ('device M mmio 0x1000 0x40\n  reg R 2 4\nend\n', 'not aligned'),
    'past size': ('device M mmio 0x1000 0x40\n  reg R 0x40 4\nend\n', 'past the device size'),
    'overlap': ('device M mmio 0x1000 0x40\n  reg R 0 8\n  reg S 4 4\nend\n', 'overlaps'),
    'bad width': ('device M port 0x60\n  reg R 0 8\nend\n', 'width'),
    'write to ro': (DEV + FN.format('  wr U.LSR 1'), 'LSR'),
    'read of wo': (DEV + FN.format('  x = rd U.CTL'), 'CTL'),
    'unknown device': (DEV + FN.format('  x = rd V.DATA'), 'not declared'),
    'unknown register': (DEV + FN.format('  x = rd U.NOPE'), 'no register'),
    'no !hw': (DEV + 'fn g -> i64\n  x = rd T.A\n  ret x\nendfn\n', ''),
}
for what, (text, msg) in neg.items():
    r = p('check', tmpfile('neg.p', text))
    out = (r.stdout + r.stderr).decode()
    check(r.returncode != 0 and msg in out, f'sP refuses {what}: {out[-200:]}')
r = p('check', tmpfile('pos.p', DEV + FN.format('  x = rd U.LSR\n  wr U.CTL x\n  wr U.DATA 65\n  y = rd T.A\n  wr T.A y')))
check(r.returncode == 0, 'sP accepts legal accesses ' + r.stderr.decode())

# ---- qP
r = p('test', os.path.join(ROOT, 'examples/family/qp.p'))
check(r.returncode == 0 and b'0 failures' in r.stdout, 'qP queries match hand-written loops ' + r.stdout.decode()[-300:])

# ---- xP
r = p('x', os.path.join(ROOT, 'examples/family/xp.xp'))
out = r.stdout.decode()
check(r.returncode == 0 and out.split('\n')[2:12] == '0 1 1 2 3 5 8 13 21 34'.split(), 'xP script runs ' + out[-200:] + r.stderr.decode())

# ---- every library builds with the self-hosted compiler
MAIN = 'fn main -> i64 !os\n  ret 0\nendfn\n'
for lib in ('fx', 'mp', 'np', 'ap', 'cp', 'wp', 'up'):
    selfhost(src(f'lib/{lib}.p') + MAIN, 'lib-' + lib)
    r = p('check', tmpfile('lib.p', src(f'lib/{lib}.p') + MAIN))
    check(r.returncode == 0, f'reference toolchain checks lib/{lib}.p ' + r.stderr.decode())

# ---- mP
chime = src('lib/mp.p', 'examples/family/chime.p')
exe = selfhost(chime, 'chime')
wav = subprocess.run([exe], capture_output=True).stdout
check(len(wav) == 44 + 4 * 44100 * 2, 'chime has 4 s of 44.1 kHz mono 16-bit audio')
wf = os.path.join(TMP, 'chime.wav'); open(wf, 'wb').write(wav)
w = wave.open(wf)
check((w.getnchannels(), w.getframerate(), w.getsampwidth(), w.getnframes()) == (1, 44100, 2, 176400), 'WAV header is valid')
s = struct.unpack('<%dh' % w.getnframes(), w.readframes(w.getnframes()))
check(max(s) > 3000 and min(s) < -3000 and max(abs(x) for x in s[-2000:]) < max(s), 'chime is audible and decays')
r = p('run', tmpfile('chime.p', chime), 'main', '--target', 'x86_64')
check(r.stdout[:len(wav)] == wav, 'both compilers synthesise the same chime')

# ---- nP
exe = selfhost(src('lib/np.p', 'examples/family/net.p'), 'net')
d = subprocess.run([exe], capture_output=True).stdout
pk, (plen, crc) = d[:48], struct.unpack('<qq', d[48:64])
def ones(b):
    if len(b) % 2: b += b'\0'
    t = sum(struct.unpack('!%dH' % (len(b) // 2), b))
    while t >> 16: t = (t & 0xffff) + (t >> 16)
    return t
check(ones(pk[:20]) == 0xffff and pk[0] == 0x45 and pk[9] == 17, 'IPv4 header and checksum')
check(ones(pk[12:20] + struct.pack('!BBH', 0, 17, 20) + pk[20:40]) == 0xffff, 'UDP checksum with pseudo-header')
check(plen == 20 and crc == zlib.crc32(pk), 'np_ipv4_check and np_crc32 agree with Python')

# ---- aP
exe = selfhost(src('lib/ap.p', 'examples/family/xor.p'), 'xor')
out = subprocess.run([exe], capture_output=True).stdout.decode()
check(out == '0 0 -> 0\n1 0 -> 1\n0 1 -> 1\n1 1 -> 0\n', 'XOR network is exact: ' + out)
mism = src('lib/ap.p') + '''static A 256
static B 256
static C 256
fn main -> i64 !os
  a = static A
  b = static B
  c = static C
  call ap_shape a 2 3
  call ap_shape b 2 3
  call ap_matmul a b c
  ret 0
endfn
'''
exe = selfhost(mism, 'mism')
check(subprocess.run([exe]).returncode == -4, 'aP shape mismatch traps natively (SIGILL)')
r = p('run', tmpfile('mism.p', mism), 'main')
check(r.returncode != 0 and b'assert' in r.stdout + r.stderr, 'aP shape mismatch traps in the VM')

# ---- library tests (cP, wP, uP, nP, aP)
r = p('test', tmpfile('libtests.p', src('lib/cp.p', 'lib/wp.p', 'lib/up.p', 'lib/np.p', 'lib/ap.p', 'examples/family/lib_tests.p')))
check(r.returncode == 0 and b'0 failures' in r.stdout and r.stdout.count(b'PASS') >= 8, 'library tests ' + r.stdout.decode()[-400:])

# ---- uW (uP widgets): hit regions, line editor, lists, number text; builds with the self-hosted compiler
r = p('test', tmpfile('uwtests.p', src('lib/uw.p', 'examples/family/uw_tests.p')))
check(r.returncode == 0 and b'0 failures' in r.stdout and r.stdout.count(b'PASS') >= 5, 'uW tests ' + r.stdout.decode()[-400:])
selfhost(src('lib/uw.p') + 'fn main -> i64\n  ret 0\nendfn\n', 'uw')

print(f'family: {ok} checks passed')
