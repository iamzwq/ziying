"""Chibi characters. Local coordinates: feet at (0, 0), head centre near y=-229, facing +x."""
from dataclasses import dataclass
from math import pi, sin

from .brush import INK, WHITE, bump

SKIN, SHADE, CHEEK = 0xFFD2A4, 0xEFA078, 0xFF9681


@dataclass(frozen=True)
class Look:
    top: int
    shade: int
    hair: int
    shine: int
    style: str
    skin: int = SKIN
    scale: float = 1.0
    glasses: str = ""
    collar: str = "shirt"


LOOKS = {
    "youth_m": Look(0xFFB52E, 0xEF802A, 0x252842, 0x40445F, "messy", collar="hood"),
    "youth_f": Look(0xF77FA8, 0xD85C8A, 0x4A2B33, 0x6E4350, "long", collar="hood"),
    "buddy": Look(0xFF684F, 0xCF3641, 0x372138, 0x5C3546, "swept", skin=0xFFC295),
    "boss": Look(0x3B4A78, 0x27335A, 0x2E2E3A, 0x8D8FA0, "slick", skin=0xF5BE92, scale=1.06, glasses="clear"),
    "elder": Look(0x9B78C8, 0x74579F, 0xC9C6D0, 0xF1EEF4, "bun", glasses="clear"),
    "tough": Look(0x44C4AB, 0x2A8C88, 0x20253B, 0x374060, "short", skin=0xD69370, scale=1.08, glasses="dark"),
    "child": Look(0x6CBB5A, 0x468F44, 0x4B332B, 0x74564A, "messy", scale=.78, collar="hood"),
}

# pose: (left elbow, left hand, right elbow, right hand, arms drawn over the head)
POSES = {
    "rest": ((-62, -98), (-51, -88), (60, -112), (52, -87), False),
    "hip": ((-70, -105), (-51, -88), (66, -112), (37, -100), False),
    "hold": ((-52, -82), (16, -112), (66, -96), (76, -120), False),
    "up": ((-58, -88), (-34, -110), (62, -108), (58, -188), False),
    "reach": ((-62, -98), (-51, -88), (72, -138), (112, -142), False),
    "give": ((-30, -86), (48, -112), (66, -96), (104, -122), False),
    "stop": ((-62, -98), (-51, -88), (73, -105), (80, -168), True),
    "bow": ((-30, -90), (6, -100), (52, -100), (28, -96), False),
    "chin": ((-40, -91), (3, -130), (50, -95), (22, -176), True),
    "face": ((-58, -101), (-44, -188), (58, -101), (46, -190), True),
    "cheer": ((-78, -168), (-70, -236), (80, -168), (74, -236), True),
    "cross": ((-50, -104), (32, -130), (50, -104), (-10, -138), True),
}


@dataclass
class State:
    mood: str = "calm"
    pose: str = "rest"
    step: float = 0
    lean: float = 0
    tilt: float = 0
    drop: float = 0
    gaze: float = .7


def hand(state, side="right"):
    elbow = 3 if side == "right" else 1
    return POSES[state.pose][elbow]


def head(b, t, look, mood, gaze, phase=0):
    hair, shine = look.hair, look.shine
    if look.style == "long":
        b.shape(hair, [(-78, -10), (-92, -80, 92, -100, 80, -10), (94, 70), (58, 96),
                       (-58, 96), (-94, 70)], INK, 4)
    b.dot(-1, -8, 73, hair, INK, 4.2)
    for x in (-63, 65):
        b.oval(x, 13, 15, 18, look.skin, INK, 4)
        b.line([(x-5, 13), (x, 5, x+5, 14)], SHADE, 3.2)
    b.shape(look.skin, [(-62, -27), (-53, -65, 38, -73, 61, -30), (65, -13, 66, 11, 67, 22),
                        (70, 51, 38, 64, 2, 64), (-39, 64, -66, 50, -64, 14)], INK, 4.2)
    b.line([(-58, 20), (-54, 50, -24, 57, 6, 59)], SHADE, 4, .65)
    if look.style in ("messy", "long"):
        b.shape(hair, [(-61, 15), (-67, 0, -66, -19, -57, -33), (-40, -63, -12, -76, 28, -65),
                       (64, -57, 76, -36, 67, -11), (59, -13, 54, -18, 52, -27), (53, -18, 43, -12, 29, -14),
                       (32, -19, 33, -23, 30, -30), (23, -16, 5, -12, -5, -15), (-1, -21, 0, -27, -2, -31),
                       (-10, -18, -26, -14, -42, -18), (-41, -11, -47, -4, -52, -6), (-52, 6, -61, 15)], None)
        if look.style == "messy":
            b.shape(hair, [(-37, -63), (-59, -96, -19, -103, -12, -75), (-7, -102, 26, -106, 15, -86),
                           (7, -84, 1, -74, 1, -70)], INK, 3.4)
            b.oval(-12, -64, 38, 13, hair)
        b.line([(-49, -42), (-40, -58, -17, -58)], shine, 7)
    elif look.style == "swept":
        b.shape(hair, [(-62, 12), (-75, -15, -68, -59, -28, -73), (0, -88, 34, -73, 56, -89),
                       (75, -109, 90, -73, 74, -54), (91, -11, 28, -3, -19, -29),
                       (-26, -20, -38, -13, -50, -14), (-54, 1, -62, 12)], INK, 4)
        b.line([(-49, -44), (-28, -76, 32, -54, 60, -73)], shine, 8)
    elif look.style == "bun":
        b.dot(-20, -88, 30, hair, INK, 4)
        b.shape(hair, [(-64, 8), (-78, -50, -30, -84, 4, -78), (52, -84, 80, -40, 66, -6),
                       (48, -36, 20, -50, 2, -52), (-18, -34, -52, -30, -64, 8)], INK, 4)
        b.line([(-42, -46), (-22, -68, 4, -66)], shine, 6)
    else:
        height = -74 if look.style == "slick" else -68
        b.shape(hair, [(-61, 13), (-78, -35, -53, height, -26, height), (21, height-10, 68, height+3, 65, -21),
                       (33, -22, 8, -24, -23, -33), (-25, -17, -44, -15, -52, -16)], INK, 4)
        b.line([(-35, -54), (0, height+6, 34, -52)], shine, 6)
    face(b, t, look, mood, gaze, phase)


def face(b, t, look, mood, gaze, phase):
    happy = mood in ("happy", "smug")
    sad = mood in ("sad", "worried", "tired")
    alarm = mood == "shock"
    tough = mood in ("firm", "smug", "angry")
    closed = mood in ("happy", "tired")
    blink = bump((t+phase) % 3.03, 2.75, .14)
    p = 5 + gaze*4
    for side in (-1, 1):
        x = 24*side + p
        b.oval(41*side+3, 27, 10, 5, CHEEK, alpha=.75)
        if look.glasses == "dark":
            continue
        if closed:
            b.line([(x-7, 11), (x, 11+(-10 if happy else 8), x+7, 11)], INK, 3.5)
        else:
            if alarm:
                b.oval(x, 10, 11.8, 15, WHITE, INK, 2.4)
            cx, cy = x + gaze*2, 10 + (4 if sad else 0)
            height = max(1.4, (1-blink) * (7 if alarm or mood == "smug" else 9))
            b.oval(cx, cy, 5.2, height, INK)
            if height > 5:
                b.dot(cx+1.2, cy-2.9, 1.6, WHITE)
        by = -1 if tough else (-8 if alarm else -4)
        dy = -5 if sad else (6 if mood == "angry" else 4 if tough else 1)
        if side == 1 and mood == "smug":
            by -= 7
        b.line([(x-side*8, by+dy), (x+side, by-3, x+side*9, by-dy)], INK, 3.4)
    if look.glasses:
        dark = look.glasses == "dark"
        for i in (-1, 1):
            x = 26*i + p - 22
            b.rect(x, 0 if dark else -3, 44, 26 if dark else 30, 0x10172F if dark else None, 9, INK, 3)
            if dark:
                b.line([(x+9, 18), (x+18, 6)], 0x718495, 3)
        b.seg(p-4, 9, p+4, 9, INK, 4)
    mx = p + 2
    if mood == "smug":
        b.shape(WHITE, [(mx-12, 33), (mx+4, 36, mx+20, 27), (mx+14, 49, mx-5, 46, mx-12, 33)], INK, 2.8)
    elif mood == "happy":
        b.shape(0x913F48, [(mx-10, 32), (mx, 35, mx+10, 32), (mx+9, 48, mx-10, 48, mx-10, 32)], INK, 2.8)
    elif mood == "shock":
        b.oval(mx, 38, 6.5, 8, 0x984354, INK, 3)
    elif mood == "angry":
        b.shape(0x913F48, [(mx-12, 42), (mx-4, 28, mx+6, 28, mx+12, 42)], INK, 3)
    elif mood == "firm":
        b.seg(mx-8, 36, mx+8, 36, INK, 3.5)
    elif mood == "worried":
        b.line([(mx-11, 38), (mx-5, 34, mx, 39), (mx+5, 34, mx+10, 38)], INK, 3.2)
    else:
        curve = -8 if sad else 8
        b.line([(mx-9, 35), (mx, 35+curve, mx+9, 35)], INK, 3.35)


def drop(b, x, y, scale, angle=0):
    with b.at(x, y, scale, angle):
        b.shape(0x75DEEA, [(0, -18), (4, -11, 12, -4, 9, 3), (7, 14, -8, 13, -9, 3),
                           (-12, -4, -4, -12, 0, -18)], INK, 2)
        b.seg(-4, 0, -3, 3, WHITE, 2.5)


def arm(b, start, elbow, end, look, palm=False):
    b.line([start, elbow, end], INK, 34)
    b.line([start, elbow, end], look.top, 26)
    b.dot(*end, 14, look.skin, INK, 3.6)
    if palm:
        x, y = end
        b.rect(x-13, y-22, 26, 35, look.skin, 12, INK, 3.6)
        b.seg(x-3, y-17, x-3, y-10, SHADE, 2)
        b.seg(x+4, y-17, x+4, y-10, SHADE, 2)


def legs(b, look, step):
    for i in (-1, 1):
        x = 23*i
        foot = x + step*28*i
        lift = abs(sin(step*pi))*14 if step*i > 0 else 0
        points = [(x, -87), (x+10+step*i*18, -53-lift), (foot, -16-lift)]
        b.line(points, INK, 37)
        b.line(points, 0x36395A, 30)
        with b.at(foot, -lift):
            b.rect(-15, -28, 29, 12, WHITE, 4, INK, 3)
            b.shape(WHITE, [(-19, -14), (-16, -25, -5, -21), (7, -16), (17, -20, 32, -13, 31, -5),
                            (32, 1, -19, 1, -19, -1)], INK, 3.5)
            b.rect(-14, -15, 16, 7, look.top, 3)
            b.seg(-17, -5, 28, -5, INK, 2)


def torso(b, look):
    b.shape(look.shade, [(-32, -167), (-61, -182, -61, -151, -45, -131), (32, -129), (48, -168, 23, -175)], INK, 4)
    b.shape(look.top, [(-43, -79), (-46, -139, -38, -181, -5, -178), (34, -181, 39, -157, 45, -83),
                       (30, -71, -20, -69, -43, -79)], INK, 4)
    b.shape(look.shade, [(-39, -104), (0, -82, 42, -104), (43, -81), (1, -70, -39, -80)], None)
    b.line([(-42, -85), (0, -78, 43, -88)], INK, 2.3)
    if look.collar == "hood":
        b.shape(look.shade, [(-36, -164), (-53, -200, -38, -186, 22, -175), (48, -176, 40, -158, 27, -152),
                             (14, -144, -28, -152, -36, -164)], INK, 3)
        for i in (0, 15):
            b.seg(i, -151, i+1, -131+i*.33, WHITE, 3.2)
            b.dot(i+1, -131+i*.33, 2.6, INK)
    else:
        b.shape(0xFFE6BB, [(-21, -171), (2, -145), (12, -159), (23, -147), (34, -172)], INK, 2.8)
        for y in (-129, -110, -92):
            b.dot(12, y, 2.4, INK)


def person(b, t, look, state, phase=0, carry=None):
    """Draw at the current origin; carry(b, x, y) draws the held item in the front hand."""
    left_elbow, left_hand, right_elbow, right_hand, over = POSES[state.pose]
    if state.step and state.pose == "rest":
        left_hand = (-47+state.step*20, -92)
        right_hand = (51-state.step*20, -91)
    legs(b, look, state.step)
    dy = 2.35*sin(t*3.9+phase*4) + state.drop - abs(state.step)*4
    with b.at(0, -81+dy, 1, state.lean):
        b.c.translate(0, 81)
        back = lambda: arm(b, (26, -151), right_elbow, right_hand, look, state.pose == "stop")
        front = lambda: arm(b, (-30, -146), left_elbow, left_hand, look)
        if not over:
            back()
        torso(b, look)
        if not over:
            front()
        with b.at(1, -229, 1, state.tilt):
            head(b, t, look, state.mood, state.gaze, phase)
        if over:
            front()
            back()
        if carry:
            carry(b, *right_hand)
