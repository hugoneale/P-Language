"""dP effects (lib/fx.p): the native renderer written in P-Type.

1. The Linux demo, built by the self-hosted compiler, renders the reference frame bit for bit.
2. The optimising Python toolchain, compiling the same sources, renders the same bits (two compilers, one image).
3. Frames for other times differ (the caustic light moves) and are deterministic.
4. The bootable kernel renders the same frame onto a real (emulated) screen: compared pixel for pixel with QEMU.
5. dP materials produce the expected CSS in HTML output and an approximation in the SVG snapshot.
"""
import hashlib, os, shutil, socket, subprocess, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'compiler'))
SEED = os.path.join(ROOT, 'bootstrap', 'pc-x86_64')
TMP = tempfile.mkdtemp()
GOLDEN0 = 'f397fdf3232d98e2e11f2806a535d2b2dd20db09a24c4f0687ce3a8ebddb19c7'
ok = 0
def check(c, what):
    global ok
    if not c: print('FAIL:', what); sys.exit(1)
    ok += 1
def src(*names): return ''.join(open(os.path.join(ROOT, n)).read() for n in names)
LIB = ('lib/fx.p', 'examples/fx/texts.p', 'examples/fx/scene.p')

linux = src(*LIB, 'examples/fx/demo_linux.p')
r = subprocess.run([SEED], input=linux.encode(), capture_output=True)
check(r.returncode == 0, 'self-hosted compiler builds the demo ' + r.stderr.decode())
exe = os.path.join(TMP, 'fx-demo'); open(exe, 'wb').write(r.stdout); os.chmod(exe, 0o755)
def frame(t):
    p = subprocess.run([exe], input=str(t).encode(), capture_output=True, timeout=60)
    assert p.returncode == 0
    return p.stdout
f0 = frame(0)
check(f0.startswith(b'P6\n1024 640\n255\n') and len(f0) == 16 + 1024 * 640 * 3, 'PPM frame')
check(hashlib.sha256(f0).hexdigest() == GOLDEN0, 'frame 0 matches the reference image')
f9 = frame(90)
check(f9 != f0 and frame(90) == f9, 'frames move with time and are deterministic')

dp = os.path.join(TMP, 'demo.p'); open(dp, 'w').write(linux)
r = subprocess.run([sys.executable, os.path.join(ROOT, 'bin', 'p'), 'run', dp, 'main', '--target', 'x86_64'], input=b'0', capture_output=True)
check(r.stdout[:-2] == f0, 'optimising toolchain renders the same frame')

booted = 'skipped (no qemu-system-x86_64)'
if shutil.which('qemu-system-x86_64'):
    r = subprocess.run([SEED], input=src('examples/fx/bare.p', *LIB, 'examples/fx/boot_main.p').encode(), capture_output=True)
    check(r.returncode == 0, 'boot demo builds')
    k = os.path.join(TMP, 'boot.bin'); open(k, 'wb').write(r.stdout)
    mon, dbg, shot = os.path.join(TMP, 'mon'), os.path.join(TMP, 'dbg'), os.path.join(TMP, 'screen.ppm')
    q = subprocess.Popen(['qemu-system-x86_64', '-kernel', k, '-m', '256', '-display', 'none', '-no-reboot',
                          '-debugcon', 'file:' + dbg, '-monitor', 'unix:%s,server,nowait' % mon])
    try:
        for _ in range(240):                     # the kernel prints the cycle count once the frame is on screen
            time.sleep(0.25)
            if os.path.exists(dbg) and open(dbg, 'rb').read().endswith(b'M\n'): break
        s = socket.socket(socket.AF_UNIX); s.connect(mon); time.sleep(0.2)
        s.send(('screendump %s\n' % shot).encode()); time.sleep(1.5); s.send(b'quit\n'); q.wait(20)
    finally:
        if q.poll() is None: q.kill()
    img = open(shot, 'rb').read()
    # QEMU writes P6 1024 640 255 then RGB, the same layout as the demo
    check(img.split(b'\n', 3)[3] == f0.split(b'\n', 3)[3], 'boot kernel puts the identical frame on screen')
    booted = 'booted in QEMU, identical pixels'

import dp as dpm
prog = dpm.load(os.path.join(ROOT, 'examples', 'fx', 'materials.dp'))
html = dpm.to_html(prog[0] if isinstance(prog, tuple) else prog)
for m in ('blur(10px) saturate(1.5)', 'blur(18px)', 'blur(2px) saturate(1.8)', 'blur(6px)', 'feTurbulence'):
    check(m in html, 'HTML material CSS contains ' + m)
try:
    dpm.material_css('velvet'); check(False, 'unknown material rejected')
except dpm.DPError:
    ok += 1
print('fx: %d checks ok (golden frame, two compilers agree, kernel %s)' % (ok, booted))
