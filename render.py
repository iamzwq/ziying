import math
import re
import subprocess
from bisect import bisect_right
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import skia

from director import Plan, ProductionError
from ink import CLOSERS, OPENERS, annotation, curve, face, paint, star, text
from speech import letters, timeline

FPS = 30
WIDTH, HEIGHT = 1080, 1920
LINE_CHARS, SCREEN_LINES, SCREEN_LETTERS = 9, 4, 24
SCREEN_MARKS = 4

# background, guide, ink, emphasis, pencil, marker, caption font, small font
THEMES = {
    "paper": (0xFFFCF3, 0xDCD8CB, 0x1B1E28, 0x224DDE, 0xF34A32, 0xFFE354,
              "MaShanZheng-Regular.ttf", "LXGWWenKaiLite-Medium.ttf"),
    "chalk": (0x162E2D, 0x284340, 0xF6F6EB, 0xFFDD68, 0xFF987B, 0x357A6A,
              "LXGWWenKaiLite-Medium.ttf", "LXGWWenKaiLite-Medium.ttf"),
    "print": (0xF8F5F0, 0xE8E1DB, 0x211D20, 0xC42B20, 0xD93928, 0xF3C7A2,
              "NotoSerifSC-Bold.otf", "NotoSansSC-Bold.otf"),
}
FALLBACK_FONT = "NotoSansSC-Bold.otf"
BREAKS = "，。！？；：,.!?;:\n"
SENTENCE_ENDS = "。！？；.!?;\n"


def ease(v):
    v = min(1, max(0, v))
    return v * v * (3 - 2*v)


def title_lines(title):
    parts = [p for p in re.split(r"[，,、：: ]+", title) if p]
    lines = []
    for part in parts or [title]:
        count = math.ceil(len(part) / 8)
        size = math.ceil(len(part) / count)
        lines.extend(part[i:i+size] for i in range(0, len(part), size))
    return lines[:3] if len(lines) <= 3 else [*lines[:2], "".join(lines[2:])]


def sentences(script, words, times):
    """Split into [clauses, ends_paragraph]; a character is (char, spoken time, script position)."""
    word_starts, count = set(), 0
    for word, *_ in words:
        word_starts.add(count)
        count += len(letters(word))
    result, sentence, clause, boundaries = [], [], [], set()
    index = 0

    def spoken():
        return any(letters(c) for c, *_ in clause)

    for i, ch in enumerate(script):
        around = script[max(0, i-1):i], script[i+1:i+2]
        if letters(ch):
            if index in word_starts:
                boundaries.add(i)
            clause.append((ch, float(times[min(index, len(times)-1)]), i))
            index += len(letters(ch))
        elif ch in BREAKS and not (ch in ".,:" and all(c.isdigit() for c in around)):
            if spoken():
                sentence.append(clause)
                clause = []
            if ch in SENTENCE_ENDS and sentence:
                result.append([sentence, False])
                sentence = []
            if ch == "\n" and result:
                result[-1][1] = True
        elif ch.isspace():
            if clause and all(c.isascii() and c.isalnum() for c in around):
                clause.append((" ", clause[-1][1], i))
        elif ch in CLOSERS and not clause and (sentence or result):
            previous = (sentence or result[-1][0])[-1]
            previous.append((ch, previous[-1][1], i))
        else:
            when = clause[-1][1] if clause else float(times[min(index, len(times)-1)])
            clause.append((ch, when, i))
    if spoken():
        sentence.append(clause)
    if sentence:
        result.append([sentence, True])
    return result, boundaries


def wrap(chars, boundaries, spans):
    """Lines of at most LINE_CHARS, cut between words and never inside a marked word."""
    if len(chars) <= LINE_CHARS:
        return [chars]
    cuts = [i for i in range(1, len(chars))
            if (chars[i][2] in boundaries or chars[i][0] in OPENERS)
            and chars[i][0] not in CLOSERS and chars[i-1][0] not in OPENERS
            and not any(a < chars[i][2] < b for a, b, _ in spans)]
    cut = min(cuts or [len(chars)//2], key=lambda i: abs(i - len(chars)/2))
    return wrap(chars[:cut], boundaries, spans) + wrap(chars[cut:], boundaries, spans)


def paginate(script, words, times, spans):
    """One sentence per screen, long ones continued: [(lines, ends_paragraph)]."""
    groups, boundaries = sentences(script, words, times)
    screens = []
    for clauses, ends_paragraph in groups:
        current, count = [], 0
        for clause in clauses:
            lines = wrap(clause, boundaries, spans)
            size = sum(1 for c, *_ in clause if letters(c))
            if current and (len(current)+len(lines) > SCREEN_LINES or count+size > SCREEN_LETTERS):
                screens.append((current, False))
                current, count = [], 0
            while len(lines) > SCREEN_LINES:
                screens.append((lines[:SCREEN_LINES-1], False))
                lines = lines[SCREEN_LINES-1:]
            current, count = current + lines, count + size
        screens.append((current, ends_paragraph))
    return screens


@lru_cache(maxsize=4096)
def font_for(ch, name):
    for candidate in (name, FALLBACK_FONT):
        if skia.Font(face(candidate), 10).textToGlyphs(ch)[0]:
            return candidate
    raise ValueError("Unsupported glyph")


def sized_font(name, size):
    font = skia.Font(face(name), size)
    font.setSubpixel(True)
    font.setHinting(skia.FontHinting.kNone)
    return font


@dataclass
class Glyph:
    char: str
    position: int
    font: skia.Font
    x: float
    y: float
    width: float
    when: float
    box: "Box | None" = None


@dataclass
class Box:
    mark: str
    left: float
    right: float
    y: float
    when: float


@dataclass
class Screen:
    start: float
    punch: bool
    size: float
    glyphs: list[Glyph]
    boxes: list[Box]


def layout(lines, punch, start, spans, name):
    """Position a screen; a marked word appears whole when its first syllable is spoken."""
    chars = [c for line in lines for c in line]
    inside = [s for s in spans if chars[0][2] <= s[0] <= chars[-1][2]]
    if len(inside) > SCREEN_MARKS:
        inside = [*inside[:SCREEN_MARKS-1], inside[-1]]
    measured = [[(ch, when, position, font_for(ch, name)) for ch, when, position in line] for line in lines]
    measured = [[(*c, sized_font(c[3], 100).measureText(c[0])) for c in line] for line in measured]
    widest = max(sum(c[4] for c in line) for line in measured)
    size = min(150 if punch else 132, 940*100/max(1, widest))
    top = 920 - size*1.6*(len(lines)-1)/2
    glyphs, boxes = [], []
    for row, line in enumerate(measured):
        x = (WIDTH - sum(c[4] for c in line)*size/100)/2
        for ch, when, position, font, width in line:
            glyphs.append(Glyph(ch, position, sized_font(font, size), x, top + row*size*1.6, width*size/100, when))
            x += width*size/100
        for a, b, mark in inside:
            part = [g for g in glyphs[-len(line):] if a <= g.position < b]
            if part:
                when = next(c[1] for c in chars if c[2] >= a)
                box = Box(mark, part[0].x, part[-1].x + part[-1].width, part[0].y, when)
                boxes.append(box)
                for glyph in part:
                    glyph.box, glyph.when = box, when
    return Screen(start, punch, size, glyphs, boxes)


class Scene:
    def __init__(self, plan: Plan, script, words, duration, style, title=""):
        self.title = title
        self.duration = duration
        self.style = style
        self.theme = THEMES[style]
        spans = plan.spans(script)
        pages = paginate(script, words, timeline(script, words, duration), spans)
        self.nodes = []
        for number, (lines, ends_paragraph) in enumerate(pages):
            start = max(0, lines[0][0][1] - .12) if number else 0
            self.nodes.append(layout(lines, ends_paragraph or number == len(pages)-1, start, spans,
                                     self.theme[6]))
        self.starts = [screen.start for screen in self.nodes]
        marked = dict.fromkeys(script[a:b] for a, b, _ in spans)
        self.words = [word for word in marked if word not in title][:3]
        self.pixels = np.empty((HEIGHT, WIDTH, 4), np.uint8)
        self.surface = skia.Surface(self.pixels, skia.ColorType.kBGRA_8888_ColorType)

    def background(self):
        c = self.surface.getCanvas()
        bg, grid = self.theme[:2]
        c.clear(0xff000000 | bg)
        for pos in range(18, HEIGHT, 36):
            if self.style == "paper":
                c.drawPoints(skia.Canvas.kPoints_PointMode,
                             [skia.Point(x, pos) for x in range(18, WIDTH, 36)], paint(grid, 2.4))
            else:
                c.drawLine(0, pos, WIDTH, pos, paint(grid, 1.2))
                if self.style == "chalk" and pos < WIDTH:
                    c.drawLine(pos, 0, pos, HEIGHT, paint(grid, 1.2))
        return c

    def cover(self):
        c = self.background()
        _, _, black, blue, red, yellow, caption_font, small_font = self.theme
        lines = title_lines(self.title)
        size = 200 if len(lines) == 1 else 170
        top = 880 - (len(lines)-1) * size * .62
        for i, line in enumerate(lines):
            y = top + i * size * 1.24
            last = i == len(lines)-1
            if last:
                half = min(460, size * len(line) / 2)
                curve(c, [(WIDTH/2-half, y+size*.3), (WIDTH/2, y+size*.25, WIDTH/2+half, y+size*.2)],
                      yellow, size*.42, 1, .92)
            text(c, line, caption_font, size, WIDTH/2, y, blue if last else black, 920, True, size*.012)
        star(c, 150, top - size, 34, blue)
        star(c, 930, top - size*1.3, 40, yellow)
        star(c, 960, top - size*.9, 18, red)
        if self.words:
            text(c, "  ·  ".join(self.words), small_font, 64, WIDTH/2,
                 top + len(lines) * size * 1.24 + 120, red, 900)
        return self.pixels

    def save_cover(self, path):
        self.cover()
        self.surface.makeImageSnapshot().save(str(path), skia.kPNG)

    def frame(self, t):
        c = self.background()
        _, _, black, blue, red, yellow, _, small_font = self.theme
        if self.title:
            width = text(c, self.title, small_font, 46, WIDTH/2, 180, black, 900, alpha=.6)
            curve(c, [(WIDTH/2-width/2, 222), (WIDTH/2, 214, WIDTH/2+width/2, 219)], red, 5)
        screen = self.nodes[max(0, bisect_right(self.starts, t)-1)]
        enter = ease((t-screen.start)/.25) if screen.start else 1
        size = screen.size
        c.save()
        c.translate(0, 36*(1-enter))

        for box in screen.boxes:
            if box.mark == "highlight":
                curve(c, [(box.left-6, box.y-size*.14),
                          ((box.left+box.right)/2, box.y-size*.2, box.right+6, box.y-size*.16)],
                      yellow, size*.46, ease((t-box.when)/.3), .9)

        for glyph in screen.glyphs:
            box = glyph.box
            alpha = (.16 + .84*ease((t-glyph.when+.08)/.16)) * enter
            color = blue if box and t >= box.when-.04 else black
            c.save()
            if box:
                # The whole keyword gives one small bounce as it lands.
                scale = 1 + .08*math.sin(math.pi*min(1, max(0, (t-box.when+.08)/.32)))
                cx, cy = (box.left+box.right)/2, box.y - size*.36
                c.translate(cx, cy)
                c.scale(scale, scale)
                c.translate(-cx, -cy)
            c.drawString(glyph.char, glyph.x, glyph.y, glyph.font, paint(color, alpha=alpha))
            c.drawString(glyph.char, glyph.x, glyph.y, glyph.font, paint(color, size*.012, alpha))
            c.restore()

        for box in screen.boxes:
            progress = ease((t-box.when)/.3)
            if box.mark != "highlight" and progress > 0:
                c.save()
                c.translate((box.left+box.right)/2, box.y - size*.36)
                annotation(c, box.mark, box.right-box.left, size*.96, red, progress)
                c.restore()

        final = screen.glyphs[-1]
        grow = ease((t-final.when-.1)/.35) if screen.punch else 0
        if grow:
            star(c, 120, screen.glyphs[0].y - size*1.2, 34*grow, blue)
            star(c, 955, final.y + size*.55, 42*grow, yellow)
            star(c, 1000, final.y + size*.1, 20*grow, red)
        c.restore()
        c.drawRect(skia.Rect.MakeXYWH(90, 1760, 900, 6), paint(black, alpha=.15))
        c.drawRect(skia.Rect.MakeXYWH(90, 1760, 900*min(1, t/self.duration), 6), paint(blue))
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
    audio = folder / "voice.mp3"
    if story["style"] == "theater":
        import theater
        scene = theater.Stage(theater.Play.model_validate(story["plan"]), story["words"], duration,
                              story.get("title", ""))
        theater.soundtrack(audio, *scene.sounds(), folder / "mix.wav")
        audio = folder / "mix.wav"
    else:
        # Works made before the big-caption styles keep the script inside their keyword shots.
        script = story.get("script") or "".join(shot["segment"] for shot in story["plan"]["shots"])
        scene = Scene(Plan.model_validate(story["plan"]), script, story["words"], duration, story["style"],
                      story.get("title", ""))
    render(scene, audio, folder / "replay.mp4", duration, lambda p: None)
