#!/usr/bin/env python3
"""Compiles and verifies every ```p block in docs/*.md and runs every ';; expect FN ARGS => RESULT' line (VM and native)."""
import os, re, sys, glob, ctypes, mmap
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, os.path.join(HERE, '..', 'compiler'))
ROOT = os.path.dirname(HERE) if os.path.basename(HERE) == 'tests' else HERE
from pcore import *
import popt, px86, ppre
fails = blocks = checks = 0
def conv(a): return bytearray(a[2:].encode()) if a.startswith('s:') else int(a, 0)
for path in sorted(glob.glob(os.path.join(ROOT, 'docs', '*.md'))):
    text = open(path).read()
    for m in re.finditer(r'```p\n(.*?)```', text, re.S):
        src = m.group(1); blocks += 1
        try:
            mod = parse(ppre.preprocess(src, ROOT)[0]); verify(mod); o = popt.optimize(mod); info = verify(o)
        except PError as e:
            fails += 1; print('FAIL', os.path.basename(path), e, '\n', src[:200]); continue
        for e in re.findall(r';; expect (.*)', src):
            lhs, rhs = e.split('=>'); parts = lhs.split(); name, raw = parts[0], [conv(a) for a in parts[1:]]
            want = int(rhs.strip(), 0) & M64
            got = run_vm(mod, name, [Buf(bytearray(a)) if isinstance(a, bytearray) else a & M64 for a in raw]) & M64
            got2 = run_vm(o, name, [Buf(bytearray(a)) if isinstance(a, bytearray) else a & M64 for a in raw]) & M64
            code, offs = px86.compile_module(o, info, {}, 0)
            mm = mmap.mmap(-1, (len(code) + 4095) // 4096 * 4096, prot=7); mm[:len(code)] = code
            base = ctypes.addressof(ctypes.c_char.from_buffer(mm)); f = o.funcs[o.func(name)]
            at, flat, keep = [], [], []
            for t, a in zip(f.params, raw):
                if t == 'b':
                    c = (ctypes.c_char * len(a)).from_buffer(a); keep.append(c); at += [ctypes.c_void_p, ctypes.c_int64]; flat += [ctypes.addressof(c), len(a)]
                else: at.append(ctypes.c_int64); flat.append(a)
            got3 = ctypes.CFUNCTYPE(ctypes.c_int64, *at)(base + offs[name])(*flat) & M64
            checks += 1
            if not (got == got2 == got3 == want):
                fails += 1; print('FAIL expect', os.path.basename(path), e, '-> vm', got, 'opt', got2, 'native', got3)
import dp
for path in sorted(glob.glob(os.path.join(ROOT, 'docs', '*.md'))):
    for m in re.finditer(r'```dp\n(.*?)```', open(path).read(), re.S):
        blocks += 1
        try:
            pr = dp.Parser(m.group(1)).program(); dp.to_svg(pr, dp.Runtime(pr), 480); dp.to_html(pr)
        except Exception as e:
            fails += 1; print('FAIL dP block in', os.path.basename(path), e)
print(f'{blocks} code blocks verified, {checks} expectations run (VM, optimised VM, native); failures: {fails}')
sys.exit(1 if fails else 0)
