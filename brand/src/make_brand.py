#!/usr/bin/env python3
"""Builds the P-Type brand images. The glass caustic P itself is rendered by P-Type (brand/src/logo.p, compiled by
the self-hosted compiler); this script only adds type (Inter) and packs PNG and GIF files.
python3 brand/src/make_brand.py"""
import os, subprocess, tempfile
from PIL import Image, ImageDraw, ImageFont, ImageFilter
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
B, IMG = os.path.join(ROOT, 'brand'), os.path.join(ROOT, 'docs', 'img')
TMP = tempfile.mkdtemp()
FONTS = '/usr/share/fonts/opentype/inter/'
def font(name, size): return ImageFont.truetype(FONTS + name, size)
BG = (5, 6, 13)

src = open(os.path.join(ROOT, 'lib', 'fx.p')).read() + open(os.path.join(B, 'src', 'logo.p')).read()
exe = os.path.join(TMP, 'logo')
r = subprocess.run([os.path.join(ROOT, 'bootstrap', 'pc-x86_64')], input=src.encode(), capture_output=True, check=True)
open(exe, 'wb').write(r.stdout); os.chmod(exe, 0o755)
def frame(t):
    p = os.path.join(TMP, 'f%d.ppm' % t)
    with open(p, 'wb') as f: subprocess.run([exe], input=str(t).encode(), stdout=f, check=True)
    return Image.open(p).convert('RGB')

def soft(img):
    """paste mask: opaque in the middle, fading to nothing at the edges, so the mark melts into any dark background"""
    w, h = img.size
    m = Image.radial_gradient('L').resize((w, h))
    return m.point(lambda v: max(0, min(255, int((235 - v) * 2.2))))

def tracked(draw, xy, text, fnt, fill, track):
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=fnt, fill=fill)
        x += draw.textlength(ch, font=fnt) + track
def tracked_len(draw, text, fnt, track): return sum(draw.textlength(c, font=fnt) + track for c in text) - track

def wordmark(img, cx, y, scale=1.0):
    d = ImageDraw.Draw(img)
    f1 = font('InterDisplay-Medium.otf', int(150 * scale))
    w = d.textlength('/type', font=f1)
    d.text((cx - w / 2, y), '/type', font=f1, fill=(244, 247, 255))
    f2 = font('Inter-Regular.otf', int(30 * scale))
    t = 'PROGRAMMING LANGUAGE'; tr = int(7 * scale)
    tracked(d, (cx - tracked_len(d, t, f2, tr) / 2, y + int(190 * scale)), t, f2, (200, 210, 235), tr)

mark = frame(0)
mark.save(os.path.join(B, 'p-type-mark.png'), optimize=True)
mark.resize((256, 256), Image.LANCZOS).save(os.path.join(B, 'p-type-mark-256.png'), optimize=True)
mark.crop((300, 180, 760, 760)).resize((64, 80), Image.LANCZOS).save(os.path.join(B, 'p-type-glyph.png'))

# full logo, as in the concept: mark, then /type, then PROGRAMMING LANGUAGE
logo = Image.new('RGB', (1024, 1024), BG)
m = mark.resize((860, 860), Image.LANCZOS)
logo.paste(m, (82, 0), soft(m))
fade = Image.linear_gradient('L').resize((1024, 300))
logo.paste(Image.new('RGB', (1024, 300), BG), (0, 724), fade)
wordmark(logo, 512, 760, 0.9)
logo.save(os.path.join(B, 'p-type-logo.png'), optimize=True)

# README banner 1600x560: mark on the left, wordmark on the right
ban = Image.new('RGB', (1600, 560), BG)
mm = mark.resize((620, 620), Image.LANCZOS)
ban.paste(mm, (60, -40), soft(mm))
d = ImageDraw.Draw(ban)
f1 = font('InterDisplay-Medium.otf', 168)
d.text((760, 120), 'P/type', font=f1, fill=(244, 247, 255))
f2 = font('Inter-Regular.otf', 30)
tracked(d, (768, 330), 'PROGRAMMING LANGUAGE', f2, (200, 210, 235), 8)
f3 = font('Inter-Regular.otf', 26)
d.text((768, 400), 'Self-hosting. Verified. Memory safe. Glass from the first frame.', font=f3, fill=(127, 220, 255))
d.text((768, 440), 'The language NeOS is written in.', font=f3, fill=(170, 180, 205))
ban.save(os.path.join(IMG, 'p-type-banner.png'), optimize=True)

# animated mark (caustics drift, rays turn)
frames = [frame(t * 8).resize((360, 360), Image.LANCZOS) for t in range(30)] if os.environ.get("GIF", "1") == "1" else []
pal = [f.quantize(colors=160, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE) for f in frames]
if pal: pal[0].save(os.path.join(IMG, 'p-type-mark.gif'), save_all=True, append_images=pal[1:], duration=80, loop=0, optimize=True)
print('brand images written')
