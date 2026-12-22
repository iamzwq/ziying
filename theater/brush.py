"""Small drawing helpers for the theater's logical 540x960 canvas."""
import math
from contextlib import contextmanager

import skia

from ink import SANS, paint, text

INK = 0x191C35
WHITE = 0xFFFAE9


def clamp(v):
    return max(0.0, min(1.0, v))


def ramp(t, a, b):
    f = clamp((t-a) / (b-a))
    return f*f*(3-2*f)


def bump(t, start, length):
    return math.sin(math.pi * clamp((t-start) / length))


def mix(a, b, p):
    return a + (b-a)*p


def path(points):
    p = skia.Path()
    p.moveTo(*points[0])
    for v in points[1:]:
        if len(v) == 2:
            p.lineTo(*v)
        elif len(v) == 4:
            p.quadTo(*v)
        else:
            p.cubicTo(*v)
    return p


class Brush:
    def __init__(self, canvas):
        self.c = canvas

    @contextmanager
    def at(self, x=0, y=0, scale=1, rot=0, flip=1):
        self.c.save()
        self.c.translate(x, y)
        if rot:
            self.c.rotate(rot)
        self.c.scale(scale*flip, scale)
        try:
            yield
        finally:
            self.c.restore()

    def rect(self, x, y, w, h, color, r=0, edge=None, width=3, alpha=1):
        box = skia.Rect.MakeXYWH(x, y, w, h)
        if color is not None:
            self.c.drawRoundRect(box, r, r, paint(color, 0, alpha))
        if edge is not None:
            self.c.drawRoundRect(box, r, r, paint(edge, width, alpha))

    def oval(self, x, y, rx, ry, color, edge=None, width=3, alpha=1):
        box = skia.Rect.MakeLTRB(x-rx, y-ry, x+rx, y+ry)
        if color is not None:
            self.c.drawOval(box, paint(color, 0, alpha))
        if edge is not None:
            self.c.drawOval(box, paint(edge, width, alpha))

    def dot(self, x, y, r, color, edge=None, width=3, alpha=1):
        self.oval(x, y, r, r, color, edge, width, alpha)

    def shape(self, color, points, edge=INK, width=3, alpha=1):
        p = path(points)
        p.close()
        self.c.drawPath(p, paint(color, 0, alpha))
        if edge is not None:
            self.c.drawPath(p, paint(edge, width, alpha))

    def line(self, points, color=INK, width=3, alpha=1):
        self.c.drawPath(path(points), paint(color, width, alpha))

    def seg(self, x, y, u, v, color=INK, width=3, alpha=1):
        self.c.drawLine(x, y, u, v, paint(color, width, alpha))

    def gradient(self, x, y, w, h, colors, stops=None):
        """Vertical gradient; colors are ARGB."""
        p = skia.Paint(Shader=skia.GradientShader.MakeLinear([(x, y), (x, y+h)], colors, stops))
        self.c.drawRect(skia.Rect.MakeXYWH(x, y, w, h), p)

    def glow(self, x, y, r, color, alpha):
        p = skia.Paint(Shader=skia.GradientShader.MakeRadial(
            skia.Point(x, y), r, [int(alpha*255) << 24 | color, color]))
        self.c.drawCircle(x, y, r, p)

    def text(self, value, x, y, size, color, limit, font=SANS, stroke=0, alpha=1):
        return text(self.c, value, font, size, x, y, color, limit, False, stroke, alpha)
