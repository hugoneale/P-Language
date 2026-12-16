#!/usr/bin/env python3
"""Builds the P-Type family marks from brand/family.json.
Every mark is the same glass caustic P (rendered by P-Type itself, brand/p-type-mark.png) with the sister
language's prefix letter in front of it, lit in that language's spectral colour. Only the letter changes.
python3 brand/src/make_family.py   ->  brand/family/<id>.png (512x320 and @256), docs/img/family.png"""
import json, os
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
B = os.path.join(ROOT, 'brand'); OUT = os.path.join(B, 'family'); IMG = os.path.join(ROOT, 'docs', 'img')
FONTS = '/usr/share/fonts/opentype/inter/'
def font(n, s): return ImageFont.truetype(FONTS + n, s)
BG = (5, 6, 13)
FAM = json.load(open(os.path.join(B, 'family.json')))
MARK = Image.open(os.path.join(B, 'p-type-mark.png')).convert('RGB')
PCROP = MARK.crop((262, 150, 798, 790))          # the P with a margin of its rays; stem bottom at ~0.9 of the height

def rgb(h): return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))
def mix(a, b, t): return tuple(int(x + (y - x) * t) for x, y in zip(a, b))

def soft(img, k=2.0):
    """elliptical fade: opaque over the P, nothing at the crop's edges, so the mark sits on any background"""
    w, h = img.size
    m = Image.radial_gradient('L').resize((w, h))       # 0 in the middle, 255 at the edge midpoints
    return m.point(lambda v: max(0, min(255, int((250 - v) * k))))

def mark(letter, colour, H=320, dim=False, bg=BG):
    """one family mark: lit prefix letter + the glass P. Returns an RGB image H tall."""
    ph = int(H * 0.98); pw = int(PCROP.width * ph / PCROP.height)
    p = PCROP.resize((pw, ph), Image.LANCZOS)
    f = font('InterDisplay-SemiBold.otf', int(H * 0.78))
    d0 = ImageDraw.Draw(Image.new('L', (1, 1)))
    l, t, r, b = d0.textbbox((0, 0), letter, font=f)
    lw = r - l
    gap = int(H * 0.02)
    W = int(H * 0.12) + lw + gap + pw
    img = Image.new('RGB', (W, H), bg)
    px = W - pw
    py = (H - ph) // 2                                # light-on-black, so screen it on: black adds nothing, no box
    p = ImageChops.subtract(p, Image.new('RGB', p.size, (10, 12, 22)))   # the mark's night background becomes true black
    faded = Image.composite(p, Image.new('RGB', p.size, (0, 0, 0)), soft(p, 2.0))
    img.paste(ImageChops.screen(img.crop((px, py, px + pw, py + ph)), faded), (px, py))
    if letter:
        base = (H - ph) // 2 + int(ph * 0.885)          # baseline on the P's stem bottom
        x = int(H * 0.08) - l
        y = base - b
        m = Image.new('L', (W, H), 0); ImageDraw.Draw(m).text((x, y), letter, font=f, fill=255)
        c = rgb(colour)
        if dim: c = mix(c, (60, 66, 90), 0.72)
        glow = m.filter(ImageFilter.GaussianBlur(H * 0.06))
        img = Image.composite(Image.new('RGB', (W, H), mix(c, bg, 0.25)), img, glow.point(lambda v: int(v * 0.9)))
        halo = m.filter(ImageFilter.GaussianBlur(H * 0.015))
        img = Image.composite(Image.new('RGB', (W, H), c), img, halo)
        grad = Image.linear_gradient('L').resize((W, H))      # light from above: the top of the letter is paler
        top, bot = mix(c, (255, 255, 255), 0.55), c
        fill = Image.composite(Image.new('RGB', (W, H), bot), Image.new('RGB', (W, H), top), grad)
        img = Image.composite(fill, img, m)
        edge = ImageChops.subtract(m, m.filter(ImageFilter.MinFilter(5)))
        img = Image.composite(Image.new('RGB', (W, H), mix(c, (255, 255, 255), 0.8)), img, edge.point(lambda v: int(v * 0.6)))
    return img

if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    langs = FAM['primary']
    for L in [FAM['core']] + langs:
        letter = '' if L['id'] == 'P' else L['id'][0]
        m = mark(letter, L['colour'])
        m.save(os.path.join(OUT, L['id'] + '.png'), optimize=True)
        m.resize((m.width * 128 // m.height, 128), Image.LANCZOS).save(os.path.join(OUT, L['id'] + '-128.png'), optimize=True)
        sw = Image.new('RGB', (28, 28), BG)                   # colour swatch for tables
        ImageDraw.Draw(sw).rounded_rectangle((2, 2, 25, 25), 6, fill=rgb(L['colour']))
        sw.save(os.path.join(OUT, 'swatch-' + L['id'] + '.png'), optimize=True)
    # the family sheet
    W, cols = 1600, 4
    cw, ch = 360, 300
    rows = (len(langs) + cols - 1) // cols
    H = 250 + rows * (ch + 24) + 200
    sheet = Image.new('RGB', (W, H), BG)
    glow = Image.radial_gradient('L').resize((W * 2, H * 2)).crop((0, 0, W, H))
    sheet = Image.composite(sheet, Image.new('RGB', (W, H), (22, 30, 70)), glow.point(lambda v: min(255, int(v * 1.25))))
    d = ImageDraw.Draw(sheet)
    d.text((64, 52), 'The P-Type family', font=font('InterDisplay-Bold.otf', 60), fill=(238, 242, 255))
    d.text((64, 130), 'One glass P. Twelve sister languages, each lit by one colour of the light it splits.', font=font('Inter-Regular.otf', 26), fill=(190, 200, 228))
    sx = 64
    for L in langs:                                    # the spectrum rule, made of the twelve colours
        d.rounded_rectangle((sx, 182, sx + 36, 188), 3, fill=rgb(L['colour'])); sx += 40
    x0 = (W - (cols * cw + (cols - 1) * 24)) // 2
    for i, L in enumerate(langs):
        x = x0 + (i % cols) * (cw + 24); y = 230 + (i // cols) * (ch + 24)
        d.rounded_rectangle((x, y, x + cw, y + ch), 18, fill=(14, 19, 40), outline=mix(rgb(L['colour']), BG, 0.55), width=2)
        m = mark(L['id'][0], L['colour'], 150, bg=(14, 19, 40))
        sheet.paste(m, (x + (cw - m.width) // 2, y + 18))
        d.text((x + cw // 2, y + 196), L['name'], font=font('Inter-SemiBold.otf', 24), fill=(238, 242, 255), anchor='mm')
        words, line, lines = L['purpose'].split(), '', []
        for w_ in words:
            if d.textlength(line + ' ' + w_, font=font('Inter-Regular.otf', 17)) > cw - 40 and line: lines.append(line); line = w_
            else: line = (line + ' ' + w_).strip()
        lines.append(line)
        for k, ln in enumerate(lines[:2]):
            d.text((x + cw // 2, y + 232 + 24 * k), ln, font=font('Inter-Regular.otf', 17), fill=(170, 182, 214), anchor='mm')
    y = 230 + rows * (ch + 24) + 20
    d.text((64, y), 'Specialist extensions (planned)', font=font('Inter-SemiBold.otf', 24), fill=(150, 160, 190))
    x = 64
    for L in FAM['specialist']:
        m = mark(L['id'][0], '#9AA4C8', 80, dim=True, bg=sheet.getpixel((x, y + 80)))
        sheet.paste(m, (x, y + 46))
        d.text((x + m.width // 2, y + 140), L['name'].replace(' P-Type', ''), font=font('Inter-Regular.otf', 15), fill=(130, 140, 170), anchor='mm')
        x += 184
    sheet.save(os.path.join(IMG, 'family.png'), optimize=True)
    print('family marks written to', OUT)
