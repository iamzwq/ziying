import math
import os
from functools import lru_cache
from pathlib import Path

import skia

from director import ProductionError

# File name -> (family, bold, display name). Family lookup finds fonts that are
# installed under another file name or only for the current user.
FONTS = {
    "msyh.ttc": ("Microsoft YaHei", False, "微软雅黑"),
    "msyhbd.ttc": ("Microsoft YaHei", True, "微软雅黑 Bold"),
    "simkai.ttf": ("KaiTi", False, "楷体"),
    "STXINGKA.TTF": ("STXingkai", False, "华文行楷"),
    "STZHONGS.TTF": ("STZhongsong", False, "华文中宋"),
}


def font_dirs():
    yield Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    if os.environ.get("LOCALAPPDATA"):
        yield Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "Windows" / "Fonts"


@lru_cache
def face(name):
    for folder in font_dirs():
        path = folder / name
        if path.is_file():
            font = skia.Typeface.MakeFromFile(str(path))
            if font:
                return font
    family, bold, label = FONTS.get(name, (None, False, name))
    if family:
        style = skia.FontStyle.Bold() if bold else skia.FontStyle.Normal()
        font = skia.FontMgr().matchFamilyStyle(family, style)
        if font and font.getFamilyName() == family:
            return font
    raise ProductionError(f"缺少字体「{label}」（{name}），请安装后重启字映。")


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
        f.setTypeface(face("msyh.ttc"))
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


def sketch(c, icon, ink, blue, red, yellow, a):
    def line(points, color=ink, w=6):
        curve(c, points, color, w, a)

    if icon == "plane":
        line([(-235, 30), (-156, 85, -97, -62, -151, -21),
              (-203, 26, -104, 76, -39, 6)], blue, 4)
        line([(-19, -8), (110, -57), (60, 60), (19, 25), (110, -57),
              (10, 10), (-19, -8)])
        line([(10, 12), (12, 52), (30, 35)], blue)
        line([(40, 20), (78, -23), (56, 38), (43, 26)], blue, 9)
        rays(c, 129, -48, red, a)
    elif icon == "idea":
        c.drawCircle(0, -12, 46 * a, paint(yellow, alpha=.75))
        line([(-21, 38), (-21, 12, -54, 14, -48, -28), (-37, -80, 55, -71, 47, -12),
              (45, 11, 19, 16, 21, 37), (-19, 40)])
        line([(-17, 52), (17, 48), (2, 64), (-9, 62)])
        line([(-7, 35), (-19, -17), (-1, -3), (16, -19), (6, 34)], blue, 4)
        for i in range(7):
            t = 3 + i * .56
            line([(66 * math.cos(t), -12 + 66 * math.sin(t)),
                  (88 * math.cos(t), -12 + 88 * math.sin(t))], red, 5)
    elif icon == "knot":
        points = [(-202, 38), (-135, 59, -108, -8, -68, -2)]
        for i in range(150):
            t = i * .148
            points.append((72 * math.sin(2.4*t) + 16 * math.cos(t), 49 * math.cos(3.1*t)))
        points.append((88, 50, 118, -80, 193, -18))
        line(points, ink, 4)
        rays(c, 76, -57, red, a)
    elif icon == "target":
        for r in (66, 43, 18):
            line([(0, -r), (1.3*r, -r, 1.27*r, r, 0, r),
                  (-1.35*r, r, -1.33*r, -r, 1, -r)], blue if r == 43 else ink)
        line([(2, -2), (107, -82), (105, -62), (79, -52),
              (81, -80), (104, -98)], red, 8)
    elif icon == "mountain":
        line([(-148, 59), (-64, -29), (-26, 5), (24, -55), (135, 55), (-148, 59)])
        line([(-10, -10), (12, 8), (30, -14), (51, 1), (61, -9)], blue)
        line([(24, -56), (24, -107), (78, -90), (24, -78)], red)
        line([(-28, 5), (-50, 36)])
    else:
        line([(-107, 66), (-42, 53, 42, 60, 103, 66)])
        line([(0, 57), (1, -31, 42, -44)])
        line([(11, -16), (5, -56, 50, -72, 83, -69), (69, -21, 40, -10, 11, -16)], blue)
        line([(5, 18), (-44, 23, -58, -1, -70, -32), (-39, -35, -3, -30, 5, 18)], blue)
        rays(c, 91, -64, red, a)


def annotation(c, mark, w, h, color, a):
    r, b = w / 2 + 13, h * .55 + 8
    if mark == "circle":
        curve(c, [(r * .57, -b * .92), (-r * .29, -b * 1.44, -r * 1.1, -b * .56, -r, 9),
                  (-r * .85, b * 1.58, r * .86, b * 1.15, r, -4),
                  (r * 1.1, -b * .95, r * .07, -b * 1.29, -r * .49, -b * .75)], color, 7, a)
    elif mark == "wave":
        curve(c, [(-r + 2*r*i/120, b + math.sin(i*math.pi/10)*8 - i/15)
                  for i in range(121)], color, 8, a)
    elif mark == "arrow":
        curve(c, [(-r, b), (-r*.4, b+48, r*.38, b+33, r, b-5),
                  (r-43, b-12), (r, b-5), (r-27, b+29)], color, 7, a)
    elif mark != "highlight":
        curve(c, [(-r, b+5), (0, b-9, r, b-3)], color, 8, a)
        if mark == "double":
            curve(c, [(-r*.86, b+21), (0, b+6, r*.55, b+11)], color, 5, a * 2 - 1)
