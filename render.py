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


@dataclass
class Beat:
    shot: Shot
    accent: float


@dataclass
class Node:
    beats: list[Beat]
    x: int
    y: int
    start: float

    @property
    def shot(self):
        return self.beats[0].shot

    def positions(self):
        if len(self.beats) == 1:
            return [(self.x, self.y)]
        if len(self.beats) == 2:
            return [(self.x-174, self.y), (self.x+174, self.y)]
        return [(self.x-174, self.y-85), (self.x+174, self.y-85), (self.x, self.y+120)]


def layout(plan: Plan, cues, duration):
    steps = {"right": (740, 0), "left": (-740, 0), "down": (0, 510),
             "rise": (640, -510), "fall": (110, 510)}
    nodes = []
    x = y = 0
    for s, cue in zip(plan.shots, cues, strict=True):
        start = cue["accent"]
        beat = Beat(s, cue["accent"])
        if nodes:
            group = nodes[-1]
            elapsed = start-group.start
            paired = s.join and s.relation in ("parallel", "turn")
            has_room = len(group.beats) < 3
            if has_room and ((paired and elapsed <= 8) or elapsed < 3.5):
                group.beats.append(beat)
                continue
            options = [steps[s.direction], *steps.values(), (-110, 510), (0, -510)]
            for distance in range(1, len(nodes)+2):
                for dx, dy in options:
                    u, v = x + distance*dx, y + distance*dy
                    if all(abs(u - n.x) >= 680 or abs(v - n.y) >= 500 for n in nodes):
                        break
                else:
                    continue
                x, y = u, v
                break
        nodes.append(Node([beat], x, y, start))
    return nodes


def transition(b, t):
    length = 1.5 - .6*b.shot.hold
    return ease((t - b.start + .65) / length)


def camera(nodes, starts, t):
    def framing(index):
        node = nodes[index]
        if not index:
            z = 1 if node.shot.camera != "push" else .93 + .07*ease(t/1.5)
            return node.x, node.y-80, z
        if node.shot.camera == "pull":
            return node.x, node.y+60, .94
        if node.shot.camera == "glide":
            drift = ease((t-node.start+.5)/1.6)
            return node.x+mix(-26, 0, drift), node.y+60, .97
        return node.x, node.y+60, 1.05 if node.shot.camera == "push" else 1

    i = max(0, bisect_right(starts, t+.65)-1)
    if not i:
        return framing(0)
    p = transition(nodes[i], t)
    x, y, z = framing(i-1)
    u, v, w = framing(i)
    arc = 4*p*(1-p)
    bend = -24 if nodes[i].shot.relation == "turn" else 18
    return mix(x, u, p) + bend*arc, mix(y, v, p), mix(z, w, p)*(1-.06*arc)


def overview_camera(nodes):
    points = [point for node in nodes for point in node.positions()]
    left = min(x for x, _ in points) - 330
    right = max(x for x, _ in points) + 330
    top = min(y for _, y in points) - 380
    bottom = max(y for _, y in points) + 380
    z = min(.96, 720/(right-left), 980/(bottom-top))
    return (left+right)/2, (top+bottom)/2, z


def connect(c, a, b, theme, t, opacity):
    color = theme[4] if b.shot.relation in ("turn", "cause") else theme[3]
    p = ease((t-b.start+.22)/.88)
    parents, children = a.positions()[:2], b.positions()[:2]
    if len(a.beats) == 3:
        parents = a.positions()[2:]
    # Split or converge the branches instead of moving between sibling words.
    for i in range(max(len(parents), len(children))):
        x, y = parents[i % len(parents)]
        u, v = children[i % len(children)]
        if a.y == b.y:
            if i:
                break
            sign = 1 if b.x > a.x else -1
            x, u = a.x+sign*315, b.x-sign*315
            y, v = a.y, b.y
            control = ((x+u)/2, y+50)
        else:
            sign = 1 if v > y else -1
            y += sign*(137 if len(parents) == 1 else 93)
            v -= sign*(118 if len(children) == 1 else 84)
            control = (u + (40 if x == u else 0), (v+y)/2)
        curve(c, [(x, y), (*control, u, v)], color, 5, p*1.18, opacity)
        c.save()
        c.translate(u, v)
        c.rotate(math.degrees(math.atan2(v-control[1], u-control[0])))
        curve(c, [(-28, -14), (0, 0), (-27, 15)], color, 6, p*5-4, opacity)
        c.restore()


def keyword(c, beat, theme, t, compact, index):
    _, _, black, blue, red, yellow, title, _ = theme
    s = beat.shot
    if t < beat.accent:
        return
    limit = 274 if compact else 514
    size = [0, 122, 146, 166][s.weight] * (.64 if compact else 1)
    a = ease((t-beat.accent+.09)/.44)
    draw = ease((t-beat.accent-.1)/.67)
    c.save()
    if theme != THEMES["print"]:
        c.rotate([-3, 2, -1.5, 3][index % 4])
    c.scale(.94+.06*a, .94+.06*a)
    h = min(size, limit / len(s.focus))
    half = min(limit, size * len(s.focus)) / 2
    if s.mark == "highlight" or s.weight == 3 and s.mark != "circle":
        curve(c, [(-half, h*.25), (0, h*.21, half, h*.16)], yellow, h*.43, draw, .92)
    color = blue if s.weight > 1 else black
    tint = sum(int(mix((black >> k) & 255, (color >> k) & 255, a)) << k for k in (0, 8, 16))
    w = text(c, s.focus, title, size, 0, 0, tint, limit, True, h * (.008 + a*s.weight*.007))
    annotation(c, s.mark, w, h, red, draw)
    if s.weight > 1 and not compact:
        rays(c, min(w/2 + 3, 243), -h*.52 - 5, red, draw)
    c.restore()


def cluster(c, node, theme, t, index, decoration):
    _, _, ink, blue, red, yellow, _, _ = theme
    compact = len(node.beats) > 1
    for j, (beat, (x, y)) in enumerate(zip(node.beats, node.positions())):
        c.save()
        c.translate(x, y)
        keyword(c, beat, theme, t, compact, index+j)
        if decoration > 0 and len(node.beats) < 3 and t >= beat.accent:
            if decoration < 1:
                c.saveLayerAlpha(skia.Rect.MakeXYWH(-330, -360, 660, 700), int(255*decoration))
            else:
                c.save()
            c.translate(0, (-1 if index == 0 else 1)*(160 if compact else 225))
            scale = .6 if compact else 1.15
            c.scale(scale, scale)
            sketch(c, beat.shot.icon, ink, blue, red, yellow, ease((t-beat.accent+.18)/.78))
            star(c, -194, -70, 26, blue)
            star(c, 190, 47, 30, yellow)
            star(c, 216, 20, 14, red)
            c.restore()
        c.restore()


def title_lines(title):
    parts = [p for p in re.split(r"[，,、：: ]+", title) if p]
    lines = []
    for part in parts or [title]:
        count = math.ceil(len(part) / 8)
        size = math.ceil(len(part) / count)
        lines.extend(part[i:i+size] for i in range(0, len(part), size))
    return lines[:3] if len(lines) <= 3 else [*lines[:2], "".join(lines[2:])]


class Scene:
    def __init__(self, plan, cues, duration, style, captions, title=""):
        self.plan = plan
        self.title = title
        self.nodes = layout(plan, cues, duration)
        self.starts = [n.start for n in self.nodes]
        self.duration = duration
        self.overview_start = min(
            max(0, duration-.65),
            max(self.nodes[-1].start+1.4, duration-2.8),
        )
        self.overview = overview_camera(self.nodes)
        self.captions = captions
        self.caption_starts = [caption["start"] for caption in captions]
        self.theme = THEMES[style]
        self.pixels = np.empty((HEIGHT, WIDTH, 4), np.uint8)
        self.surface = skia.Surface(self.pixels, skia.ColorType.kBGRA_8888_ColorType)
        self.dots = [skia.Point(x, y) for y in range(-1800, 1872, 36) for x in range(-1080, 1152, 36)]

    def camera_at(self, t):
        x, y, z = camera(self.nodes, self.starts, t)
        p = ease((t-self.overview_start)/.9)
        return tuple(mix(current, target, p)
                     for current, target in zip((x, y, z), self.overview))

    def cover(self):
        c = self.surface.getCanvas()
        bg, grid, black, blue, red, yellow, title_font, body_font = self.theme
        c.clear(0xff000000 | bg)
        for pos in range(18, max(WIDTH, HEIGHT), 36):
            if self.theme == THEMES["paper"]:
                c.drawPoints(skia.Canvas.kPoints_PointMode,
                             [skia.Point(x, pos) for x in range(18, WIDTH, 36)], paint(grid, 2.2))
            else:
                c.drawLine(0, pos, WIDTH, pos, paint(grid, 1))
                if self.theme == THEMES["chalk"]:
                    c.drawLine(pos, 0, pos, HEIGHT, paint(grid, 1))
        c.save()
        c.translate(WIDTH/2, 470)
        c.scale(1.45, 1.45)
        sketch(c, self.plan.shots[0].icon, black, blue, red, yellow, 1)
        c.restore()
        lines = title_lines(self.title)
        size = 200 if len(lines) == 1 else 170
        top = 1010 - (len(lines)-1) * size * .62
        c.save()
        if self.theme != THEMES["print"]:
            c.rotate(-2, WIDTH/2, top)
        for i, line in enumerate(lines):
            y = top + i * size * 1.24
            color = blue if i == len(lines)-1 else black
            if i == len(lines)-1:
                half = min(460, size * len(line) / 2)
                curve(c, [(WIDTH/2-half, y+size*.3), (WIDTH/2, y+size*.25, WIDTH/2+half, y+size*.2)],
                      yellow, size*.42, 1, .92)
            text(c, line, title_font, size, WIDTH/2, y, color, 920, True, size*.018)
        c.restore()
        star(c, 150, 760, 34, blue)
        star(c, 930, 640, 40, yellow)
        star(c, 960, 700, 18, red)
        words = []
        for shot in sorted(self.plan.shots, key=lambda s: -s.weight):
            if shot.focus not in self.title and shot.focus not in words:
                words.append(shot.focus)
        if words:
            y = top + len(lines) * size * 1.24 + 120
            text(c, "  ·  ".join(words[:3]), body_font, 64, WIDTH/2, y, red, 900)
        return self.pixels

    def save_cover(self, path):
        self.cover()
        self.surface.makeImageSnapshot().save(str(path), skia.kPNG)

    def frame(self, t):
        c = self.surface.getCanvas()
        x, y, z = self.camera_at(t)
        bg, grid = self.theme[:2]
        c.clear(0xff000000 | bg)
        c.save()
        c.translate(WIDTH/2, 735)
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
        current = max(0, bisect_right(self.starts, t+.65)-1)
        node = self.nodes[current]
        p = transition(node, t) if current else 1
        if t >= self.overview_start:
            visible = [i for i, n in enumerate(self.nodes) if t >= n.start-.5]
            for i in visible:
                if i:
                    connect(c, self.nodes[i-1], self.nodes[i], self.theme, t, 1)
            for i in visible:
                cluster(c, self.nodes[i], self.theme, t, i, 1)
        else:
            for i in range(max(0, current-1), current+1):
                n = self.nodes[i]
                opacity = 1 if i == current else 1-p
                if not opacity:
                    continue
                if i == current and i:
                    connect(c, self.nodes[i-1], n, self.theme, t, 1)
                if opacity < 1:
                    bounds = skia.Rect.MakeXYWH(n.x-370, n.y-385, 740, 770)
                    c.saveLayerAlpha(bounds, round(255*opacity))
                decoration = 1 if i == current else 0
                cluster(c, n, self.theme, t, i, decoration)
                if opacity < 1:
                    c.restore()
        c.restore()
        # Screen-space captions must never inherit the camera transform.
        c.drawRect(skia.Rect.MakeLTRB(0, 1470, WIDTH, HEIGHT), paint(bg))
        idx = max(0, bisect_right(self.caption_starts, t)-1)
        lines = self.captions[idx]["lines"]
        for j, line in enumerate(lines):
            baseline = 1590 + (j-(len(lines)-1)/2)*78
            text(c, " ".join(line.split()), "msyhbd.ttc", 58, WIDTH/2, baseline,
                 self.theme[2], 920)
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
                    first = i == 0 and scene.title
                    proc.stdin.write(scene.cover() if first else scene.frame(i/FPS))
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
    from speech import align
    plan = Plan.model_validate(story["plan"])
    captions = story.get("captions") or align(plan, story["words"], duration)[1]
    scene = Scene(plan, story["cues"], duration, story["style"], captions, story.get("title", ""))
    render(scene, folder / "voice.mp3", folder / "replay.mp4", duration, lambda p: None)
