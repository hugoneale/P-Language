#!/usr/bin/env python3
"""error and bug reporting modes: levels, formats, precedence, native-trap replay, release stripping"""
import sys, os, json, subprocess, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); P = os.path.join(ROOT, 'bin', 'p')
fails = 0
def run(*a, env=None):
    e = dict(os.environ); e.pop('P_REPORT', None); e.pop('P_FORMAT', None); e.pop('P_MODE', None); e.update(env or {})
    r = subprocess.run([sys.executable, P, *a], capture_output=True, text=True, env=e, cwd=d); return r.returncode, r.stdout + r.stderr
def ck(name, cond, extra=''):
    global fails
    if not cond: fails += 1; print('FAIL', name, extra)
d = tempfile.mkdtemp()
open(d + '/t.p', 'w').write('''fn rd s:buf i:i64 -> i64
  x = ld64 s i
  ret x
endfn
fn dv a:i64 b:i64 -> i64
  y = udiv a b
  ret y
endfn
fn chk a:i64 -> i64
  dassert gt a 5
  ret a
endfn
fn rec n:i64 -> i64
  m = add n 1
  r = call rec m
  ret r
endfn
''')
open(d + '/bad.p', 'w').write('fn f x:i64 -> i64\n  ret xx\nendfn\n')
open(d + '/pr.p', 'w').write('pragma report forensic\nfn f a:i64 -> i64\n  y = udiv a 0\n  ret y\nendfn\n')
for tgt in ('vm', 'x86_64'):
    c, o = run('run', 't.p', 'rd', 'hex:0102030405060708', '1', '--target', tgt, '--report', 'verbose')
    ck(f'oob {tgt} rc', c == 1, o); ck(f'oob {tgt} code', 'E-BOUNDS-LOAD' in o and 't.p:2' in o and 'index 1 of 1' in o, o)
    c, o = run('run', 't.p', 'dv', '7', '0', '--target', tgt, '--format', 'ai')
    j = json.loads(o); ck(f'div ai {tgt}', j['code'] == 'E-DIV0' and j['line'] == 6 and j['fn'] == 'dv', o)
c, o = run('run', 't.p', 'dv', '7', '0', '--report', 'min', '--target', 'vm'); ck('min one line', o.strip().count('\n') == 0 and o.startswith('E-DIV0 t.p:6'), o)
c, o = run('run', 't.p', 'dv', '7', '0', '--report', 'off', '--target', 'vm'); ck('off silent', c == 1 and o.strip() == '', o)
c, o = run('run', 't.p', 'dv', '7', '0', '--report', 'forensic', '--target', 'vm'); ck('forensic extras', 'IR near the fault' in o and 'last executed' in o and 'locals:' in o, o)
c, o = run('run', 't.p', 'dv', '7', '0', '--report', 'normal', '--target', 'vm'); ck('normal has no IR', 'IR near' not in o and 'usual fixes' in o, o)
c, o = run('run', 't.p', 'dv', '7', '0', '--target', 'vm', env={'P_REPORT': 'min'}); ck('env', o.startswith('E-DIV0'), o)
c, o = run('run', 't.p', 'dv', '7', '0', '--target', 'vm', '--report', 'forensic', env={'P_REPORT': 'min'}); ck('cli beats env', 'IR near' in o, o)
c, o = run('run', 'pr.p', 'f', '1', '--target', 'vm'); ck('pragma', 'IR near' in o, o)
c, o = run('run', 'pr.p', 'f', '1', '--target', 'vm', '--report', 'min'); ck('cli beats pragma', 'IR near' not in o, o)
c, o = run('run', 't.p', 'chk', '3', '--target', 'vm'); ck('dassert dev traps', 'E-ASSERT' in o and 'assert gt failed with 3 and 5' in o, o)
c, o = run('run', 't.p', 'chk', '3', '--target', 'vm', '--mode', 'release'); ck('dassert release stripped', c == 0 and o.strip() == '3', o)
c, o = run('run', 't.p', 'rec', '0', '--target', 'vm', '--report', 'verbose'); ck('stack trap', 'E-STACK' in o, o)
c, o = run('check', 'bad.p', '--report', 'min'); ck('diag min', o.strip() == "E-UNKNOWN-NAME bad.p:2: unknown value 'xx' (did you mean 'x'?)", o)
c, o = run('check', 'bad.p', '--report', 'verbose'); ck('diag verbose', 'context:' in o and 'statement form' in o, o)
c, o = run('check', 'bad.p', '--format', 'ai'); j = json.loads(o); ck('diag ai', j['code'] == 'E-UNKNOWN-NAME' and j['line'] == 2 and 'fixes' in j, o)
c, o = run('explain', 'E-DIV0'); ck('explain', 'guard the divisor' in o, o)
c, o = run('bundle', 't.p', 'dv', '7', '0', '-o', 'b.json'); b = json.load(open(d + '/b.json')); ck('bundle', b['report']['code'] == 'E-DIV0' and 'fn dv' in b['source'], o)
c, o = run('run', 't.p', 'dv', '7', '0', '--report', 'bogus'); ck('bad level', 'unknown report level' in o, o)
open(d + '/c.p', 'w').write('fn a x:i64 y:i64 -> i64\n  r = uadd_chk x y\n  ret r\nendfn\nfn b x:i64 y:i64 -> i64\n  r = sadd_chk x y\n  ret r\nendfn\nfn c x:i64 y:i64 -> i64\n  r = ssub_chk x y\n  ret r\nendfn\nfn m x:i64 y:i64 -> i64\n  r = umul_chk x y\n  ret r\nendfn\n')
for fn, args, ok in [('a', ('1', '2'), '3'), ('a', ('-1', '2'), None), ('b', ('9223372036854775807', '1'), None), ('b', ('-5', '2'), '-3'), ('c', ('-9223372036854775808', '1'), None), ('c', ('5', '7'), '-2'), ('m', ('4294967296', '4294967296'), None), ('m', ('1000', '1000'), '1000000')]:
    c, o = run('run', 'c.p', fn, *args, '--target', 'x86_64', '--report', 'min')
    ck(f'chk {fn}{args}', (o.strip() == ok) if ok else (c == 1 and 'E-TRAP' in o), o)
print('failures:', fails); sys.exit(1 if fails else 0)
