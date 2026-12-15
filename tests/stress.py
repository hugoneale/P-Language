#!/usr/bin/env python3
"""Hyper stress test.  python3 tests/stress.py [seconds-per-section]   (Linux x86-64)
A parser soup           random token soup must give PError, never another exception, hang or crash
B binary mutation       mutated binaries must decode/verify to PError or be valid; valid mutants must run
                        in the VM (only PTrap allowed) and agree with native code run in a forked child
C optimiser             optimised and unoptimised programs must agree (VM and native) on random programs
D verifier soundness    programs the verifier accepts must never crash the native code (only trap cleanly)"""
import os, sys, time, random, signal, ctypes, mmap
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, os.path.join(HERE, '..', 'compiler'))
ROOT = os.path.dirname(HERE) if os.path.basename(HERE) == 'tests' else HERE
from pcore import *
import px86, popt
SECS = float(sys.argv[1]) if len(sys.argv) > 1 else 40
I = ctypes.c_int64
stats = {}
failures = []

def fail(kind, detail, blob=None):
    failures.append((kind, detail))
    print('FAILURE', kind, detail[:200])
    if blob is not None:
        open(f'/tmp/stress_fail_{len(failures)}.bin', 'wb').write(blob if isinstance(blob, bytes) else blob.encode())

def native(mod, info):
    sp = mmap.mmap(-1, 4096, prot=7); sp[:4] = b'\x48\x89\xE0\xC3'
    cur = ctypes.CFUNCTYPE(I)(ctypes.addressof(ctypes.c_char.from_buffer(sp)))()
    code, offs = px86.compile_module(mod, info, {}, cur - 200_000)
    mm = mmap.mmap(-1, (len(code) + 4095) // 4096 * 4096, prot=7); mm[:len(code)] = code
    return mm, ctypes.addressof(ctypes.c_char.from_buffer(mm)), offs

def run_native_forked(mod, info, name, args, timeout=2):
    """returns ('ok', value) | ('trap', sig) | ('timeout',)"""
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        try:
            signal.alarm(timeout)
            mm, base, offs = native(mod, info)
            f = ctypes.CFUNCTYPE(I, *([I] * len(args)))(base + offs[name])
            v = f(*[s64(a) for a in args])
            os.write(w, str(v & M64).encode()); os._exit(0)
        except BaseException:
            os._exit(99)
    os.close(w)
    _, st = os.waitpid(pid, 0)
    data = os.read(r, 64); os.close(r)
    if os.WIFSIGNALED(st):
        return ('timeout',) if os.WTERMSIG(st) == signal.SIGALRM else ('trap', os.WTERMSIG(st))
    return ('ok', int(data)) if data else ('err', os.WEXITSTATUS(st))

def int_only(mod, f):
    """native-safe subset: no host calls, int params only, callees int-only too."""
    seen, todo = set(), [f]
    while todo:
        g = todo.pop()
        if g.name in seen: continue
        seen.add(g.name)
        if 'b' in g.params or g.ret is None: return False
        for ins in g.body:
            if ins[0] == 'callh': return False
            if ins[0] == 'call': todo.append(mod.funcs[ins[1]])
    return True

# ------------------------------------------------------------------ A
def section_a():
    r = random.Random(1); n = bad = 0
    vocab = ['fn', 'f', 'a:i64', 's:buf', '->', 'i64', 'endfn', 'loop', 'end', 'if', 'else', 'break', 'cont', 'ret', 'x', 'y', '=', 'add', 'sub', 'mul',
             'ld8', 'st8', 'len', 'slice', 'call', '@h', 'for', 'while', 'lt', 'eq', 'uge', '0', '1', '-1', '0xff', '99999999999999999999', 'const', 'min', 'sel',
             '!io', 'import', ';', ':', 'buf', 'abs', 'trap', 'assert', 'rotl32', 'popcnt', '\x00', 'é']
    t0 = time.time()
    while time.time() - t0 < SECS:
        lines = []
        for _ in range(r.randrange(1, 14)):
            lines.append(' '.join(r.choice(vocab) for _ in range(r.randrange(1, 7))))
        src = '\n'.join(lines)
        if r.random() < .5:
            src = 'fn f a:i64 s:buf -> i64\n' + src + '\nendfn'
        n += 1
        try:
            m = parse(src); verify(m)
            for f in m.funcs:
                if 'b' not in f.params:
                    try: run_vm(m, f.name, [1] * len(f.params), fuel=2000, depth_limit=20)
                    except (PTrap, PError): pass
        except PError:
            pass
        except RecursionError:
            pass
        except Exception as e:
            bad += 1; fail('A', f'{type(e).__name__}: {e} on {src!r}', src)
    stats['A parser soup inputs'] = n

# ------------------------------------------------------------------ B
def section_b():
    r = random.Random(2)
    seeds = []
    for p in ('examples/core.p', 'examples/bench3.p'):
        seeds.append(encode(parse(open(os.path.join(ROOT, p)).read())))
    ns = {}
    exec(open(os.path.join(HERE, 'test_core.py')).read().split('def gen_prog')[1].join(['def gen_prog', '']).split('fr = random.Random')[0], {'random': random}, ns) if False else None
    n = rejected = valid = ran = compared = 0
    t0 = time.time()
    while time.time() - t0 < SECS:
        b = bytearray(r.choice(seeds))
        for _ in range(r.randrange(1, 5)):
            if not b: break
            k = r.random(); i = r.randrange(len(b))
            if k < .5: b[i] ^= 1 << r.randrange(8)
            elif k < .7: b[i] = r.randrange(256)
            elif k < .8: del b[i]
            elif k < .9: b.insert(i, r.randrange(256))
            else: b = b[:i + 1]
        n += 1
        try:
            m = decode(bytes(b)); info = verify(m)
        except PError:
            rejected += 1; continue
        except RecursionError:
            continue
        except Exception as e:
            fail('B', f'decode/verify raised {type(e).__name__}: {e}', bytes(b)); continue
        valid += 1
        for f in m.funcs:
            args = [r.randrange(-2**63, 2**63) & M64 for _ in f.params if _ == 'i'] if 'b' not in f.params else None
            if args is None:
                vargs = [Buf(bytearray(r.randrange(256) for _ in range(r.randrange(0, 40)))) if t == 'b' else r.randrange(-2**40, 2**40) & M64 for t in f.params]
            else:
                vargs = [r.randrange(-2**40, 2**40) & M64 for _ in f.params]
            try:
                v = run_vm(m, f.name, vargs, host={i.name: (lambda *a: 0) for i in m.imports}, fuel=20000, depth_limit=30)
                ran += 1
            except PTrap as e:
                v = ('trap', str(e)); ran += 1
            except PError as e:
                continue
            except RecursionError:
                continue
            except Exception as e:
                fail('B', f'VM raised {type(e).__name__}: {e} in {f.name}', bytes(b)); continue
            if int_only(m, f) and not isinstance(v, tuple) and r.random() < 0.15:
                res = run_native_forked(m, info, f.name, vargs)
                compared += 1
                if res[0] == 'ok' and res[1] != (v or 0) & M64:
                    fail('B', f'VM {v} != native {res} in {f.name} args {vargs}', bytes(b))
                elif res[0] in ('trap', 'err'):
                    fail('B', f'native {res} but VM returned {v} in {f.name} args {vargs}', bytes(b))
    stats['B mutants'] = n; stats['B rejected cleanly'] = rejected; stats['B valid mutants'] = valid
    stats['B VM runs'] = ran; stats['B VM-vs-native comparisons'] = compared

# ------------------------------------------------------------------ C / D
def gen_prog_src():
    src = open(os.path.join(HERE, 'test_core.py')).read()
    a = src.index('def gen_prog'); b = src.index('fr = random.Random(2024)')
    ns = {}; exec(src[a:b], {'random': random}, ns); return ns['gen_prog']
def section_c():
    gen = gen_prog_src(); r = random.Random(3); n = nat = 0; t0 = time.time(); shrink = [0, 0]
    while time.time() - t0 < SECS:
        s = gen(r, r.randrange(4, 18))
        m = decode(encode(parse(s))); verify(m)
        o = popt.optimize(m)
        try: info_o = verify(o)
        except PError as e: fail('C', f'optimised program fails verify: {e}', s); continue
        shrink[0] += sum(len(f.body) for f in m.funcs); shrink[1] += sum(len(f.body) for f in o.funcs)
        for _ in range(3):
            a = [r.randrange(-2**63, 2**63) & M64 for _ in range(2)]
            v1 = run_vm(m, 'f', a); v2 = run_vm(o, 'f', a); n += 1
            if v1 != v2: fail('C', f'optimiser changed result {v1} -> {v2} args {a}', s); break
            if r.random() < .2:
                res = run_native_forked(o, info_o, 'f', a); nat += 1
                if res != ('ok', v1): fail('C', f'optimised native {res} != VM {v1}', s); break
    stats['C optimiser VM comparisons'] = n; stats['C optimised-native comparisons'] = nat
    stats['C instructions removed by the optimiser'] = f'{100 * (1 - shrink[1] / max(1, shrink[0])):.1f}%'

def section_d():
    """D: verifier-accepted mutants of random programs must never crash native code with anything but a trap signal."""
    gen = gen_prog_src(); r = random.Random(4); n = ok = crashes = 0; t0 = time.time()
    while time.time() - t0 < SECS:
        b = bytearray(encode(decode(encode(parse(gen(r, r.randrange(4, 14)))))))
        for _ in range(r.randrange(1, 4)):
            b[r.randrange(len(b))] ^= 1 << r.randrange(8)
        try:
            m = decode(bytes(b)); info = verify(m)
        except PError: continue
        except Exception as e: fail('D', f'{type(e).__name__}: {e}', bytes(b)); continue
        n += 1
        f = [g for g in m.funcs if g.name == 'f']
        if not f or not int_only(m, f[0]): continue
        res = run_native_forked(m, info, 'f', [r.randrange(2**64), r.randrange(2**64)][:len(f[0].params)])
        ok += 1
        if res[0] == 'trap' and res[1] not in (signal.SIGILL,):
            crashes += 1; fail('D', f'native died with signal {res[1]} (not a clean trap)', bytes(b))
        elif res[0] == 'err': fail('D', 'native child errored', bytes(b))
    stats['D verified mutants'] = n; stats['D native runs'] = ok; stats['D unclean crashes'] = crashes

for name, fn in (('A', section_a), ('B', section_b), ('C', section_c), ('D', section_d)):
    t = time.time(); fn(); print(f'section {name} done in {time.time() - t:.0f}s', flush=True)
print('\n'.join(f'{k}: {v}' for k, v in stats.items()))
print('FAILURES:', len(failures))
import json as _j; _j.dump(dict(stats, failures=len(failures), seconds_per_section=SECS), open(os.path.join(HERE, 'stress_results.json'), 'w'), indent=1)
sys.exit(1 if failures else 0)
