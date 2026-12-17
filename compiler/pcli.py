#!/usr/bin/env python3
"""p: the P-Type toolchain.
  p version                             print the version
  p check FILE [--json]                 preprocess, parse, verify; --json gives machine-readable diagnostics for AI tools
  p run FILE FN [ARG...] [--target T]   T = auto (default) | vm | x86_64. ARG: integer, float like 2.5f, s:TEXT, hex:BYTES, zero:N
  p build FILE -o OUT [--target T]      T = portable (PTH1/PTH2, default) | x86_64 | aarch64 | riscv64 ; add --no-inline --no-learn --keep-all
  p bundle FILE FN ARG... -o F.json     reproducible bug bundle (source, args, forensic trace)
  p explain CODE | p codes              what an error code means and the usual fixes
  Report options (any command): --report off|min|normal|verbose|forensic  --format text|json|ai  --mode dev|test|release
  p ir FILE                             optimised IR
  p fmt FILE [-w]                       canonical formatting of core P (indentation)
  p tune FILE FN SPEC...                genetic search of compiler genes for FN, e.g. b:1000000 i:0 ; records into profiles.json
  p targets                             show host, backends and what is tested
  p dp FILE.dp [-o out.html|out.svg]    render a dP design file (see docs/dP.md)
  p test FILE [--bench]                 tP: run test blocks (VM and native), fuzz targets (VM vs native) and benchmarks
  p op FILE [-o OUT.p]                  oP: expand motion sugar (slot/spring/anim/track/play) to core P that the self-hosted compiler reads
  p x SCRIPT.xp                         xP: run a script (top-level statements, say/print built-ins)
Exit code 0 = ok, 1 = rejected or trapped."""
import sys, os, re, json, platform, ctypes, mmap, struct
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from pcore import *
import popt, ppre, plearn, preport

def front(path, inline=True, learn=True, keep_all=False):
    src = open(path).read()
    here = os.path.dirname(os.path.abspath(path)); root = ppre.project_root(here)
    ppre.PRAGMAS.clear()
    text, designs, deps = ppre.preprocess(src, root, search=[here], path=path)
    dbg = None
    try:
        dbg = parse(text); verify(dbg)
        mod = decode(encode(dbg))
    except PError as e:
        e.text, e.mod = text, dbg
        raise
    if not keep_all: mod = ppre.shake(mod)
    ninl = 0
    if inline: mod, ninl = popt.inline(mod)
    flags, back, srcs = plearn.plan(mod, use=learn)
    mod = popt.optimize(mod, per_fn=flags); verify(mod)
    return mod, dict(dbg=dbg, text=text, designs=designs, deps=deps, back=back, srcs=srcs, inlined=ninl)

def front_bare(path):
    """the front end for --target aarch64-bare: no portable encoding (the hardware forms have none), no inlining"""
    src = open(path).read()
    here = os.path.dirname(os.path.abspath(path)); root = ppre.project_root(here)
    ppre.PRAGMAS.clear()
    text, designs, deps = ppre.preprocess(src, root, search=[here], path=path)
    mod = None
    try:
        mod = parse(text); verify(mod)
    except PError as e:
        e.text, e.mod = text, mod
        raise
    return mod, dict(dbg=mod, text=text, designs=designs, deps=deps, back={}, srcs={}, inlined=0)

def diag(path, e):
    msg = str(e); m = re.match(r'(?:fn \S+, )?line (\d+): (.*)', msg) or re.match(r'fn (\S+), instr (\d+): (.*)', msg)
    d = dict(ok=False, error=msg)
    try:
        here = os.path.dirname(os.path.abspath(path)); text, _, _ = ppre.preprocess(open(path).read(), ppre.project_root(here), search=[here])
        mm = re.match(r'line (\d+):', msg)
        if mm:
            ln = int(mm.group(1)); d['line'] = ln; d['source'] = text.splitlines()[ln - 1].strip()
    except Exception: pass
    hint = re.search(r"\(did you mean '([^']+)'\?\)|\((declare it[^)]*)\)", msg)
    if hint: d['hint'] = hint.group(1) or hint.group(2)
    return d

def conv(a):
    if a.startswith('s:'): return bytearray(a[2:].encode())
    if a.startswith('hex:'): return bytearray.fromhex(a[4:])
    if a.startswith('zero:'): return bytearray(int(a[5:]))
    if re.fullmatch(r'-?\d+\.\d*([eE][-+]?\d+)?f?|-?\d+[eE][-+]?\d+f?', a):
        import struct; return struct.unpack('<q', struct.pack('<d', float(a.rstrip('f'))))[0]
    return int(a, 0)

def host_has_native():
    return platform.machine() in ('x86_64', 'AMD64') and sys.platform.startswith('linux')

class Native:
    """Loads a verified module as x86-64 machine code in this process. Every call runs on a fresh 1 MiB-aligned stack
    through the task runtime (compiler/rt/x86_64_task.asm), which also provides threads. Static regions are zeroed
    memory owned by this object; mmio regions are simulated device memory here (a kernel maps the real addresses)."""
    def __init__(self, mod, back=None):
        import px86, prt
        self.mod, info = mod, verify(mod)
        tb, self.toffs = prt.blob('x86_64_task')
        self.tmm = mmap.mmap(-1, (len(tb) + 4095) // 4096 * 4096, prot=7); self.tmm[:len(tb)] = tb
        self.tbase = ctypes.addressof(ctypes.c_char.from_buffer(self.tmm))
        host = {'thread.spawn': self.tbase + self.toffs['spawn'], 'thread.join': self.tbase + self.toffs['join']}
        code, self.offs = px86.compile_module(mod, info, host, 0, back, aligned_stack=True)
        self.mm = mmap.mmap(-1, (len(code) + 4095) // 4096 * 4096, prot=7); self.mm[:len(code)] = code
        self.base = ctypes.addressof(ctypes.c_char.from_buffer(self.mm))
        self.regions = []
        for r in mod.regions:
            m = mmap.mmap(-1, (r.size + 4095) // 4096 * 4096, prot=3)          # page aligned, zeroed
            self.regions.append(m)
        for at, ri in px86.compile_module.regions:
            self.mm[at:at + 8] = struct.pack('<Q', ctypes.addressof(ctypes.c_char.from_buffer(self.regions[ri])))
        if TASK_FN in self.offs:
            self.tmm[self.toffs['TASK']:self.toffs['TASK'] + 8] = struct.pack('<Q', self.base + self.offs[TASK_FN])
        self.run_fn = ctypes.CFUNCTYPE(ctypes.c_int64, ctypes.c_void_p, ctypes.c_void_p)(self.tbase + self.toffs['run'])

    def region(self, name):
        return self.regions[self.mod.region(name)]

    def call(self, name, raw):
        f = self.mod.funcs[self.mod.func(name)]
        flat, keep = [], []
        for t, a in zip(f.params, raw):
            if t == 'b':
                c = (ctypes.c_char * max(len(a), 1))(); c.raw = bytes(a) + b'\0' * (max(len(a), 1) - len(a)); keep.append((c, a))
                flat += [ctypes.addressof(c), len(a)]
            else: flat.append(a & M64)
        argv = (ctypes.c_uint64 * 6)(*(flat + [0] * (6 - len(flat))))
        r = self.run_fn(self.base + self.offs[name], ctypes.addressof(argv))
        for c, a in keep: a[:] = c.raw[:len(a)]
        return r


def run_native(mod, name, raw, back):
    return Native(mod, back).call(name, raw)

XP_PRELUDE = """static __XPN 32
fn xp_print n:i64 !os
  b = static __XPN
  i = 30
  neg = 0
  x = n
  if lt x 0
    neg = 1
    x = sub 0 x
  end
  st8 b 31 10
  loop
    d = urem x 10
    d = add d 48
    st8 b i d
    x = udiv x 10
    if eq x 0
      break
    end
    i = sub i 1
  end
  if ne neg 0
    i = sub i 1
    st8 b i 45
  end
  k = sub 32 i
  w = slice b i k
  syscall 1 1 w
endfn
"""
DECL = ('fn', 'const', 'static', 'struct', 'enum', 'table', 'bytes', 'use', 'import', 'mmio', 'device', 'sig', 'macro', 'test', 'bench', 'fuzz', 'pragma')
def xp_translate(src):
    """xP (Shell P-Type) script -> P-Type: declarations stay, top-level statements become main (with !os),
    `say "text"` writes a line, `print X` writes a number."""
    decl, body, strs, depth = [], [], [], 0
    for raw in src.splitlines():
        line = raw.split(';')[0].rstrip() if not raw.lstrip().startswith('say') else raw.rstrip()
        t = line.split()
        if not t: continue
        if depth == 0 and t[0] in DECL:
            if t[0] in ('fn', 'struct', 'enum', 'macro', 'test', 'bench', 'device') and not (t[0] in ('struct', 'enum') and t[-1] == 'end'):
                depth = 1
            decl.append(line); continue
        if depth:
            decl.append(line)
            if t[0] in ('endfn', 'endmacro', 'endtest', 'endbench') or (t[0] == 'end' and decl_kind_closes(decl)): depth = 0
            continue
        m = re.match(r'\s*say\s+"((?:[^"\\]|\\.)*)"\s*$', line)
        if m:
            data = m.group(1).encode().decode('unicode_escape').encode('latin-1') + b'\n'
            k = len(strs); strs.append(len(data))
            body.append(f'__sb = static __XS{k}')
            for j in range(0, len(data), 8):
                body.append(f'st64 __sb {j // 8} {int.from_bytes(data[j:j + 8].ljust(8, bytes(1)), "little")}')
            body.append(f'__sw = slice __sb 0 {len(data)}'); body.append('syscall 1 1 __sw'); continue
        if t[0] == 'print' and len(t) == 2:
            body.append(f'call xp_print {t[1]}'); continue
        body.append(line)
    out = [XP_PRELUDE] + [f'static __XS{k} {(n + 7) // 8 * 8}' for k, n in enumerate(strs)] + decl
    out += ['fn main -> i64 !os'] + ['  ' + b for b in body] + ['  ret 0', 'endfn']
    return '\n'.join(out) + '\n'

def decl_kind_closes(decl):
    """an `end` closes a struct/enum/device block, not an if/loop inside a fn"""
    for l in reversed(decl[:-1]):
        k = l.split()[0] if l.split() else ''
        if k in ('fn', 'test', 'bench', 'macro'): return False
        if k in ('struct', 'enum', 'device'): return True
    return False

def run_tests(mod, info, bench, rfmt):
    """tP: every `test` runs on the VM and natively and must pass on both; every `fuzz FN N` calls FN with N argument
    tuples (edge values and random) on both and needs identical results with no trap; `bench` blocks are timed natively."""
    import random, time
    tests = [f.name for f in mod.funcs if f.name.startswith('test_')]
    fuzzes = [(f.name, int(f.name.split('_')[1]), f.name.split('_', 2)[2]) for f in mod.funcs if re.match(r'fuzz_\d+_', f.name)]
    benches = [f.name for f in mod.funcs if f.name.startswith('bench_')]
    native = host_has_native() and not mod.imports
    results, fails = [], 0
    def in_child(fn):
        rd, wr = os.pipe(); pid = os.fork()
        if pid == 0:
            os.close(rd)
            try: os.write(wr, json.dumps(fn()).encode())
            except BaseException as e: os.write(wr, json.dumps({'error': str(e)}).encode())
            finally: os._exit(0)
        os.close(wr); data = b''
        while True:
            c = os.read(rd, 65536)
            if not c: break
            data += c
        os.close(rd); _, st = os.waitpid(pid, 0)
        if not data: return {'trap': f'signal {os.WTERMSIG(st) if os.WIFSIGNALED(st) else "?"}'}
        return json.loads(data)
    for name in tests:
        try: run_vm(mod, name, []); vm = 'pass'
        except PTrap as e: vm = f'trap: {e}'
        nat = 'skipped'
        if native:
            r = in_child(lambda: Native(mod, info['back']).call(name, []))
            nat = 'pass' if not isinstance(r, dict) else ('trap: ' + r.get('trap', r.get('error', '')))
        ok = vm == 'pass' and nat in ('pass', 'skipped'); fails += not ok
        results.append(dict(kind='test', name=name[5:], ok=ok, vm=vm, native=nat))
    rng = random.Random(1)
    EDGE = [0, 1, 2, 3, 7, 8, 63, 64, 255, 256, 65535, 2**31 - 1, 2**31, 2**32 - 1, 2**63 - 1, 2**63, 2**64 - 1, 2**64 - 2]
    for fname, runs, target in fuzzes:
        fi = mod.func(target)
        if fi is None or any(t != 'i' for t in mod.funcs[fi].params):
            results.append(dict(kind='fuzz', name=target, ok=False, why='fuzz targets take integer parameters only')); fails += 1; continue
        np_ = len(mod.funcs[fi].params)
        argsets = [[rng.choice(EDGE) if rng.random() < 0.3 else rng.getrandbits(64) for _ in range(np_)] for _ in range(runs)]
        vmr = []
        for a in argsets:
            try: vmr.append(run_vm(mod, target, list(a)) & M64)
            except PTrap as e: vmr.append('trap: ' + str(e))
        natr = in_child(lambda: [Native(mod, info['back']).call(target, a) & M64 for a in argsets]) if native else vmr
        bad = [(a, v, w) for a, v, w in zip(argsets, vmr, natr if isinstance(natr, list) else [natr] * runs) if v != w or isinstance(v, str)]
        ok = not bad; fails += not ok
        results.append(dict(kind='fuzz', name=target, ok=ok, runs=runs, first_failure=None if ok else dict(args=bad[0][0], vm=bad[0][1], native=bad[0][2])))
    if bench and native:
        for name in benches:
            r = in_child(lambda: [(lambda n_: (time.perf_counter(), n_.call(name, []), time.perf_counter()))(Native(mod, info['back'])) for _ in range(5)])
            ms = min((b - a) * 1000 for a, _, b in r) if isinstance(r, list) else None
            results.append(dict(kind='bench', name=name[6:], ok=ms is not None, ms=ms))
    if rfmt != 'text':
        print(json.dumps(dict(ok=fails == 0, results=results)))
    else:
        for r in results:
            mark = 'PASS' if r['ok'] else 'FAIL'
            if r['kind'] == 'test': print(f"{mark} test {r['name']}   vm: {r['vm']}   native: {r['native']}")
            elif r['kind'] == 'fuzz': print(f"{mark} fuzz {r['name']}   {r.get('runs', 0)} runs, VM and native agree" + ('' if r['ok'] else f"   first failure: {r.get('first_failure') or r.get('why')}"))
            else: print(f"BENCH {r['name']}   {r['ms']:.3f} ms (best of 5, native)")
        nt = sum(r['kind'] == 'test' for r in results); nf = sum(r['kind'] == 'fuzz' for r in results)
        print(f"tP: {nt} tests, {nf} fuzz targets, {sum(r['kind'] == 'bench' for r in results)} benchmarks, {fails} failures")
    return 1 if fails else 0

FMT_OPEN = ('loop', 'if', 'for', 'while', 'switch', 'fn', 'struct', 'enum')
def fmt(text):
    out, d = [], 0
    for line in text.splitlines():
        code, _, com = line.partition(';'); t = code.strip()
        if not t:
            out.append(line.strip() and ('; ' + com.strip()) if com else ''); continue
        k = t.split()[0]
        if k in ('end', 'endfn', 'endswitch', 'enddesign'): d = max(0, d - 1)
        if k in ('else', 'case', 'default'): ind = '  ' * max(0, d - 1)
        else: ind = '  ' * d
        if k == 'struct' and t.split()[-1] == 'end': pass
        elif k == 'enum' and t.split()[-1] == 'end': pass
        out.append(ind + t + (('   ; ' + com.strip()) if com.strip() else ''))
        if k in FMT_OPEN and not (k in ('struct', 'enum') and t.split()[-1] == 'end'): d += 1
    return '\n'.join(out) + '\n'

def main(argv):
    if not argv or argv[0] in ('-h', '--help', 'help'):
        print(__doc__); return 0
    cmd, rest = argv[0], argv[1:]
    if cmd in ('version', '--version', '-V'):
        v = open(os.path.join(os.path.dirname(HERE), 'VERSION')).read().strip()
        print(f'P-Type {v} (reference toolchain; self-hosted compiler: bin/pc)'); return 0
    flag = lambda n: n in rest
    def opt(n, d=None):
        return rest[rest.index(n) + 1] if n in rest else d
    if cmd == 'targets':
        print(f'host: {platform.machine()} {sys.platform}')
        print('backends:\n  vm        portable reference interpreter (everywhere Python runs)\n  x86_64    native code, tested on this host: ' + ('yes' if host_has_native() else 'no (host is not Linux x86-64)'))
        print('  aarch64   native code, cross-compiled; tested under QEMU user-mode (no host calls or threads yet)')
        print('  riscv64   native code (RV64GC), cross-compiled; tested under QEMU user-mode (no host calls or threads yet)')
        print('  portable  PTH1 binary: verified again at load, then compiled for whatever machine loads it')
        print('not yet: x86-32, arm32, wasm')
        return 0
    if cmd == 'dp':
        import dp
        return dp.main(rest)
    if cmd == 'op':
        here = os.path.dirname(os.path.abspath(rest[0])); ppre.PRAGMAS.clear()
        try: text, _, _ = ppre.preprocess(open(rest[0]).read(), ppre.project_root(here), search=[here], path=rest[0])
        except PError as e: print(f'oP: {e}'); return 1
        o = rest[rest.index('-o') + 1] if '-o' in rest else None
        if o: open(o, 'w').write(str(text))
        else: sys.stdout.write(str(text))
        return 0
    if cmd == 'fmt':
        t = fmt(open(rest[0]).read())
        if flag('-w'): open(rest[0], 'w').write(t)
        else: sys.stdout.write(t)
        return 0
    if cmd == 'explain':
        print(preport.explain(rest[0] if rest else 'E-GENERIC')); return 0
    if cmd == 'bundle':   # p bundle FILE FN ARGS... -o bundle.json : a reproducible bug report
        ppre.MODE = 'dev'; pos = [a for k, a in enumerate(rest) if not a.startswith('--') and not (k and rest[k - 1] in ('-o',)) and a != '-o']
        path, name, raw = pos[0], pos[1], [conv(a) for a in pos[2:]]
        try: mod, info = front(path, inline=False, learn=False)
        except PError as e: print(preport.render_diag(e, getattr(e, 'text', None), getattr(e, 'mod', None), 'forensic', 'json', path)[1]); return 1
        r, rep = preport.run_checked(info['dbg'], info['text'], name, [bytearray(a) if isinstance(a, bytearray) else a for a in raw], level='forensic', fmt='json')
        b = dict(tool='p', fn=name, args=[a.hex() if isinstance(a, bytearray) else a for a in raw], source=open(path).read(), result=r, report=rep[0] if rep else None, replay=f'p run {path} {name} ' + ' '.join(pos[2:]) + ' --report forensic')
        out = opt('-o', 'bug-bundle.json'); open(out, 'w').write(json.dumps(b, indent=1)); print(f'wrote {out} ({"TRAP " + rep[0]["code"] if rep else "no trap: result " + str(r)})'); return 0
    if cmd == 'codes':
        for c in preport.CATALOG: print(c, '-', preport.CATALOG[c][1])
        return 0
    if not rest: print(__doc__); return 1
    path = rest[0]
    if cmd == 'x':
        import tempfile
        tmp = os.path.join(os.path.dirname(os.path.abspath(path)), '.xp_' + os.path.basename(path) + '.p')
        open(tmp, 'w').write(xp_translate(open(path).read()))
        try:
            mod, info = front(tmp)
        except PError as e:
            print(f'xP: {e}'); return 1
        finally:
            os.remove(tmp)
        sys.stdout.flush()
        if host_has_native():
            r = Native(mod, info['back']).call('main', [])
        else:
            r = run_vm(mod, 'main', [], host={'__syscall__': lambda n, *a: (sys.stdout.write(bytes(a[1].b if hasattr(a[1], 'b') else b'').decode()) or 0)})
        return int(r) & 255
    ppre.MODE = opt('--mode') or os.environ.get('P_MODE') or 'dev'
    rfmt = preport.resolve_format(opt('--format') or ('json' if flag('--json') else None))
    toml = None
    try:
        import tomllib
        pt = os.path.join(ppre.project_root(os.path.dirname(os.path.abspath(path))), 'p.toml')
        if os.path.exists(pt):
            tm = tomllib.load(open(pt, 'rb'))
            toml = tm.get('report', {}).get('level'); ppre.MODE = opt('--mode') or os.environ.get('P_MODE') or tm.get('build', {}).get('mode', ppre.MODE)
    except Exception: pass
    try:
        if cmd == 'build' and opt('--target') == 'aarch64-bare':
            mod, info = front_bare(path)
        else:
            mod, info = front(path, inline=not flag('--no-inline'), learn=not flag('--no-learn'), keep_all=flag('--keep-all') or cmd == 'test')
    except (PError, OSError) as e:
        level, _ = preport.resolve_level(opt('--report'), ppre.MODE, ppre.PRAGMAS.get('report'), toml)
        if isinstance(e, PError) and level != 'off':
            d, txt = preport.render_diag(e, getattr(e, 'text', None), getattr(e, 'mod', None), level, rfmt, path)
            print(txt)
        elif level == 'off': pass
        else: print(f'REJECTED: {e}')
        return 1
    level, _ = preport.resolve_level(opt('--report'), ppre.MODE, ppre.PRAGMAS.get('report'), toml)
    if cmd == 'check':
        n = sum(len(f.body) for f in mod.funcs)
        if flag('--json'):
            print(json.dumps(dict(ok=True, functions=[dict(name=f.name, params=f.params, ret=f.ret, caps=list(f.caps)) for f in mod.funcs], instructions=n, pth1_bytes=len(encode(mod)), inlined=info['inlined'], designs=len(info['designs']), gene_sources=info['srcs'])))
        else:
            print(f'OK: {len(mod.funcs)} fn, {len(mod.imports)} imports, {n} instructions, {len(encode(mod))} bytes as PTH1, {info["inlined"]} call sites inlined, {len(info["designs"])} dP blocks')
        return 0
    if cmd == 'test':
        return run_tests(mod, info, flag('--bench'), rfmt)
    if cmd == 'ir':
        for f in mod.funcs:
            print(f'fn {f.name} params={f.params} ret={f.ret} caps={list(f.caps)}  genes: {info["srcs"][f.name]}')
            for i, ins in enumerate(f.body): print(f'  {i:3d} {ins}')
        return 0
    if cmd == 'build':
        out = opt('-o'); tgt = opt('--target', 'portable')
        if not out: print('build needs -o OUT'); return 1
        if tgt == 'portable':
            open(out, 'wb').write(encode(mod)); print(f'wrote {out}: {len(encode(mod))} bytes ({encode(mod)[:4].decode()}, portable)')
        elif tgt == 'aarch64-bare':
            import pa64bare
            img, syms, lay = pa64bare.build(mod, verify(mod))
            open(out, 'wb').write(img)
            open(out + '.map', 'w').write(''.join(f'{a:#x} fn {n}\n' for n, a in sorted(syms.items(), key=lambda x: x[1]))
                                          + ''.join(f'{v:#x} {k}\n' for k, v in lay.items() if k != 'regions')
                                          + ''.join(f'{v:#x} region {k}\n' for k, v in lay['regions'].items()))
            print(f'wrote {out}: {len(img)} bytes aarch64 bare-metal image (load at {lay["base"]:#x}, boot with qemu-system-aarch64 -M virt -kernel) + {out}.map')
        elif tgt in ('x86_64', 'aarch64', 'riscv64'):
            import px86, pa64, prv64
            if tgt == 'x86_64':
                be = px86; code, offs = px86.compile_module(mod, verify(mod), {}, 0, info['back'])
            else:
                be = pa64 if tgt == 'aarch64' else prv64; code, offs = be.compile_module(mod, verify(mod), stack_limit=0)
            regs = getattr(be.compile_module, 'regions', [])
            open(out, 'wb').write(code)
            open(out + '.map', 'w').write(''.join(f'fn {n} {o}\n' for n, o in offs.items()) + ''.join(f'limit {o}\n' for o in be.compile_module.patches)
                                          + ''.join(f'region {o} {mod.regions[r].size} {mod.regions[r].kind} {mod.regions[r].base:#x}\n' for o, r in regs))
            open(out + '.pbin', 'wb').write(encode(mod)); print(f'wrote {out}: {len(code)} bytes {tgt} + {out}.map + {out}.pbin (portable)')
        else:
            print(f'unknown target {tgt!r}; see: p targets'); return 1
        return 0
    if cmd == 'tune':
        name, spec = rest[1], rest[2:]
        e = plearn.tune_fn(mod, name, spec)
        db = [x for x in plearn.load() if x['hash'] != e['hash']] + [e]; plearn.save(db)
        print(f"{name}: default {e['default_ms']} ms, tuned {e['tuned_ms']} ms, gain {e['gain']:+.1f}%, genes {e['genes'] or 'default'} (saved to profiles.json)")
        return 0
    if cmd == 'run':
        VALOPT = ('--target', '--report', '--format', '--mode', '-o')
        pos = [a for k, a in enumerate(rest) if not a.startswith('--') and not (k and rest[k - 1] in VALOPT)]
        name, raw = pos[1], [conv(a) for a in pos[2:]]
        tgt = opt('--target', 'auto')
        if mod.func(name) is None:
            print(f'REJECTED: no function {name!r}; have {[f.name for f in mod.funcs]}'); return 1
        f = mod.funcs[mod.func(name)]
        if len(raw) != len(f.params): print(f'REJECTED: {name} takes {len(f.params)} arguments, got {len(raw)}'); return 1
        native = tgt == 'x86_64' or (tgt == 'auto' and host_has_native() and not mod.imports)
        mk = lambda: [Buf(bytearray(a)) if isinstance(a, bytearray) else a & M64 for a in raw]
        def vm_run(hook_level=None):
            r = run_vm(mod, name, mk())
            return None if f.ret is None else s64(r or 0)
        def replay(why):
            r, rep = preport.run_checked(info['dbg'], info['text'], name, [bytearray(a) if isinstance(a, bytearray) else a for a in raw], level=max(level, 'normal', key=preport.LEVELS.index) if level != 'off' else 'normal', fmt=rfmt)
            if rep is None: return emit(dict(ok=False, code='E-NATIVE-TRAP', message=why + '; the checked VM did not reproduce it'), why)
            d, txt = rep
            if level != 'off': print(txt)
            return 1
        def emit(d, txt):
            print(txt); return 1
        try:
            if native:
                rd, wr = os.pipe(); pid = os.fork()
                if pid == 0:
                    os.close(rd)
                    try:
                        r = run_native(mod, name, raw, info['back']); os.write(wr, str(r).encode())
                    finally: os._exit(0)
                os.close(wr); data = os.read(rd, 100); _, st = os.waitpid(pid, 0); os.close(rd)
                if not data:
                    return replay(f'native code trapped (signal {os.WTERMSIG(st) if os.WIFSIGNALED(st) else "?"}); replayed in the checked VM')
                r = int(data)
            else:
                r = vm_run()
        except PTrap as e:
            r, rep = preport.run_checked(info['dbg'], info['text'], name, [bytearray(a) if isinstance(a, bytearray) else a for a in raw], level=level if level != 'off' else 'min', fmt=rfmt)
            if rep is None:
                print(f'TRAP: {e}'); return 1
            if level != 'off': print(rep[1])
            return 1
        if flag('--json') or rfmt != 'text': print(json.dumps(dict(ok=True, result=None if f.ret is None else r)))
        else: print('ok' if f.ret is None else r)
        return 0
    print(__doc__); return 1

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
