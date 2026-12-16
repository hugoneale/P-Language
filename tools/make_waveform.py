#!/usr/bin/env python3
"""Draws docs/img/mp-chime.png: the waveform of the NeOS boot chime synthesised by mP (examples/family/chime.p).
python3 tools/make_waveform.py   (run after building the chime into docs/img/neos-boot-chime.wav)"""
import os, struct, wave
from PIL import Image, ImageDraw, ImageFont, ImageFilter
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
w = wave.open(os.path.join(ROOT, 'docs/img/neos-boot-chime.wav'))
n = w.getnframes(); s = struct.unpack('<%dh' % n, w.readframes(n))
W, H = 1600, 420
img = Image.new('RGB', (W, H), (5, 6, 13))
glow = Image.new('RGB', (W, H), (0, 0, 0)); g = ImageDraw.Draw(glow)
d = ImageDraw.Draw(img)
F = '/usr/share/fonts/opentype/inter/'
top, mid, amp = 120, 270, 130
peak = max(abs(x) for x in s) or 1
cols = W - 128
ORANGE = (255, 122, 69)
for c in range(cols):
    a, b = c * n // cols, (c + 1) * n // cols
    seg = s[a:b]
    hi, lo = max(seg) / peak, min(seg) / peak
    x = 64 + c
    t = c / cols
    col = tuple(int(ORANGE[i] * (1 - 0.45 * t) + (255, 214, 190)[i] * 0.45 * t) for i in range(3))
    g.line((x, mid - hi * amp, x, mid - lo * amp), fill=col)
glow = glow.filter(ImageFilter.GaussianBlur(6))
img = Image.blend(img, glow, 0.6)
d = ImageDraw.Draw(img)
for c in range(cols):
    a, b = c * n // cols, (c + 1) * n // cols
    seg = s[a:b]; hi, lo = max(seg) / peak, min(seg) / peak
    d.line((64 + c, mid - hi * amp, 64 + c, mid - lo * amp), fill=(255, 168, 130))
d.text((64, 40), 'm', font=ImageFont.truetype(F + 'InterDisplay-Bold.otf', 52), fill=ORANGE)
d.text((64 + d.textlength('m', font=ImageFont.truetype(F + 'InterDisplay-Bold.otf', 52)), 40), 'P   the NeOS boot chime',
       font=ImageFont.truetype(F + 'InterDisplay-Bold.otf', 52), fill=(238, 242, 255))
d.text((W - 64, 62), '4 s · 44.1 kHz · 16-bit · synthesised in integer P-Type, no FPU, no libraries', anchor='ra',
       font=ImageFont.truetype(F + 'Inter-Regular.otf', 22), fill=(170, 182, 214))
img.save(os.path.join(ROOT, 'docs/img/mp-chime.png'), optimize=True)
