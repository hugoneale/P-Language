#!/usr/bin/env python3
"""ppm: the P package manager.
  ppm init NAME                 create p.toml and src/lib.p
  ppm add NAME[@REQ] [--path DIR | --git URL [--rev R]]   add a dependency and install it
  ppm remove NAME               drop a dependency
  ppm install                   resolve, fetch, verify hashes, write p.lock and p_modules/ (uses p.lock when present)
  ppm update [NAME]             re-resolve to the newest allowed versions
  ppm tree                      dependency tree        ppm list    installed packages
  ppm publish [--registry R]    pack this package into a registry (directory or http(s) URL served statically)
  ppm search TEXT               search the registry
  ppm audit                     capabilities each dependency really uses vs what it declares vs what this project allows
  ppm verify                    check p_modules/ against the hashes in p.lock
  ppm test                      run every `fn test_*` (returns 1 = pass) in tests/*.p
Registry: $PPM_REGISTRY, or [registry] path in p.toml, or ~/.ppm/registry. It is a plain directory (index.json + pkgs/NAME/VERSION.tar.gz),
so any static file server is a registry.
Security: every package is pinned by sha256 in p.lock; a package that declares or uses a capability (!cap) not listed in this project's
[capabilities] allow = [...] is refused at install time."""
import os, sys, re, json, io, shutil, tarfile, hashlib, tempfile, subprocess, urllib.request
try: import tomllib
except ImportError: tomllib = None
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)

class PpmError(Exception): pass

# ---------------------------------------------------------------- semver
def ver(s):
    m = re.fullmatch(r'(\d+)\.(\d+)\.(\d+)', s.strip())
    if not m: raise PpmError(f"bad version '{s}' (use MAJOR.MINOR.PATCH)")
    return tuple(int(x) for x in m.groups())

def satisfies(v, req):
    v = ver(v) if isinstance(v, str) else v
    for part in [p.strip() for p in req.split(',') if p.strip()] or ['*']:
        if part == '*': continue
        m = re.fullmatch(r'(\^|~|>=|<=|>|<|=)?\s*(\d+(?:\.\d+){0,2})', part)
        if not m: raise PpmError(f"bad version requirement '{part}'")
        op, x = m.group(1) or '^', m.group(2)
        nums = [int(n) for n in x.split('.')]; t = tuple(nums + [0] * (3 - len(nums)))
        if op == '=': ok = v == t if len(nums) == 3 else v[:len(nums)] == tuple(nums)
        elif op == '>=': ok = v >= t
        elif op == '>': ok = v > t
        elif op == '<=': ok = v <= t
        elif op == '<': ok = v < t
        elif op == '~': ok = t <= v < (t[0], t[1] + 1, 0)
        else:
            hi = (t[0] + 1, 0, 0) if t[0] > 0 else ((0, t[1] + 1, 0) if t[1] > 0 else (0, 0, t[2] + 1))
            ok = t <= v < hi
        if not ok: return False
    return True

# ---------------------------------------------------------------- manifest
def read_toml(path):
    if tomllib is None: raise PpmError("Python 3.11+ is needed to read p.toml")
    with open(path, 'rb') as f: return tomllib.load(f)

def write_manifest(path, m):
    def val(v):
        if isinstance(v, str): return json.dumps(v)
        if isinstance(v, bool): return 'true' if v else 'false'
        if isinstance(v, list): return '[' + ', '.join(val(x) for x in v) + ']'
        if isinstance(v, dict): return '{ ' + ', '.join(f'{k} = {val(x)}' for k, x in v.items()) + ' }'
        return str(v)
    out = []
    for sec, body in m.items():
        out.append(f'[{sec}]')
        for k, v in body.items(): out.append(f'{k} = {val(v)}')
        out.append('')
    open(path, 'w').write('\n'.join(out))

def load_manifest(root):
    p = os.path.join(root, 'p.toml')
    if not os.path.exists(p): raise PpmError("no p.toml here (run: ppm init NAME)")
    m = read_toml(p); m.setdefault('dependencies', {}); m.setdefault('capabilities', {}); return m

# ---------------------------------------------------------------- packing and hashing
def pkg_files(d):
    out = []
    for r, ds, fs in os.walk(d):
        ds[:] = sorted(x for x in ds if x not in ('p_modules', '.git', '__pycache__'))
        for f in sorted(fs):
            if f in ('p.lock',) or f.endswith('.tar.gz'): continue
            out.append(os.path.relpath(os.path.join(r, f), d))
    return sorted(out)

def tree_hash(d):
    h = hashlib.sha256()
    for rel in pkg_files(d):
        h.update(rel.encode() + b'\0' + hashlib.sha256(open(os.path.join(d, rel), 'rb').read()).digest())
    return h.hexdigest()

def pack(d):
    import gzip
    bio = io.BytesIO()
    with gzip.GzipFile(fileobj=bio, mode='wb', mtime=0) as gz, tarfile.open(fileobj=gz, mode='w') as t:
        for rel in pkg_files(d):
            ti = tarfile.TarInfo(rel); data = open(os.path.join(d, rel), 'rb').read(); ti.size = len(data); ti.mtime = 0; ti.mode = 0o644
            t.addfile(ti, io.BytesIO(data))
    return bio.getvalue()

def unpack(data, dest):
    os.makedirs(dest, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as t:
        for m in t.getmembers():
            target = os.path.realpath(os.path.join(dest, m.name))
            if not m.isfile() or not target.startswith(os.path.realpath(dest) + os.sep):
                raise PpmError(f"refusing unsafe path in package: {m.name}")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            open(target, 'wb').write(t.extractfile(m).read())

# ---------------------------------------------------------------- capabilities used by source
def caps_in_source(d):
    caps = set()
    for rel in pkg_files(d):
        if rel.endswith('.p'):
            for line in open(os.path.join(d, rel)).read().splitlines():
                code = line.split(';')[0]
                if code.lstrip().startswith(('fn ', 'import ')): caps |= {t[1:] for t in code.split() if t.startswith('!')}
    return caps

# ---------------------------------------------------------------- registry
class Registry:
    def __init__(self, loc):
        self.loc = loc.rstrip('/'); self.remote = loc.startswith(('http://', 'https://'))
    def _read(self, rel):
        if self.remote:
            with urllib.request.urlopen(self.loc + '/' + rel, timeout=20) as r: return r.read()
        return open(os.path.join(self.loc, rel), 'rb').read()
    def index(self):
        try: return json.loads(self._read('index.json'))
        except (OSError, ValueError): return {}
    def fetch(self, name, version):
        return self._read(f'pkgs/{name}/{version}.tar.gz')
    def publish(self, name, version, data, meta):
        if self.remote: raise PpmError("publishing to an http registry is not supported; publish to a directory and serve it")
        os.makedirs(os.path.join(self.loc, 'pkgs', name), exist_ok=True)
        path = os.path.join(self.loc, 'pkgs', name, f'{version}.tar.gz')
        if os.path.exists(path): raise PpmError(f"{name} {version} is already published (versions are immutable; bump the version)")
        open(path, 'wb').write(data)
        idx = self.index(); idx.setdefault(name, {})[version] = meta
        open(os.path.join(self.loc, 'index.json'), 'w').write(json.dumps(idx, indent=1, sort_keys=True))

def registry_for(root, m=None):
    loc = os.environ.get('PPM_REGISTRY') or ((m or {}).get('registry', {}) or {}).get('path') or os.path.expanduser('~/.ppm/registry')
    if not loc.startswith(('http://', 'https://')) and not os.path.isabs(loc): loc = os.path.join(root, loc)
    return Registry(loc)

# ---------------------------------------------------------------- resolution
def spec_of(dep):
    return dep if isinstance(dep, dict) else {'version': dep}

def resolve(root, m, reg, locked=None):
    """returns {name: dict(version, source, deps, files_dir?)}; dependency specs may be a version req, {path=}, or {git=}"""
    cons, chosen, srcs, queue = {}, {}, {}, []
    def add(name, spec, who):
        cons.setdefault(name, []).append((who, spec)); queue.append(name)
    for n, d in m['dependencies'].items(): add(n, spec_of(d), m['package']['name'])
    idx = None
    seen_iter = 0
    while queue:
        seen_iter += 1
        if seen_iter > 500: raise PpmError("dependency resolution did not converge")
        name = queue.pop(0); specs = cons[name]
        local = [s for _, s in specs if 'path' in s or 'git' in s]
        if local:
            s = local[0]
            if 'path' in s:
                d = os.path.realpath(os.path.join(root, s['path'])); pm = read_toml(os.path.join(d, 'p.toml'))
                info = dict(version=pm['package']['version'], source=f"path:{s['path']}", dir=d, deps=pm.get('dependencies', {}), manifest=pm)
            else:
                d = fetch_git(s['git'], s.get('rev')); pm = read_toml(os.path.join(d, 'p.toml'))
                info = dict(version=pm['package']['version'], source=f"git:{s['git']}@{s.get('rev', 'HEAD')}", dir=d, deps=pm.get('dependencies', {}), manifest=pm)
        else:
            if idx is None: idx = reg.index()
            if name not in idx: raise PpmError(f"package '{name}' not found in registry {reg.loc}")
            reqs = [s.get('version', '*') for _, s in specs]
            cands = [v for v in idx[name] if all(satisfies(v, r) for r in reqs)]
            if not cands:
                raise PpmError(f"no version of '{name}' satisfies all of: " + '; '.join(f"{w} wants {s.get('version', '*')}" for w, s in specs) + f" (available: {', '.join(sorted(idx[name], key=ver))})")
            v = max(cands, key=ver)
            if locked and name in locked and locked[name]['version'] in cands: v = locked[name]['version']
            info = dict(version=v, source='registry', deps=idx[name][v].get('deps', {}), sha256=idx[name][v]['sha256'], caps=idx[name][v].get('caps', []))
        if name in chosen and chosen[name]['version'] == info['version']: continue
        chosen[name] = info
        for dn, dd in info['deps'].items():
            if not any(w == name for w, _ in cons.get(dn, [])): add(dn, spec_of(dd), name)
            else: queue.append(dn)
    return chosen

def fetch_git(url, rev):
    d = tempfile.mkdtemp(prefix='ppm-git-')
    subprocess.check_call(['git', 'clone', '-q', url, d], stderr=subprocess.DEVNULL)
    if rev: subprocess.check_call(['git', '-C', d, 'checkout', '-q', rev], stderr=subprocess.DEVNULL)
    return d

# ---------------------------------------------------------------- commands
def src_dir(d): return os.path.join(d, 'src') if os.path.isdir(os.path.join(d, 'src')) else d

def install(root, update=False, quiet=False):
    m = load_manifest(root); reg = registry_for(root, m)
    lockp = os.path.join(root, 'p.lock')
    locked = {} if update or not os.path.exists(lockp) else {p['name']: p for p in json.load(open(lockp))['packages']}
    plan = resolve(root, m, reg, locked)
    allow = set(m['capabilities'].get('allow', []))
    out, mods = [], os.path.join(root, 'p_modules')
    shutil.rmtree(mods, ignore_errors=True); os.makedirs(mods)
    for name, info in sorted(plan.items()):
        tmp = tempfile.mkdtemp(prefix='ppm-')
        try:
            if info['source'] == 'registry':
                data = reg.fetch(name, info['version'])
                want = locked.get(name, {}).get('sha256') or info['sha256']
                if hashlib.sha256(data).hexdigest() != info['sha256'] or (name in locked and locked[name]['version'] == info['version'] and hashlib.sha256(data).hexdigest() != want):
                    raise PpmError(f"HASH MISMATCH for {name} {info['version']}: the registry content changed. Refusing to install.")
                unpack(data, tmp); d = tmp; h = hashlib.sha256(data).hexdigest()
            else:
                d = info['dir']; h = tree_hash(d)
                if name in locked and locked[name].get('tree') and locked[name]['tree'] != h:
                    raise PpmError(f"HASH MISMATCH for {name}: source changed since p.lock was written (run: ppm update {name})")
            used, declared = caps_in_source(d), set(info.get('manifest', {}).get('capabilities', {}).get('requires', [])) if 'manifest' in info else set(info.get('caps', []))
            bad = (used | declared) - allow
            if bad: raise PpmError(f"{name} {info['version']} needs capabilities {sorted(bad)} which this project does not allow. Add them under [capabilities] allow = [...] in p.toml only if you trust the package.")
            if used - declared: raise PpmError(f"{name} {info['version']} uses capabilities {sorted(used - declared)} it does not declare in [capabilities] requires")
            dest = os.path.join(mods, name); shutil.copytree(src_dir(d), dest, ignore=shutil.ignore_patterns('p_modules', '.git', 'tests'))
            out.append(dict(name=name, version=info['version'], source=info['source'], sha256=h, tree=tree_hash(dest), deps=sorted(info['deps'])))
            if not quiet: print(f"  {name} {info['version']}  ({info['source']})")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    json.dump(dict(lock_version=1, packages=out), open(lockp, 'w'), indent=1)
    return out

def cmd_init(root, name):
    os.makedirs(os.path.join(root, 'src'), exist_ok=True)
    write_manifest(os.path.join(root, 'p.toml'), {'package': {'name': name, 'version': '0.1.0', 'description': ''}, 'dependencies': {}, 'capabilities': {'allow': [], 'requires': []}})
    lib = os.path.join(root, 'src', 'lib.p')
    if not os.path.exists(lib): open(lib, 'w').write('; library entry point\nfn answer -> i64\n  ret 42\nendfn\n')
    print(f'created {name}: p.toml, src/lib.p')

def cmd_publish(root, reg_loc=None):
    m = load_manifest(root); pk = m['package']; name, version = pk['name'], pk['version']; ver(version)
    reg = Registry(reg_loc) if reg_loc else registry_for(root, m)
    import pcli
    for rel in pkg_files(src_dir(root)):                       # every module must verify before it can be published
        if rel.endswith('.p') and not rel.startswith(('tests/', 'tests' + os.sep)):
            sd = src_dir(root)
            mod_path = os.path.join(sd, rel)
            text = open(mod_path).read()
            if re.search(r'^\s*(fn|import)\s', text, re.M):
                import ppre
                from pcore import parse, verify, decode, encode
                t, _, _ = ppre.preprocess(text, root, search=[sd, root, os.path.join(root, 'p_modules')])
                try: verify(decode(encode(parse(t))))
                except Exception as e: raise PpmError(f"{rel} does not compile: {e}")
    used = caps_in_source(root); declared = set(m['capabilities'].get('requires', []))
    if used - declared: raise PpmError(f"uses capabilities {sorted(used - declared)} that [capabilities] requires does not list")
    data = pack(root)
    reg.publish(name, version, data, dict(sha256=hashlib.sha256(data).hexdigest(), deps=m['dependencies'], caps=sorted(declared), description=pk.get('description', '')))
    print(f'published {name} {version} to {reg.loc} ({len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()[:12]}...)')

def cmd_audit(root):
    m = load_manifest(root); allow = set(m['capabilities'].get('allow', [])); lock = json.load(open(os.path.join(root, 'p.lock')))['packages']
    bad = 0
    for p in lock:
        d = os.path.join(root, 'p_modules', p['name']); used = caps_in_source(d)
        flag = 'ok' if used <= allow else 'NOT ALLOWED'; bad += used > allow
        print(f"{p['name']:20s} {p['version']:8s} capabilities used: {sorted(used) or 'none (pure)'}  [{flag}]")
    return 1 if bad else 0

def cmd_verify(root):
    lock = json.load(open(os.path.join(root, 'p.lock')))['packages']; bad = 0
    for p in lock:
        d = os.path.join(root, 'p_modules', p['name'])
        ok = os.path.isdir(d) and tree_hash(d) == p['tree']
        print(f"{p['name']:20s} {'ok' if ok else 'MODIFIED OR MISSING'}"); bad += not ok
    return 1 if bad else 0

def cmd_test(root):
    import pcli, ppre
    from pcore import run_vm, PTrap
    tdir = os.path.join(root, 'tests'); total = failed = 0
    for f in sorted(os.listdir(tdir)) if os.path.isdir(tdir) else []:
        if not f.endswith('.p'): continue
        mod, _ = pcli.front(os.path.join(tdir, f), inline=False, learn=False, keep_all=True)
        for fn in mod.funcs:
            if fn.name.startswith('test_') and not fn.params:
                total += 1
                try: r = run_vm(mod, fn.name, [])
                except PTrap as e: r = f'trap: {e}'
                ok = r == 1; failed += not ok
                print(('PASS ' if ok else 'FAIL ') + f'{f}:{fn.name}' + ('' if ok else f' -> {r}'))
    print(f'{total - failed}/{total} passed'); return 1 if failed else 0

def tree(root):
    m = load_manifest(root); lock = {p['name']: p for p in json.load(open(os.path.join(root, 'p.lock')))['packages']} if os.path.exists(os.path.join(root, 'p.lock')) else {}
    print(f"{m['package']['name']} {m['package']['version']}")
    def walk(names, pre, seen):
        for i, n in enumerate(sorted(names)):
            last = i == len(names) - 1; p = lock.get(n)
            print(pre + ('└── ' if last else '├── ') + n + (' ' + p['version'] if p else ' (not installed)'))
            if p and n not in seen: walk(p['deps'], pre + ('    ' if last else '│   '), seen | {n})
    walk(list(m['dependencies']), '', set())

def main(argv):
    if not argv or argv[0] in ('-h', '--help'): print(__doc__); return 0
    cmd, a = argv[0], argv[1:]; root = os.getcwd()
    try:
        if cmd == 'init': cmd_init(root, a[0])
        elif cmd == 'add':
            m = load_manifest(root); name, _, req = a[0].partition('@')
            if '--path' in a: m['dependencies'][name] = {'path': a[a.index('--path') + 1]}
            elif '--git' in a:
                d = {'git': a[a.index('--git') + 1]}
                if '--rev' in a: d['rev'] = a[a.index('--rev') + 1]
                m['dependencies'][name] = d
            else:
                if not req:
                    idx = registry_for(root, m).index()
                    if name not in idx: raise PpmError(f"package '{name}' not found in the registry")
                    req = '^' + max(idx[name], key=ver)
                m['dependencies'][name] = req
            write_manifest(os.path.join(root, 'p.toml'), m); print(f"added {name}"); install(root)
        elif cmd == 'remove':
            m = load_manifest(root); m['dependencies'].pop(a[0], None); write_manifest(os.path.join(root, 'p.toml'), m); install(root)
        elif cmd == 'install': install(root); print('done')
        elif cmd == 'update': install(root, update=True); print('done')
        elif cmd in ('list',):
            for p in json.load(open(os.path.join(root, 'p.lock')))['packages']: print(f"{p['name']} {p['version']}  {p['source']}  sha256:{p['sha256'][:12]}")
        elif cmd == 'tree': tree(root)
        elif cmd == 'publish': cmd_publish(root, a[a.index('--registry') + 1] if '--registry' in a else None)
        elif cmd == 'search':
            for n, vs in sorted(registry_for(root, load_manifest(root) if os.path.exists('p.toml') else None).index().items()):
                if a[0].lower() in n.lower() or any(a[0].lower() in v.get('description', '').lower() for v in vs.values()):
                    top = max(vs, key=ver); print(f"{n} {top}  {vs[top].get('description', '')}")
        elif cmd == 'audit': return cmd_audit(root)
        elif cmd == 'verify': return cmd_verify(root)
        elif cmd == 'test': return cmd_test(root)
        else: print(__doc__); return 1
    except (PpmError, OSError, KeyError, IndexError) as e:
        print(f'ppm: {e}'); return 1
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
