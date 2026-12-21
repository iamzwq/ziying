import math
import re
import subprocess
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import skia

from director import Plan, ProductionError, Shot
from ink import annotation, curve, paint, rays, sketch, star, text

FPS = 30
WIDTH, HEIGHT = 1080, 1920

# background, guide, ink, emphasis, pencil, marker, title font, body font
THEMES = {
    "paper": (0xFFFCF3, 0xDCD8CB, 0x1B1E28, 0x224DDE, 0xF34A32, 0xFFE354,
              "STXINGKA.TTF", "simkai.ttf"),
    "chalk": (0x162E2D, 0x284340, 0xF6F6EB, 0xFFDD68, 0xFF987B, 0x357A6A,
              "simkai.ttf", "simkai.ttf"),
    "print": (0xF8F5F0, 0xE8E1DB, 0x211D20, 0xC42B20, 0xD93928, 0xF3C7A2,
              "STZHONGS.TTF", "msyhbd.ttc"),
}


def ease(v):
    v = min(1, max(0, v))
    return v * v * (3 - 2*v)


def mix(a, b, p):
    return a + (b-a) * p


def clean(value):
    return re.sub(r"\s+", " ", value).strip(" \t，。！？、；：,.!?;:")


@dataclass
class Node:
    shot: Shot
    x: int
    y: int
    start: float
    accent: float
    end: float

    def emphasis(self, t):
        length = min(.4, (self.end - self.accent) * (1 - self.shot.hold))
        return ease((t - self.accent + .09) / max(.13, length))

    def exit_lead(self):
        return min(.52, (self.end-self.start)*.35, max(.09, (self.end-self.accent)*.57))

    def view(self, t):
        s = self.shot
        p = self.emphasis(t)
        intro = ease((t - self.start) / max(.25, self.accent - self.start))
        z = {"push": mix(.86, 1.12, p), "pull": mix(1.02, .79, p),
             "glide": mix(.87, .99, intro), "hold": 1}[s.camera]
        dx = (intro - .5)*75 if s.camera == "glide" else 0
        return self.x + dx, self.y - 100*(1-intro) if self.accent > self.start else self.y, z


def layout(plan: Plan, cues, duration):
    steps = {"right": (830, 0), "left": (-830, 0), "down": (0, 970),
             "rise": (675, -800), "fall": (675, 800)}
    nodes = []
    x = y = 0
    for i, s in enumerate(plan.shots):
        if i:
            options = [steps[s.direction], *steps.values(), (-675, 800), (-675, -800), (0, -970)]
            for distance in range(1, i+2):
                for dx, dy in options:
                    u, v = x + distance*dx, y + distance*dy
                    if all(abs(u - n.x) >= 655 or abs(v - n.y) >= 855 for n in nodes):
                        break
                else:
                    continue
                x, y = u, v
                break
        end = cues[i+1]["start"] if i+1 < len(cues) else duration
        nodes.append(Node(s, x, y, **cues[i], end=end))
    return nodes


def transition(a, b, t):
    lead = a.exit_lead()
    tail = min(.31, (b.end-b.start)*.29)
    return ease((t - b.start + lead) / (lead + tail))


def camera(nodes, starts, t):
    i = max(0, bisect_right(starts, t)-1)
    if i and transition(nodes[i-1], nodes[i], t) < 1:
        i -= 1
    def framing(index):
        node = nodes[index]
        x, y, z = node.view(t)
        if index > 0 and node.shot.camera == "pull":
            prev = nodes[index-1]
            dx, dy = prev.x-node.x, prev.y-node.y
            fit = min(720 / (abs(dx)+700), 1280 / (abs(dy)+920))
            available = node.end - node.accent
            if index+1 < len(nodes):
                available -= node.exit_lead()
            p = ease((t-node.accent) / max(.24, available*(1-node.shot.hold)))
            return x + dx*p*.49, y + dy*p*.49, mix(z, fit, p)
        return x, y, z

    a = nodes[i]
    x, y, z = framing(i)
    if i == 0:
        z *= mix(.85, 1, ease(t/.75))
    if i+1 == len(nodes):
        return x, y, z
    b = nodes[i+1]
    p = transition(a, b, t)
    u, v, w = framing(i+1)
    arc = 4*p*(1-p)
    bend = -74 if b.shot.relation == "turn" else 39
    pull = mix(.12, .45 if b.shot.relation == "turn" else .37, ease((z-.52)/.3))
    return (mix(x, u, p) + (bend if a.x == b.x else 0)*arc,
            mix(y, v, p) + (bend if a.x != b.x else 0)*arc,
            max(.39, mix(z, w, p) * (1 - arc * pull)))


def connect(c, a, b, theme, t):
    p = transition(a, b, t)
    if p <= 0:
        return
    dx, dy = b.x-a.x, b.y-a.y
    angle = math.degrees(math.atan2(dy, dx))
    distance = math.hypot(dx, dy)
    edge = 445 if not dx and dy > 0 else 315 if not dx else 305 if not dy else 390
    end = 445 if not dx and dy < 0 else 315 if not dx else 305 if not dy else 390
    span = distance - edge - end
    color = theme[4] if b.shot.relation in ("turn", "cause") else theme[3]
    bow = -118 if b.shot.relation == "turn" else 52
    c.save()
    c.translate(a.x, a.y)
    c.rotate(angle)
    c.translate(edge, 0)
    curve(c, [(0, 0), (span*.35, bow, span*.82, bow, span, 0)], color, 6, p*1.55)
    c.translate(span, 0)
    c.rotate(math.degrees(math.atan2(-bow, span*.18)))
    curve(c, [(-35, -16), (0, 0), (-31, 19)], color, 7, p*3-1.8)
    if b.shot.relation == "step":
        curve(c, [(-59, -16), (-24, 0), (-55, 19)], color, 5, p*3-2)
    c.restore()


def cluster(c, n, theme, t, i):
    _, _, black, blue, red, yellow, title, body = theme
    s = n.shot
    before, _, after = s.segment.partition(s.focus)
    before, after = clean(before), clean(after)
    size = [0, 122, 146, 166][s.weight]
    a = n.emphasis(t)
    draw = ease((t-n.accent+.02) / min(.57, max(.16, (n.end-n.accent)*.56)))
    c.save()
    c.translate(n.x, n.y)
    c.rotate([ -3, 2, -1.5, 3 ][i % 4] if theme != THEMES["print"] else 0)
    if before:
        text(c, before, body, 79, -28, -166, black, 460, True, 1.2)
    if after:
        text(c, after, body, 72, 16, 182, black, 480, True, 1.3)
    c.save()
    c.translate(0, 330 if after else 250)
    sketch(c, s.icon, black, blue, red, yellow, ease((t-n.start+.5)/.86))
    c.restore()
    star(c, -243, -239 if before else -168, 32, blue)
    star(c, -208, -275 if before else -198, 15, red)
    star(c, 226, 284 if after else 200, 29, yellow)
    star(c, 250, 251 if after else 166, 16, blue)
    c.save()
    scale = .85 + .15*a
    c.scale(scale, scale)
    h = min(size, 533 / len(s.focus))
    half = min(533, size * len(s.focus)) / 2
    if s.mark == "highlight" or s.weight == 3 and s.mark != "circle":
        curve(c, [(-half, h*.25), (0, h*.21, half, h*.16)], yellow, h*.43, draw, .92)
    color = blue if s.weight > 1 else black
    tint = sum(int(mix((black >> k) & 255, (color >> k) & 255, a)) << k for k in (0, 8, 16))
    w = text(c, s.focus, title, size, 0, 0, tint, 533, True, h * (.008 + a*s.weight*.007))
    annotation(c, s.mark, w, h, red, draw)
    if s.weight > 1:
        rays(c, min(w/2 + 3, 243), -h*.52 - 5, red, draw)
    c.restore()
    c.restore()


class Scene:
    def __init__(self, plan, cues, duration, style):
        self.nodes = layout(plan, cues, duration)
        self.starts = [n.start for n in self.nodes]
        self.theme = THEMES[style]
        self.pixels = np.empty((HEIGHT, WIDTH, 4), np.uint8)
        self.surface = skia.Surface(self.pixels, skia.ColorType.kBGRA_8888_ColorType)
        self.dots = [skia.Point(x, y) for y in range(-1800, 1872, 36) for x in range(-1080, 1152, 36)]

    def frame(self, t):
        c = self.surface.getCanvas()
        x, y, z = camera(self.nodes, self.starts, t)
        bg, grid = self.theme[:2]
        c.clear(0xff000000 | bg)
        c.save()
        c.translate(WIDTH/2, HEIGHT/2 - 40)
        c.scale(z*WIDTH/720, z*WIDTH/720)
        c.save()
        c.translate(-x % 36, -y % 36)
        if self.theme == THEMES["paper"]:
            c.drawPoints(skia.Canvas.kPoints_PointMode, self.dots, paint(grid, 2.2))
        else:
            for pos in range(-1800, 1872, 36):
                c.drawLine(-1080, pos, 1080, pos, paint(grid, 1))
                if self.theme == THEMES["chalk"]:
                    c.drawLine(pos, -1800, pos, 1872, paint(grid, 1))
        c.restore()
        c.translate(-x, -y)
        for i, n in enumerate(self.nodes):
            if i and t < n.start - .55:
                break
            if abs(n.x - x) > 1200 or abs(n.y - y) > 1750:
                continue
            opacity = 1
            if i:
                prev = self.nodes[i-1]
                opacity = ease((t - n.start + prev.exit_lead()) / .18)
                if not opacity:
                    break
                connect(c, prev, n, self.theme, t)
            if opacity < 1:
                bounds = skia.Rect.MakeXYWH(n.x-360, n.y-450, 720, 930)
                c.saveLayerAlpha(bounds, round(255*opacity))
            cluster(c, n, self.theme, t, i)
            if opacity < 1:
                c.restore()
        c.restore()
        return self.pixels


def render(scene: Scene, audio: Path, output: Path, duration: float, progress):
    count = math.ceil(duration * FPS)
    cmd = [
        "ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "rawvideo",
        "-pix_fmt", "bgra", "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS), "-i", "pipe:0",
        "-i", str(audio), "-c:v", "libx264", "-threads", "6", "-preset", "veryfast",
        "-crf", "17", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
        "-movflags", "+faststart", str(output),
    ]
    try:
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
            try:
                for i in range(count):
                    proc.stdin.write(scene.frame(i/FPS))
                    if i % 6 == 0:
                        progress(i/count)
            finally:
                proc.stdin.close()
            if proc.wait():
                raise ProductionError("FFmpeg 编码失败，请检查本机编码器与磁盘空间。")
    except BrokenPipeError as exc:
        raise ProductionError("FFmpeg 编码中断，请检查磁盘空间。") from exc


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Re-render a saved storyboard without network access.")
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    story = json.loads((folder / "storyboard.json").read_text("utf8"))
    duration = story["duration"]
    scene = Scene(Plan.model_validate(story["plan"]), story["cues"], duration, story["style"])
    render(scene, folder / "voice.mp3", folder / "replay.mp4", duration, lambda p: None)
