#!/usr/bin/env python3
"""ppm end-to-end: registry publish/install, semver resolution, lock files, hash pinning, capability gate, http registry, path and git deps."""
import os, sys, json, shutil, subprocess, tempfile, threading, http.server, functools
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
PPM = os.path.join(ROOT, 'bin', 'ppm'); sys.path.insert(0, os.path.join(ROOT, 'compiler'))
fails = 0
def check(name, ok, extra=''):
    global fails
    print(('PASS ' if ok else 'FAIL ') + name + (' ' + str(extra)[:300] if extra and not ok else '')); fails += (not ok)
T = tempfile.mkdtemp(); REG = os.path.join(T, 'reg'); os.makedirs(REG)
env = dict(os.environ, PPM_REGISTRY=REG)
def ppm(cwd, *a, e=None):
    r = subprocess.run([PPM, *a], cwd=cwd, capture_output=True, text=True, env=e or env); return r.returncode, r.stdout + r.stderr
def mkpkg(name, version, src, deps=None, requires=None, extra=None):
    d = os.path.join(T, 'pk', f'{name}-{version}'); shutil.rmtree(d, ignore_errors=True); os.makedirs(os.path.join(d, 'src'))
    toml = f'[package]\nname = "{name}"\nversion = "{version}"\n\n[dependencies]\n' + ''.join(f'{k} = "{v}"\n' for k, v in (deps or {}).items()) + f'\n[capabilities]\nrequires = {json.dumps(requires or [])}\n'
    open(os.path.join(d, 'p.toml'), 'w').write(toml); open(os.path.join(d, 'src', 'lib.p'), 'w').write(src)
    for k, v in (extra or {}).items(): open(os.path.join(d, k), 'w').write(v)
    return d
MATH = lambda k: f'fn triple x:i64 -> i64\n  r = mul x {k}\n  ret r\nendfn\n'
for v, k in (('1.0.0', 3), ('1.2.0', 3), ('2.0.0', 3)):
    code, out = ppm(mkpkg('mathx', v, MATH(k), deps={'strx': '^1'} if v == '1.2.0' else None), 'publish'); assert code == 0, out
for v in ('1.0.0', '1.1.0'):
    code, out = ppm(mkpkg('strx', v, 'fn one -> i64\n  ret 1\nendfn\n'), 'publish'); assert code == 0, out
check('publish: immutable versions', ppm(mkpkg('mathx', '1.0.0', MATH(3)), 'publish')[0] == 1)
check('publish: refuses a package that does not compile', ppm(mkpkg('broken', '0.1.0', 'fn f -> i64\n  ret nope\nendfn\n'), 'publish')[0] == 1)
check('publish: refuses undeclared capability use', ppm(mkpkg('sneaky', '0.1.0', 'import net.send buf -> i64 !net\nfn f s:buf -> i64 !net\n  r = callh x\n  ret 0\nendfn\n'), 'publish')[0] == 1)
P = os.path.join(T, 'proj'); os.makedirs(P)
ppm(P, 'init', 'app')
code, out = ppm(P, 'add', 'mathx@^1')
lock = json.load(open(os.path.join(P, 'p.lock')))['packages']; got = {p['name']: p['version'] for p in lock}
check('resolve: ^1 picks 1.2.0 and its dependency strx ^1 picks 1.1.0', got == {'mathx': '1.2.0', 'strx': '1.1.0'}, (code, out, got))
open(os.path.join(P, 'src', 'main.p'), 'w').write('use mathx\nuse strx\nfn go x:i64 -> i64\n  a = call mathx.triple x\n  b = call strx.one\n  r = add a b\n  ret r\nendfn\n')
import pcli
from pcore import run_vm
mod, _ = pcli.front(os.path.join(P, 'src', 'main.p'), learn=False)
check('use: installed package compiles into the program and runs (triple(5)+1 = 16)', run_vm(mod, 'go', [5]) == 16)
open(os.path.join(P, 'src', 'noshake.p'), 'w').write('use mathx\nuse strx\nfn go x:i64 -> i64\n  ret x\nendfn\n')
mod2, _ = pcli.front(os.path.join(P, 'src', 'noshake.p'), learn=False)
check('tree-shaking: unused package functions are not in the program', mod.func('mathx__triple') is not None and mod2.func('mathx__triple') is None and len(mod2.funcs) == 1)
code, _ = ppm(mkpkg('mathx', '1.3.0', MATH(3)), 'publish')
ppm(P, 'install'); check('lock file: install keeps 1.2.0 although 1.3.0 exists', {p['name']: p['version'] for p in json.load(open(os.path.join(P, 'p.lock')))['packages']}['mathx'] == '1.2.0')
ppm(P, 'update'); check('update: moves to 1.3.0', {p['name']: p['version'] for p in json.load(open(os.path.join(P, 'p.lock')))['packages']}['mathx'] == '1.3.0')
check('verify: clean tree passes', ppm(P, 'verify')[0] == 0)
open(os.path.join(P, 'p_modules', 'mathx', 'lib.p'), 'a').write('\n; tampered\n')
check('verify: detects a modified installed file', ppm(P, 'verify')[0] == 1)
ppm(P, 'install')
# conflict
Q = os.path.join(T, 'conf'); os.makedirs(Q); ppm(Q, 'init', 'c')
m = open(os.path.join(Q, 'p.toml')).read().replace('[dependencies]\n', '[dependencies]\nmathx = "^1"\n'); open(os.path.join(Q, 'p.toml'), 'w').write(m.replace('mathx = "^1"\n', 'mathx = "^1, >=2"\n'))
code, out = ppm(Q, 'install'); check('resolve: unsatisfiable constraints give a clear error', code == 1 and 'no version of' in out, out)
# capabilities
LOG = 'import log.print buf -> i64 !io.log\nfn hello s:buf -> i64 !io.log\n  r = callh 0 s\n  ret r\nendfn\n'
LOG = 'import log.print buf -> i64 !io.log\nfn hello s:buf -> i64 !io.log\n  call @log.print s\n  ret 0\nendfn\n'
code, out = ppm(mkpkg('logger', '1.0.0', LOG, requires=['io.log']), 'publish'); check('publish: package declaring its capability is accepted', code == 0, out)
code, out = ppm(P, 'add', 'logger'); check('capability gate: install refused until the project allows io.log', code == 1 and 'does not allow' in out, out)
m = open(os.path.join(P, 'p.toml')).read().replace('allow = []', 'allow = ["io.log"]'); open(os.path.join(P, 'p.toml'), 'w').write(m)
code, out = ppm(P, 'install'); check('capability gate: allowed capability installs', code == 0, out)
code, out = ppm(P, 'audit'); check('audit lists capabilities per package', code == 0 and 'io.log' in out and 'pure' in out, out)
# registry tamper
tgz = os.path.join(REG, 'pkgs', 'mathx', '1.3.0.tar.gz'); data = open(tgz, 'rb').read(); open(tgz, 'wb').write(data[:-5] + b'XXXXX')
code, out = ppm(P, 'install'); check('integrity: modified registry tarball is rejected by sha256', code == 1 and ('HASH MISMATCH' in out or 'ppm:' in out), out)
open(tgz, 'wb').write(data)
# http registry
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=REG)
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=REG)); threading.Thread(target=srv.serve_forever, daemon=True).start()
W = os.path.join(T, 'web'); os.makedirs(W); e2 = dict(env, PPM_REGISTRY=f'http://127.0.0.1:{srv.server_port}')
ppm(W, 'init', 'w', e=e2); code, out = ppm(W, 'add', 'mathx@^2', e=e2)
check('http registry: install over HTTP from a static directory', code == 0 and json.load(open(os.path.join(W, 'p.lock')))['packages'][0]['version'] == '2.0.0', out)
srv.shutdown()
# path dep and git dep
lib = mkpkg('localfn', '0.3.0', 'fn seven -> i64\n  ret 7\nendfn\n')
V = os.path.join(T, 'pathproj'); os.makedirs(V); ppm(V, 'init', 'v')
code, out = ppm(V, 'add', 'localfn', '--path', lib); check('path dependency', code == 0 and os.path.exists(os.path.join(V, 'p_modules', 'localfn', 'lib.p')), out)
subprocess.run('git init -q . && git add -A && git -c user.email=a@b -c user.name=n commit -qm init', shell=True, cwd=lib, check=True)
G = os.path.join(T, 'gitproj'); os.makedirs(G); ppm(G, 'init', 'g')
code, out = ppm(G, 'add', 'localfn', '--git', lib); check('git dependency (local repository)', code == 0 and 'git:' in open(os.path.join(G, 'p.lock')).read(), out)
# ppm test
os.makedirs(os.path.join(P, 'tests'))
open(os.path.join(P, 'tests', 't.p'), 'w').write('fn test_ok -> i64\n  ret 1\nendfn\nfn test_bad -> i64\n  ret 0\nendfn\n')
code, out = ppm(P, 'test'); check('ppm test runs test_* functions and reports failures', code == 1 and 'PASS t.p:test_ok' in out and 'FAIL t.p:test_bad' in out, out)
shutil.rmtree(T)
print('\nfailures:', fails); sys.exit(1 if fails else 0)
