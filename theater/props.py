"""Hand props and comic effects. Each item is drawn around its grip point."""
import random
from math import pi, sin

from .brush import INK, WHITE


def files(b, t, count=2):
    for j in range(count):
        color = (0xFFAB5A, 0x4CC6BD, 0xF67665, 0x8B9BEB)[j % 4]
        with b.at((j % 3-1)*3, -j*22-10, 1, (-1.5, 1.5, 0)[j % 3]):
            b.rect(-46, -11, 92, 22, color, 4, INK, 3)
            b.rect(-39, -7, 84, 14, WHITE, 2, INK, 2)
            b.seg(-28, -1, 40, -1, 0xDEB189, 1.6)


def money(b, t):
    for j in range(3):
        with b.at(j*6-6, -j*9-6, 1, j*5-6):
            b.rect(-32, -17, 64, 32, 0x7FD08A, 5, INK, 3)
            b.dot(0, -1, 10, 0xD9F2C9, INK, 2)
            b.text("¥", 0, -1, 16, INK, 20)


def bread(b, t):
    with b.at(0, -4):
        b.shape(0xD46A32, [(-36, 0), (-43, -15, -24, -39, 3, -38), (31, -37, 47, -11, 34, 0),
                           (26, 8, -27, 10, -36, 0)], INK, 3.5)
        b.shape(0xF9BA5E, [(-36, -10), (-30, -49, 27, -48, 36, -10), (12, -8), (-20, -8)], None)
        for j in range(3):
            x = -20+17*j
            b.line([(x, -18), (x+1, -25, x+9, -28)], 0xAF522D, 4)


def gift(b, t):
    b.rect(-28, -40, 56, 46, 0xF67665, 5, INK, 3.5)
    b.rect(-7, -40, 14, 46, 0xFFDD57)
    b.rect(-33, -50, 66, 15, 0xFF8E59, 4, INK, 3.5)
    for side in (-1, 1):
        b.oval(side*13, -58, 13, 9, 0xFFDD57, INK, 3)


def umbrella(b, t):
    b.line([(0, -205), (0, 14), (0, 30, -22, 30, -22, 14)], INK, 8)
    with b.at(0, -205, .62):
        b.shape(0xFFAA32, [(-232, 156), (-220, 80, -129, 0, 0, 0), (121, 0, 214, 64, 232, 156),
                           (183, 135, 136, 150, 113, 168), (74, 145, 22, 153, 0, 174),
                           (-30, 148, -79, 147, -114, 168), (-140, 148, -189, 137, -232, 156)], INK, 7)
        b.shape(0xFFDD57, [(-232, 156), (-220, 80, -129, 0, 0, 0), (-66, 18, -106, 82, -114, 168),
                           (-149, 144, -190, 139, -232, 156)], INK, 4)
        b.shape(0xFFCF42, [(0, 0), (50, 12, 102, 72, 113, 168), (75, 145, 24, 154, 0, 174)], INK, 4)
        b.line([(-164, 72), (-136, 42, -87, 31)], WHITE, 8, .85)
        b.dot(0, -8, 8, 0xBE5B31, INK, 3)


def phone(b, t):
    b.rect(-19, -46, 38, 62, 0x2E3355, 8, INK, 3)
    b.rect(-14, -39, 28, 46, 0x9BE7F5, 4)
    b.dot(8, -34, 6, 0xFF684F, INK, 2)


def heart(b, t, color=0xFF5C6C):
    s = 1 + .07*sin(t*6)
    with b.at(0, -26, s):
        b.shape(color, [(0, 26), (-52, -6, -28, -48, 0, -20), (28, -48, 52, -6, 0, 26)], INK, 3.5)
        b.line([(-24, -15), (-18, -24, -9, -23)], WHITE, 4)


def clock(b, t):
    with b.at(0, -26):
        b.dot(0, 0, 36, 0xFF8E59, INK, 4)
        b.dot(0, 0, 27, WHITE, INK, 3)
        for length, speed in ((19, 2.4), (13, .4)):
            with b.at(0, 0, 1, t*speed*57):
                b.seg(0, 0, 0, -length, INK, 4)


def book(b, t):
    with b.at(0, -14, 1, -8):
        b.rect(-33, -28, 66, 52, 0x4BA6C9, 5, INK, 3.5)
        b.rect(-24, -28, 6, 52, 0xFFDD57)
        b.seg(-8, -12, 22, -12, WHITE, 4)


def cup(b, t):
    b.oval(22, -18, 13, 13, 0x44C4AB, INK, 3)
    b.shape(0x44C4AB, [(-23, -37), (24, -37), (22, 1, 11, 2), (0, 6, -14, 2), (-23, -3, -23, -37)], INK, 3.5)
    b.oval(0, -37, 23, 6, WHITE, INK, 3)
    for j in (0, 1):
        f = (t+j*.5) % 1
        b.line([(-9+j*17, -50-15*f), (j*14, -63-24*f, -7+j*11, -77-21*f)], WHITE, 2.3, 1-f)


ITEMS = {"files": files, "money": money, "bread": bread, "gift": gift, "umbrella": umbrella,
         "phone": phone, "heart": heart, "clock": clock, "book": book, "cup": cup}


def item(b, name, t, x, y, scale=1):
    if name in ITEMS:
        with b.at(x, y, scale):
            ITEMS[name](b, t)


def sparkle(b, x, y, r, color=WHITE):
    b.shape(color, [(x, y-r), (x+r*.1, y-r*.1, x+r*.75, y), (x+r*.1, y+r*.1, x, y+r),
                    (x-r*.1, y+r*.1, x-r*.75, y), (x-r*.1, y-r*.1, x, y-r)], None)


def stress(b, x, y, angle=0, scale=1):
    with b.at(x, y, scale, angle):
        for n in (-1, 0, 1):
            b.seg(4*n, -13, 14*n, -30+abs(n)*6, INK, 7)
            b.seg(4*n, -13, 14*n, -30+abs(n)*6, 0xFFCC49, 3.5)


def anger(b, x, y, scale=1):
    with b.at(x, y, scale):
        for angle in (0, 90, 180, 270):
            with b.at(0, 0, 1, angle):
                b.line([(5, -18), (7, -7, 18, -5)], INK, 8)
                b.line([(5, -18), (7, -7, 18, -5)], 0xFF4F4F, 4.5)


def thought(b, t, name, x, y, scale):
    for dx, dy, r in ((30, 118, 7), (14, 94, 12)):
        b.dot(x+dx*scale, y+dy*scale, r*scale, WHITE, INK, 3)
    with b.at(x, y, scale, sin(t*1.8)*2):
        b.shape(WHITE, [(-72, 30), (-104, 18, -96, -30, -62, -26), (-60, -70, -4, -74, 8, -42),
                        (44, -76, 92, -40, 72, -12), (108, -4, 100, 48, 62, 40),
                        (48, 74, 2, 72, -10, 56), (-40, 78, -80, 62, -72, 30)], INK, 4.5)
        if name == "question":
            b.text("?", 0, 2, 88, 0xFF684F, 80, stroke=2)
        else:
            item(b, name, t, 0, 30, 1 if name != "umbrella" else .5)


def rain(b, t, shelters=()):
    """shelters are (x, y) canopy tops; drops stop at the umbrella."""
    rng = random.Random(234)
    for _ in range(230):
        speed = rng.uniform(500, 845)
        x = (rng.uniform(-80, 640) - speed*.145*t) % 660 - 60
        y = (rng.uniform(0, 760) + speed*t) % 790 - 30
        h = rng.uniform(10, 24)
        alpha = rng.uniform(.21, .6)
        if y > 710 or any(abs(x-u) < 140 and y > v + ((x-u)/144)**2*82 for u, v in shelters):
            continue
        b.seg(x, y, x-h*.145, y+h, 0xC8E6FF, 1.25, alpha)
    for i in range(40):
        p = (t*2.32+i*5.735) % 1
        b.oval((i*73) % 551, 686+(i*67) % 60, 2+p*10, 1+p*2, None, 0xD6F5FB, .85, (1-p)*.65)


def confetti(b, t, start):
    for i in range(30):
        q = (t-start)*.6 - (i % 7)*.04
        if not 0 < q < 1:
            continue
        x = 270 + sin(i*2.4)*(60+200*q)
        y = 420 - sin(q*pi)*160 + q*q*260
        b.rect(x, y, 9, 14, (0xFFCC49, 0xFF684F, 0x44C4AB, 0x8B9BEB)[i % 4], 2, alpha=1-q*q)
