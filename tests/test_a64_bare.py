#!/usr/bin/env python3
"""Bare-metal AArch64 target: build examples/bare/hello_a64.p to a kernel image and boot it in QEMU's virt machine.
Needs qemu-system-aarch64.   python3 tests/test_a64_bare.py"""
import os, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
fails = 0
def check(name, ok, extra=''):
    global fails
    print(('PASS ' if ok else 'FAIL ') + name + (' ' + extra if extra else '')); fails += (not ok)
img = os.path.join(tmp, 'hello.img')
r = subprocess.run([sys.executable, os.path.join(ROOT, 'bin', 'p'), 'build', os.path.join(ROOT, 'examples/bare/hello_a64.p'), '-o', img, '--target', 'aarch64-bare'], capture_output=True, text=True)
check('builds an aarch64-bare image', r.returncode == 0 and os.path.exists(img), r.stdout + r.stderr)
data = open(img, 'rb').read()
check('image has the arm64 Image header (magic at 56)', data[56:60] == b'ARM\x64')
q = subprocess.run(['qemu-system-aarch64', '-M', 'virt', '-cpu', 'max', '-m', '128M', '-nographic', '-semihosting-config',
                    'enable=on,target=native', '-kernel', img], capture_output=True, text=True, timeout=60)
check('boots, prints on the PL011 serial port', q.stdout.strip() == 'Hi', repr(q.stdout))
check('exits through semihosting with the computed status (1+..+10 = 55)', q.returncode == 55, str(q.returncode))
bad = os.path.join(tmp, 'bad.p')
open(bad, 'w').write('fn main -> i64\n  x = mrs cntfrq_el0\n  ret x\nendfn\n')
r = subprocess.run([sys.executable, os.path.join(ROOT, 'bin', 'p'), 'build', bad, '-o', os.path.join(tmp, 'bad.img'), '--target', 'aarch64-bare'], capture_output=True, text=True)
check('hardware forms need !hw', r.returncode != 0 and '!hw' in r.stdout + r.stderr)
sys.exit(1 if fails else 0)
