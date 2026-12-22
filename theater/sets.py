"""Backdrops. Characters stand on FLOOR; draw_front adds furniture that hides their legs."""
import random
from functools import lru_cache
from math import sin

import numpy as np
import skia

from .brush import INK, WHITE, Brush
from .props import cup, sparkle

FLOOR = 680
SKIES = {
    "day": (0x3886AA, 0x80D3DD, 0xFFEBC5, 0x86B7C7, 0x6095B2, 0x416688),
    "dusk": (0x382E64, 0xC26989, 0xFFBA77, 0xB1677C, 0x6D5277, 0x3A385F),
    "night": (0x0E153A, 0x223C72, 0xAF6896, 0x3C4B79, 0x223763, 0x17274D),
    "rain": (0x273B6F, 0x677FA5, 0xF1AE92, 0x536993, 0x394F78, 0x263B5E),
}


def sky(b, weather, width=620, height=755):
    top, middle, low = SKIES[weather][:3]
    b.gradient(0, 0, width, height, [0xFF000000 | c for c in (top, middle, low, low)], [0, .32, .6, 1])
    rng = random.Random(21)
    if weather in ("night", "dusk"):
        for _ in range(132):
            b.dot(rng.random()*width, rng.random()*260, rng.uniform(.4, 1.45), WHITE, alpha=rng.random()*.8)
    if weather != "rain":
        y, r = {"night": (161, 47), "dusk": (288, 90), "day": (231, 68)}[weather]
        color = 0xFFF7CD if weather == "night" else 0xFFEDA9
        b.glow(425, y, r*2.8, color, .46)
        b.dot(425, y, r, color)
        if weather == "night":
            b.dot(438, y-13, 41, 0x1C3262)
    for x, y, scale in ((122, 218, 1.1), (522, 248, .8), (345, 323, .97), (137, 105, .55), (68, 303, .93)):
        cloud(b, x, y, scale, 0xE7DEFA if weather == "rain" else 0xFFE9BF,
              .12 if weather in ("night", "rain") else .38)


def cloud(b, x, y, scale, color, alpha):
    with b.at(x, y, scale):
        b.shape(color, [(-112, 0), (-105, -8, -84, -10, -74, -9), (-68, -25, -45, -27, -34, -21),
                        (-25, -57, 36, -60, 47, -17), (66, -23, 81, -17, 84, -10),
                        (96, -11, 108, -5, 110, 0)], None, alpha=alpha)


@lru_cache(None)
def skyline(weather):
    surface = skia.Surface(1240, 1510)
    b = Brush(surface.getCanvas())
    b.c.scale(2, 2)
    sky(b, weather)
    _, _, low, far, half, near = SKIES[weather]
    rng = random.Random(21)
    for layer, color in enumerate((far, half, near)):
        x = -10
        while x < 620:
            w = rng.randint(24+12*layer, 52+20*layer)
            y = rng.randint(253+layer*97, 430+64*layer)
            if x < 90 or x > 494:
                y -= rng.randint(28, 124)
            if rng.random() < .5:
                b.rect(x+w*.18, y-10, w*.65, 12, color)
            b.rect(x, y, w, 735-y, color)
            b.rect(x, y, w*.19, 735-y, 0x10213C, alpha=.16)
            b.rect(x, y, w, 3, low, alpha=.28)
            for wx in range(x+6, x+w-6, 10+layer*2):
                for wy in range(y+10, 650, 15+layer*3):
                    r = rng.random()
                    if r < .38 and weather != "day":
                        b.rect(wx, wy, 5+2*layer, 8+layer, rng.choice((0xFFCD80, 0xFFAE76, 0xF9E2AA)),
                               .8, alpha=.52+r)
                    elif r < .67:
                        b.rect(wx, wy, 5+2*layer, 8+layer, 0xBBEFFF, .7, alpha=.44 if weather == "day" else .18)
            x += w + rng.randint(1, 7)
    return surface.makeImageSnapshot()


def city(b, weather, t):
    b.c.drawImageRect(skyline(weather), skia.Rect.MakeXYWH(-40, 0, 620, 755),
                      skia.SamplingOptions(skia.FilterMode.kLinear))
    if weather in ("night", "dusk"):
        for i in range(6):
            sparkle(b, (i*113+32) % 540, 67+34*(i % 4), 2.5+1.8*sin(i*21+t*2.2))


def ground(b, y=635, color=0x796487, wet=False):
    b.gradient(-90, y, 740, 1030-y, [0xFF000000 | (0x59628A if wet else color), 0xFF272D50, 0xFF10162D],
               [0, .44, 1])
    b.seg(-90, y, 630, y, INK, 5)
    for i in range(-4, 5):
        b.seg(270+i*125, y, 270+i*240, y+350, 0x181D38, 2, .65)
    if wet:
        rng = random.Random(51)
        for _ in range(60):
            x, v = rng.randrange(550), rng.uniform(y+3, y+112)
            b.seg(x, v, x+rng.uniform(6, 40), v, 0x9CDBF0, 2, rng.uniform(.1, .45))


def window(b, weather, t, x, y, w, h):
    b.c.save()
    b.c.clipRect(skia.Rect.MakeXYWH(x, y, w, h))
    city(b, weather, t)
    b.c.restore()
    b.rect(x, y, w, h, None, 8, INK, 9)
    b.rect(x, y, w, h, None, 8, 0x9DA0B7, 3)
    b.seg(x+w/2, y, x+w/2, y+h, 0x343853, 8)
    b.seg(x, y+h*.55, x+w, y+h*.55, 0x343853, 8)


def plant(b, x, y):
    with b.at(x, y):
        for i in range(5):
            with b.at(0, -35, 1, (i-2)*24):
                n = 65+20*(i % 3)
                b.shape(0x368C7F if i % 2 else 0x50BA94,
                        [(0, 0), (-15, -15, -27, -n+23, 0, -n), (23, -n+23, 17, -19, 0, 0)], INK, 2.7)
        b.shape(0xE57650, [(-38, -45), (38, -45), (28, 0), (-28, 0)], INK, 4)


def ceiling_lamp(b, x, y, color=0x277D7B):
    with b.at(x, y):
        b.seg(0, -380, 0, -22, INK, 5)
        b.glow(0, 12, 118, 0xFFCC75, .4)
        b.dot(0, 10, 14, 0xFFF8BC, INK, 3)
        b.shape(color, [(-47, 6), (-39, -20, -12, -24), (-10, -35), (10, -35), (12, -24), (39, -20, 47, 6)], INK, 4)
        b.oval(0, 7, 48, 6, 0xFFBD57, INK, 3)


def streetlight(b, x, y):
    with b.at(x, y):
        b.line([(0, 420), (0, 23), (0, -10, 22, -16, 67, -16)], INK, 11)
        b.shape(0x243153, [(37, 0), (46, -29, 90, -29, 96, 0)], INK, 3)
        b.oval(66, 0, 28, 5, 0xFFE899)
        b.glow(66, 5, 104, 0xFFCA66, .66)


def tree(b, x, y, scale):
    with b.at(x, y, scale):
        b.rect(-14, -150, 28, 150, 0x8A5540, 8, INK, 4)
        for dx, dy, r in ((-48, -170, 58), (48, -176, 62), (0, -232, 72), (0, -168, 66)):
            b.dot(dx, dy, r+4, INK)
        for dx, dy, r in ((-48, -170, 58), (48, -176, 62), (0, -232, 72), (0, -168, 66)):
            b.dot(dx, dy, r, 0x4FAE85)
        b.dot(-24, -246, 22, 0x8FD6A0, alpha=.7)


def street(b, weather, t):
    city(b, weather, t)
    ground(b, 635, wet=weather == "rain")
    for i in range(-1, 7):
        b.rect(20+i*96, 540, 6, 100, INK)
    for y, h in ((540, 9), (587, 3), (616, 3)):
        b.rect(-50, y, 650, h, INK)
    streetlight(b, 22, 215)


def office(b, weather, t):
    b.gradient(-40, 0, 620, 640, [0xFF33456E, 0xFF6C7FA6])
    window(b, weather, t, 46, 110, 448, 420)
    b.rect(-40, 560, 620, 80, 0x3B3F63, edge=INK)
    ground(b, 640, 0x8C7391)
    ceiling_lamp(b, 455, 75)
    plant(b, 36, 660)


def home(b, weather, t):
    b.gradient(-40, 0, 620, 640, [0xFFB96F6A, 0xFFF2B98E])
    for x in range(-20, 580, 62):
        b.rect(x, 0, 20, 640, 0xFFE3B8, alpha=.13)
    window(b, weather, t, 40, 145, 225, 250)
    b.rect(352, 190, 128, 104, 0xFFF1D6, 6, INK, 6)
    b.shape(0x6BB8A8, [(364, 282), (400, 232), (422, 262), (442, 244), (470, 282)], INK, 3)
    b.dot(454, 218, 13, 0xFFCC49, INK, 3)
    ground(b, 640, 0xA9715F)
    b.rect(58, 482, 424, 120, 0x4C8E9C, 34, INK, 5)
    b.rect(36, 548, 468, 98, 0x5BA6B3, 30, INK, 5)
    for x in (30, 458):
        b.rect(x, 524, 52, 122, 0x4C8E9C, 24, INK, 5)
    ceiling_lamp(b, 300, 80, 0xE57650)


def cafe(b, weather, t):
    city(b, weather, t)
    ground(b, 620, 0xA06A5C)
    for x in (16, 263, 512):
        b.rect(x, 0, 12, 620, 0x422A40)
    for i in range(10):
        color = 0xF8684A if i % 2 == 0 else 0xFFE3AE
        b.rect(i*60-30, 40, 60, 87, color, 27, INK, 3)
        b.rect(i*60-28.7, -10, 57.4, 110, color)
    ceiling_lamp(b, 270, 188)


def park(b, weather, t):
    sky(b, weather, 620, 700)
    b.shape(0x78B98E, [(-60, 560), (80, 420, 250, 470, 330, 540), (420, 450, 540, 440, 600, 520),
                       (600, 700), (-60, 700)], None)
    b.shape(0x5CA27C, [(-60, 600), (110, 520, 300, 600, 380, 610), (470, 550, 560, 560, 600, 590),
                       (600, 700), (-60, 700)], None)
    tree(b, 52, 650, 1.0)
    tree(b, 505, 640, .82)
    ground(b, 650, 0x8E8A6E, wet=weather == "rain")
    b.rect(152, 575, 236, 18, 0xC8825A, 7, INK, 4)
    b.rect(152, 603, 236, 18, 0xC8825A, 7, INK, 4)
    for x in (170, 362):
        b.rect(x, 590, 9, 66, INK)


def night(b, weather, t):
    b.gradient(-40, 0, 620, 960, [0xFF141A3D, 0xFF262A55])
    window(b, "rain" if weather == "rain" else "night", t, 62, 105, 416, 400)
    b.rect(-90, -90, 720, 1100, 0x0E183E, alpha=.22)
    b.glow(120, 530, 190, 0xFFD36E, .24)
    ground(b, 640, 0x423A5C)


def spotlight(b, weather, t):
    b.gradient(0, 0, 540, 960, [0xFF191938, 0xFF80415A, 0xFFFF9C55, 0xFF321A3F], [0, .36, .62, .95])
    with b.at(270, 400):
        for i in range(20):
            with b.at(0, 0, 1, i*18+4*sin(t*.95)):
                b.shape(0xFFCE81, [(-5, -120), (-30, -730), (32, -730)], None, alpha=.08)
    b.glow(270, 410, 340, 0xFFB65C, .45)
    b.oval(270, FLOOR+4, 230, 38, 0xFFD58A, alpha=.22)


BACKDROPS = {"street": street, "office": office, "home": home, "cafe": cafe, "park": park,
             "night": night, "spotlight": spotlight}

# World area covered by a pre-rendered backdrop, and its pixels per world unit.
LEFT, TOP, SPAN_X, SPAN_Y, DENSITY = -40, 0, 620, 960, 2.5


@lru_cache(maxsize=12)
def backdrop(name, weather):
    """Backdrops never move, so paint each once; full-screen blending is too slow per frame."""
    pixels = np.zeros((int(SPAN_Y*DENSITY), int(SPAN_X*DENSITY), 4), np.uint8)
    surface = skia.Surface(pixels, skia.ColorType.kBGRA_8888_ColorType)
    b = Brush(surface.getCanvas())
    b.c.clear(0xFF10162F)
    b.c.scale(DENSITY, DENSITY)
    b.c.translate(-LEFT, -TOP)
    BACKDROPS[name](b, weather, 0)
    surface.flushAndSubmit()
    return pixels.view(np.uint32)[..., 0]


def draw_back(frame, name, weather, cx, cy, zoom):
    """Fill a BGRA frame (2 output pixels per canvas unit) with the camera's view."""
    source = backdrop(name, weather)
    height, width = frame.shape[:2]
    x = ((np.arange(width)+.5)/2 - width/4)/zoom + cx
    y = ((np.arange(height)+.5)/2 - height/4)/zoom + cy
    columns = np.clip((x-LEFT)*DENSITY, 0, source.shape[1]-1).astype(np.intp)
    rows = np.clip((y-TOP)*DENSITY, 0, source.shape[0]-1).astype(np.intp)
    np.copyto(frame.view(np.uint32)[..., 0], source.take(rows, axis=0).take(columns, axis=1))


def draw_front(b, name, weather, t):
    if name == "cafe":
        b.rect(-35, 582, 610, 26, 0xFFBB7D, 2, INK, 4)
        b.rect(-35, 608, 610, 200, 0x8A5058, edge=INK, width=4)
        for x in (196, 346):
            with b.at(x, 586, .9):
                cup(b, t)
    elif name == "night":
        b.rect(-60, 612, 680, 30, 0xB46858, 4, INK, 4)
        b.rect(-60, 642, 680, 180, 0x593344, edge=INK, width=4)
        b.line([(62, 610), (34, 486), (104, 430)], INK, 14)
        b.line([(62, 610), (34, 486), (104, 430)], 0x4BB6A2, 7)
        with b.at(110, 436, 1, -42):
            b.shape(0x31A190, [(-46, 22), (-38, -12, -18, -18), (-9, -33), (10, -33), (14, -18),
                               (40, -9, 46, 22)], INK, 4)
            b.oval(0, 23, 45, 7, 0xFFDF8A, INK, 3)
        with b.at(456, 610):
            cup(b, t)
