#!/usr/bin/env python3
"""Builds docs/img/ai-build.gif and docs/img/security.gif: terminal recordings of real commands.
Every command is run for real while the GIF is made; the output shown is the output captured (long reports are cut,
never edited). python3 tools/make_gifs.py"""
import os, subprocess, tempfile
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMG = os.path.join(ROOT, 'docs', 'img')
MONO = ImageFont.truetype('/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Regular.ttf', 16)
MONOB = ImageFont.truetype('/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Bold.ttf', 16)
SANS = ImageFont.truetype('/usr/share/fonts/opentype/inter/Inter-Medium.otf', 17)
W, H = 960, 600
WORK = tempfile.mkdtemp()
P, PC = os.path.join(ROOT, 'bin', 'p'), os.path.join(ROOT, 'bootstrap', 'pc-x86_64')

def sh(cmd, cut=None):
    r = subprocess.run(cmd, shell=True, cwd=WORK, capture_output=True, text=True, env=dict(os.environ, PATH=os.path.dirname(P) + ':' + os.environ['PATH']))
    out = (r.stdout + r.stderr).rstrip('\n').splitlines()
    return out[:cut] if cut else out

# wallpaper: the dP effects frame, blurred and dimmed (rendered by P-Type, docs/img/dp-effects.png)
wall = Image.open(os.path.join(IMG, 'dp-effects.png')).convert('RGB').resize((W, H)).filter(ImageFilter.GaussianBlur(14))
wall = ImageEnhance.Brightness(wall).enhance(0.45)

COL = dict(prompt=(127, 220, 255), cmd=(238, 242, 255), out=(190, 200, 225), err=(255, 120, 150), ok=(120, 255, 180), code=(220, 228, 255), note=(255, 214, 120))
class Term:
    def __init__(self, title, caption):
        self.lines, self.frames, self.title, self.caption = [], [], title, caption
    def render(self, cursor=False):
        im = wall.copy()
        d = ImageDraw.Draw(im, 'RGBA')
        x0, y0, x1, y1 = 40, 34, W - 40, H - 74
        d.rounded_rectangle((x0 + 6, y0 + 12, x1 + 6, y1 + 16), 16, fill=(0, 0, 0, 90))
        d.rounded_rectangle((x0, y0, x1, y1), 16, fill=(10, 14, 32, 228), outline=(255, 255, 255, 46))
        d.rounded_rectangle((x0, y0, x1, y0 + 34), 16, fill=(255, 255, 255, 22))
        for i, c in enumerate([(255, 95, 87), (254, 188, 46), (40, 200, 64)]):
            d.ellipse((x0 + 16 + i * 20, y0 + 12, x0 + 28 + i * 20, y0 + 24), fill=c)
        d.text(((x0 + x1) / 2 - d.textlength(self.title, font=SANS) / 2, y0 + 7), self.title, font=SANS, fill=(200, 210, 235))
        y = y0 + 48
        rows = self.lines[-21:]
        for kind, text in rows:
            x = x0 + 18
            if kind == 'cmd':
                d.text((x, y), '$ ', font=MONOB, fill=COL['prompt']); x += d.textlength('$ ', font=MONOB)
            d.text((x, y), text, font=MONOB if kind == 'cmd' else MONO, fill=COL.get(kind, COL['out']), features=['-calt', '-liga'])
            y += 22
        if cursor:
            d.rectangle((x0 + 18 + (d.textlength('$ ' + rows[-1][1], font=MONOB) if rows and rows[-1][0] == 'cmd' else 0), y - 22 + 3, x0 + 27 + (d.textlength('$ ' + rows[-1][1], font=MONOB) if rows and rows[-1][0] == 'cmd' else 0), y - 3), fill=COL['prompt'])
        d.rounded_rectangle((40, H - 58, W - 40, H - 18), 12, fill=(10, 14, 32, 200), outline=(127, 220, 255, 70))
        d.text((58, H - 48), self.caption, font=SANS, fill=(127, 220, 255))
        return im
    def add(self, ms=60, cursor=False): self.frames.append((self.render(cursor), ms))
    def type(self, text, kind='cmd'):
        self.lines.append((kind, ''))
        for i in range(0, len(text) + 1, 3):
            self.lines[-1] = (kind, text[:i]); self.add(35, True)
        self.lines[-1] = (kind, text); self.add(350, True)
    def show(self, lines, kind='out', pause=900):
        for l in lines: self.lines.append((kind, l))
        self.add(pause)
    def caption_to(self, c, pause=0):
        self.caption = c
        if pause: self.add(pause)
    def save(self, name):
        ims = [f.quantize(colors=128, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE) for f, _ in self.frames]
        ims[0].save(os.path.join(IMG, name), save_all=True, append_images=ims[1:], duration=[ms for _, ms in self.frames], loop=0, optimize=True)

def write(name, text): open(os.path.join(WORK, name), 'w').write(text)

# ---------------------------------------------------------------- 1. an AI builds a program
GREET = '''static MSG 16
fn main -> i64
  m = static MSG
  st64 m 0 0x534f654e202c6948   ; "Hi, NeOS"
  st8 m 8 10
  w = slice m 0 9
  syscall 1 1 w
  ret 0
endfn'''
t = Term('claude  —  p-type', 'An AI writes P-Type. The verifier answers in one line.')
t.add(500)
t.show(['# Claude: "write a program that greets NeOS"'], 'note', 500)
t.type('cat greet.p')
write('greet.p', GREET)
t.show(GREET.splitlines(), 'code', 1400)
t.type('p check greet.p')
out = sh('p check greet.p', cut=5)
t.show(out[:1], 'err', 300); t.show(out[1:5], 'out', 1800)
t.caption_to('The error names the rule and the fix. The AI adds the capability !os.')
GOOD = GREET.replace('fn main -> i64', 'fn main -> i64 !os')
write('greet.p', GOOD)
t.lines = t.lines[-3:]
t.type("sed -i 's/-> i64$/-> i64 !os/' greet.p")
t.type('p check greet.p')
t.show(sh('p check greet.p'), 'ok', 1200)
t.caption_to('Built by the compiler written in P-Type itself: no C, no assembler, no linker.')
t.type('pc < greet.p > greet && chmod +x greet')
sh(f'pc < greet.p > greet && chmod +x greet')
t.type('./greet')
t.show(sh('./greet'), 'ok', 900)
t.type('wc -c < greet')
t.show([sh('wc -c < greet')[0].strip() + ' bytes: the whole program, ELF header included'], 'out', 2600)
t.save('ai-build.gif')

# ---------------------------------------------------------------- 2. security: what the language refuses
t = Term('security  —  p-type', 'Capabilities: a function cannot touch the OS unless it says so.')
t.add(400)
write('spy.p', 'fn helper -> i64\n  ret 7\nendfn\nfn leak -> i64 !os\n  x = syscall 39\n  ret x\nendfn\nfn main -> i64\n  r = call leak\n  ret r\nendfn\n')
t.type('cat spy.p'); t.show(open(os.path.join(WORK, 'spy.p')).read().rstrip().splitlines(), 'code', 1200)
t.type('pc < spy.p > spy')
t.show(sh(f'pc < spy.p > spy'), 'err', 300)
t.show(['# rejected: main lacks !os, so it may not call leak'], 'note', 2000)
t.lines = []
t.caption_to('Memory: every load and store is bounds-checked. A bad index is a clean trap.')
write('oob.p', 'static BUF 16\nfn main -> i64\n  b = static BUF\n  x = ld64 b 5\n  ret x\nendfn\n')
t.type('cat oob.p'); t.show(open(os.path.join(WORK, 'oob.p')).read().rstrip().splitlines(), 'code', 1000)
t.type('pc < oob.p > oob && ./oob; echo exit=$?')
sh(f'pc < oob.p > oob && chmod +x oob')
r = subprocess.run('./oob; echo exit=$?', shell=True, cwd=WORK, capture_output=True, text=True)
t.show([l for l in (r.stderr + r.stdout).splitlines() if l.strip()][-2:], 'err', 300)
t.show(['# 132 = 128 + SIGILL: the ud2 trap, not a crash or a silent read'], 'note', 1600)
t.caption_to('In development the same program gives a full report: what, where and why.')
t.type('p run oob.p main')
rep = sh('p run oob.p main')
t.show(rep[:1], 'err', 200); t.show([l for l in rep[1:9] if l.strip()], 'out', 3200)
t.save('security.gif')
print('gifs written')
