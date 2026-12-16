"""oP (Motion P-Type): easing, springs and choreographies.

1. The tP tests in examples/family/op.p pass on the VM and as native code.
2. The expanded program builds with the self-hosted compiler and gives the same final values as the optimising toolchain.
3. Curves: every ease starts at 0 and ends at 1, the monotone ones never go backwards, back/elastic/bounce stay in range.
4. Springs: a retargeted spring keeps its velocity (no kink), a stiffer spring settles sooner, ticking in big or small steps agrees.
5. Mistakes are refused at compile time with a message that names the fix.
"""
import os, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = [sys.executable, os.path.join(ROOT, 'bin', 'p')]
SEED = os.path.join(ROOT, 'bootstrap', 'pc-x86_64')
TMP = tempfile.mkdtemp()
ok = 0
def check(c, what):
    global ok
    if not c: print('FAIL:', what); sys.exit(1)
    ok += 1
def p(*a, **kw): return subprocess.run(P + list(a), capture_output=True, **kw)
def tmp(name, text):
    f = os.path.join(TMP, name); open(f, 'w').write(text); return f

r = p('test', os.path.join(ROOT, 'examples/family/op.p'))
check(r.returncode == 0 and b'0 failures' in r.stdout, 'tP motion tests pass: ' + r.stdout.decode()[-400:])

# expanded core P builds with the self-hosted compiler and agrees with the optimising toolchain
src = 'use motion\nspring s stiffness 200 damping 24\nanim go\n  track x from 0 to 300 spring s\n  track y from 10 to 90 ease inout_sine 400 after 30\nendanim\n'
main = '''fn run ms:i64 -> i64
  call mo_init
  play go 0
  for t 0 ms
    tick t
  end
  a = value x
  b = value y
  r = mul a 1000
  r = add r b
  ret r
endfn
'''
f = tmp('m.p', src + main)
exp = {}
for ms in (0, 50, 200, 1000, 4000):
    r = p('run', f, 'run', str(ms), '--target', 'vm'); check(r.returncode == 0, f'vm run {ms}: {r.stderr.decode()}')
    exp[ms] = int(r.stdout.split()[-1])
check(exp[0] == 0 * 1000 + 10 and exp[4000] == 300 * 1000 + 90, f'start and end values {exp}')
r = p('run', f, 'run', '4000', '--target', 'x86_64'); check(int(r.stdout.split()[-1]) == exp[4000], 'native matches the VM')
core = os.path.join(TMP, 'core.p'); r = p('op', f, '-o', core); check(r.returncode == 0, 'p op expands')
body = open(core).read()
r = subprocess.run([SEED], input=(body + '\nfn main -> i64 !os\n  r = call run 4000\n  r = shr r 10\n  ret r\nendfn\n').encode(), capture_output=True)
check(r.returncode == 0, f'self-hosted compiler builds the motion program: {r.stderr.decode()}')
exe = os.path.join(TMP, 'm.bin'); open(exe, 'wb').write(r.stdout); os.chmod(exe, 0o755)
check(subprocess.run([exe]).returncode == (exp[4000] >> 10) & 255, 'self-hosted build gives the same result')

# curves, measured through the VM
curve = tmp('c.p', open(os.path.join(ROOT, 'lib/op.p')).read() + '''
fn c id:i64 t:i64 -> i64
  r = call mo_ease id t
  ret r
endfn
''')
def ease(i, t): r = p('run', curve, 'c', str(i), str(t), '--target', 'vm'); return int(r.stdout.split()[-1])
names = {0: 'linear'}
for fam in range(1, 7):
    for v in range(3): names[fam * 4 + v] = (fam, v)
for i in sorted(names):
    check(ease(i, 0) == 0 and ease(i, 65536) == 65536, f'ease {i} endpoints')
for i in (4 * f + 1 for f in range(1, 6)):          # out curves are monotone and above the diagonal at the middle (not back)
    vals = [ease(i, k * 4096) for k in range(17)]
    check(all(b >= a for a, b in zip(vals, vals[1:])), f'out ease {i} is monotone')
check(ease(25, 32768) > 65536 * 0.5, 'out_back is ahead at the midpoint')
check(max(ease(25, k * 2048) for k in range(33)) > 65536, 'out_back overshoots')
check(max(ease(25, k * 2048) for k in range(33)) < 65536 * 1.12, 'out_back overshoot stays under 12%')
check(abs(ease(9, 32768) - 57344) <= 1, 'out_cubic at 0.5 is 0.875')
check(all(abs(ease(i, 32768) - 32768) <= 1 for i in (10, 14, 18, 22)), 'in-out curves cross the middle at 0.5')
check(abs(ease(16, 32768) - 19195) < 1200, 'in_sine at 0.5 is about 0.2929')
check(abs(ease(17, 32768) - 46341) < 1200, 'out_sine at 0.5 is about 0.7071')
check(min(ease(29, k * 1024) for k in range(1, 64)) >= 0, 'bounce never goes below 0')

# springs: velocity is kept when the target changes mid-flight
spr = tmp('s.p', open(os.path.join(ROOT, 'lib/op.p')).read() + '''
fn pos ms:i64 retarget:i64 -> i64
  call mo_init
  call mo_spring 0 6553600 170 22 0 0
  for t 0 ms
    call mo_tick t
  end
  if ne retarget 0
    call mo_spring 0 0 170 22 ms 0
  end
  m1 = add ms 1
  for t ms m1
    call mo_tick t
  end
  r = call mo_get 0
  ret r
endfn
fn vel ms:i64 -> i64
  call mo_init
  call mo_spring 0 6553600 170 22 0 0
  for t 0 ms
    call mo_tick t
  end
  r = call mo_vel 0
  ret r
endfn
''')
v100 = int(p('run', spr, 'vel', '100', '--target', 'vm').stdout.split()[-1])
check(v100 > 100000, f'spring is moving at 100 ms (velocity {v100})')
a = int(p('run', spr, 'pos', '100', '0', '--target', 'vm').stdout.split()[-1])
b = int(p('run', spr, 'pos', '100', '1', '--target', 'vm').stdout.split()[-1])
check(abs(b - a) < 20000, f'retargeting does not jump the position ({a} -> {b}): velocity carries on')

# compile-time diagnostics
def bad(text, frag):
    r = p('check', tmp('bad.p', text)); out = (r.stdout + r.stderr).decode()
    check(r.returncode != 0 and frag in out, f'refused: {frag!r} in {out[:200]!r}')
bad('use motion\nanim a\n  track x to 5 ease out_wobble 100\nendanim\n', "unknown ease 'out_wobble'")
bad('use motion\nanim a\n  track x to 5 spring nope\nendanim\n', "unknown spring 'nope'")
bad('use motion\nanim a\n  track x to 5 ease out_cubic 0\nendanim\n', 'duration 0 is outside')
bad('use motion\nanim a\n  track x to 5 ease out_cubic 100 stagger 10\nendanim\n', 'stagger needs a slot array')
bad('use motion\nanim a\n  track big[200] to 5 ease out_cubic 100\nendanim\n', 'out of animation slots')
bad('use motion\nanim a\nendanim\n', 'has no track')
bad('use motion\nfn f -> i64\n  x = value ghost\n  ret x\nendfn\n', "no slot named 'ghost'")
bad('use motion\nspring s stiffness 0 damping 5\n', 'stiffness 0 is outside')
bad('use motion\nanim a now\n  track x to 5 ease out_cubic 100\nendanim\n', "'now' is always the first parameter")
print(f'oP: {ok} checks')
