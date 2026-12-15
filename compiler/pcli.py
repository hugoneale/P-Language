#!/usr/bin/env python3
"""p: the P toolchain.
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
        mod, info = front(path, inline=not flag('--no-inline'), learn=not flag('--no-learn'), keep_all=flag('--keep-all'))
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
