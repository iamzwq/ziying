import math
from functools import lru_cache
from pathlib import Path

import skia

from director import ProductionError

# Open fonts shipped with the project (SIL OFL), so every machine renders the same.
FONT_DIR = Path(__file__).resolve().parent / "fonts"
SANS = "NotoSansSC-Bold.otf"
# Captions must not end a line with an opening mark or start one with a closing mark.
OPENERS = "“‘「『（【《"
CLOSERS = "”’」』）】》"


@lru_cache
def face(name):
    path = FONT_DIR / name
    font = skia.Typeface.MakeFromFile(str(path)) if path.is_file() else None
    if not font:
        raise ProductionError(f"缺少字体文件 fonts\\{name}，请重新获取项目中的字体。")
    return font


def paint(color, width=0, alpha=1.0):
    p = skia.Paint(Color=0xFF000000 | color, AntiAlias=True)
    p.setAlphaf(max(0, min(1, alpha)))
    if width:
        p.setStyle(skia.Paint.kStroke_Style)
        p.setStrokeWidth(width)
        p.setStrokeCap(skia.Paint.kRound_Cap)
        p.setStrokeJoin(skia.Paint.kRound_Join)
    return p


def text(c, value, name, size, x, y, color, limit, bold=False, stroke=0, alpha=1):
    if not value:
        return 0
    f = skia.Font(face(name), size)
    f.setSubpixel(True)
    f.setHinting(skia.FontHinting.kNone)
    f.setLinearMetrics(True)
    f.setEmbolden(bold)
    if 0 in f.textToGlyphs(value):
        f.setTypeface(face(SANS))
        if 0 in f.textToGlyphs(value):
            raise ValueError("Unsupported glyph")
    f.setSize(size * min(1, limit / max(1, f.measureText(value))))
    bounds = skia.Rect()
    w = f.measureText(value, bounds=bounds)
    baseline = y - bounds.centerY()
    c.drawString(value, x - w / 2, baseline, f, paint(color, alpha=alpha))
    if stroke:
        c.drawString(value, x - w / 2, baseline, f, paint(color, stroke, alpha))
    return w


def curve(c, points, color, width, progress=1, alpha=1):
    if progress <= 0:
        return
    p = skia.Path()
    p.moveTo(*points[0])
    for v in points[1:]:
        if len(v) == 2:
            p.lineTo(*v)
        elif len(v) == 4:
            p.quadTo(*v)
        else:
            p.cubicTo(*v)
    if progress < 1:
        measure = skia.PathMeasure(p, False)
        piece = skia.Path()
        measure.getSegment(0, measure.getLength() * progress, piece, True)
        p = piece
    c.drawPath(p, paint(color, width, alpha))


def star(c, x, y, r, color):
    p = skia.Path()
    p.moveTo(x, y - r)
    for dx, dy in ((0.7, 0), (0, 1), (-0.7, 0), (0, -1)):
        p.quadTo(x, y, x + r * dx, y + r * dy)
    c.drawPath(p, paint(color))


def rays(c, x, y, color, a):
    for i in range(3):
        angle = -1.34 + i * 0.49
        dx, dy = math.cos(angle), math.sin(angle)
        n = (48 if i == 1 else 36) * a
        curve(c, [(x + dx * 17, y + dy * 17),
                  (x + dx * (17 + n), y + dy * (17 + n))], color, 7, a)


def annotation(c, mark, w, h, color, a):
    r, b = w / 2 + 13, h * .55 + 8
    if mark == "circle":
        curve(c, [(r * .57, -b * .92), (-r * .29, -b * 1.44, -r * 1.1, -b * .56, -r, 9),
                  (-r * .85, b * 1.58, r * .86, b * 1.15, r, -4),
                  (r * 1.1, -b * .95, r * .07, -b * 1.29, -r * .49, -b * .75)], color, 7, a)
    elif mark == "wave":
        curve(c, [(-r + 2*r*i/120, b + math.sin(i*math.pi/10)*8 - i/15)
                  for i in range(121)], color, 8, a)
    elif mark != "highlight":
        curve(c, [(-r, b+5), (0, b-9, r, b-3)], color, 8, a)
        if mark == "double":
            curve(c, [(-r*.86, b+21), (0, b+6, r*.55, b+11)], color, 5, a * 2 - 1)
