"""Turn a storyboard plus narration timestamps into frames. Every frame depends only on t."""
from bisect import bisect_right
from dataclasses import dataclass, field
from math import pi, sin

import numpy as np
import skia

from ink import CLOSERS, OPENERS, SANS, face, paint
from render import title_lines
from speech import letters, timeline

from . import props
from .brush import INK, WHITE, Brush, mix, ramp
from .cast import LOOKS, State, hand, person
from .sets import FLOOR, draw_back, draw_front

WIDTH, HEIGHT = 1080, 1920
SPOTS = {1: [270], 2: [150, 392], 3: [118, 272, 426]}
SIZES = {1: 1.18, 2: 1.08, 3: .9}
ORDER = ("hero", "third", "other")
DEFAULT_LOOKS = {"hero": "youth_m", "other": "buddy", "third": "tough"}
# action: (pose, resulting mood)
ACTIONS = {
    "step_back": ("rest", "worried"), "step_forward": ("hip", "smug"), "give": ("give", ""),
    "take": ("reach", "smug"), "pile": ("give", "smug"), "refuse": ("stop", "firm"),
    "bow": ("bow", "worried"), "think": ("chin", "worried"), "despair": ("face", "sad"),
    "point": ("reach", "angry"), "cheer": ("cheer", "happy"), "react": ("", ""),
    "enter": ("", ""), "leave": ("", ""),
}
TRANSFERS = {"give": "gift", "take": "bread", "pile": "files"}


@dataclass
class Person:
    who: str
    look: str
    x: float
    mood: str = "calm"
    pose: str = "rest"
    hold: str = "none"
    stack: int = 0
    dx: float = 0
    step: float = 0
    lean: float = 0
    drop: float = 0
    since: float = 0
    visible: bool = True


@dataclass
class Scene:
    set: str
    weather: str
    beats: list = field(default_factory=list)
    order: list = field(default_factory=list)
    events: list = field(default_factory=list)


class Stage:
    def __init__(self, play, words, duration, title=""):
        self.play = play
        self.title = title
        self.duration = duration
        text = "".join(beat.segment for beat in play.beats)
        times = timeline(text, words, duration)
        self.starts, cue_times = [], []
        index = 0
        for beat in play.beats:
            start = float(times[min(index, len(times)-1)]) - .1 if self.starts else 0
            self.starts.append(max(start, self.starts[-1] + .05) if self.starts else 0)
            found = []
            for cue in beat.cues:
                at = beat.segment.find(cue.at) if cue.at else 0
                offset = len(letters(beat.segment[:max(at, 0)]))
                found.append(float(times[min(index+offset, len(times)-1)]) - .08)
            cue_times.append(found)
            index += len(letters(beat.segment))
        self.pages = self.caption_pages(text, times, words)
        self.page_starts = [page[0] for page in self.pages]
        self.scenes, self.scene_of = [], []
        for beat in play.beats:
            last = self.scenes[-1] if self.scenes else None
            if (not last or (last.set, last.weather) != (beat.set, beat.weather)
                    or not {a.who for a in beat.cast} & set(last.order)):
                self.scenes.append(Scene(beat.set, beat.weather))
            scene = self.scenes[-1]
            scene.beats.append(len(self.scene_of))
            scene.order = [w for w in ORDER if w in scene.order or any(a.who == w for a in beat.cast)]
            self.scene_of.append(scene)
        for scene in self.scenes:
            self.schedule(scene, cue_times)
        self.nodes = play.beats
        rows = np.linspace(0, 1, 540)
        self.shade_alpha = np.interp(rows, [0, .42, 1], [0, 216, 255]).astype(np.uint16)[:, None, None]
        colors = np.stack([np.interp(rows, [0, .42, 1], channel)  # BGR
                           for channel in ([0x31, 0x33, 0x2F], [0x16, 0x19, 0x16], [0x10, 0x12, 0x10])], axis=1)
        self.shade_color = colors[:, None, :].astype(np.uint16) * self.shade_alpha
        self.pixels = np.empty((HEIGHT, WIDTH, 4), np.uint8)
        self.surface = skia.Surface(self.pixels, skia.ColorType.kBGRA_8888_ColorType)

    @staticmethod
    def caption_pages(text, times, words):
        """One clause per page; long clauses wrap at a spoken word boundary."""
        breaks, total = set(), 0
        for word, *_ in words:
            total += len(letters(word))
            breaks.add(total)
        clauses, row, index = [], [], 0
        for ch in text:
            if letters(ch):
                row.append((ch, float(times[index]), index))
                index += 1
            elif ch in "，。？！；：,.?!;:\n":
                if len(row) >= 4 or ch in "。？！?!\n":
                    clauses.append(row)
                    row = []
            elif ch.strip() and (row or ch in OPENERS):
                row.append((ch, row[-1][1] if row else float(times[min(index, len(times)-1)]), index))
        clauses.append(row)
        pages = []

        def wrap(chars, limit):
            if len(chars) <= limit:
                return [chars]
            middle = len(chars)/2
            cuts = [i for i in range(1, len(chars))
                    if chars[i][2] in breaks and chars[i][0] not in CLOSERS
                    and chars[i-1][0] not in OPENERS] or [int(middle)]
            cut = min(cuts, key=lambda i: abs(i-middle))
            return wrap(chars[:cut], limit) + wrap(chars[cut:], limit)

        for clause in filter(None, clauses):
            rows = wrap(clause, 11)
            for i in range(0, len(rows), 2):
                pages.append((rows[i][0][1], [[(c, when) for c, when, _ in r] for r in rows[i:i+2]]))
        return pages

    def target(self, scene, who):
        others = [w for w in scene.order if w != who]
        preferred = "other" if who == "hero" else "hero"
        return preferred if preferred in others else (others[0] if others else who)

    def schedule(self, scene, cue_times):
        holding = {}
        for position, i in enumerate(scene.beats):
            beat, start = self.play.beats[i], self.starts[i]
            scene.events.append((start, "beat", beat))
            for actor in beat.cast:
                if actor.who not in holding:
                    holding[actor.who] = actor.hold
                    if actor.hold != "none":
                        scene.events.append((start, "hold", (actor.who, actor.hold)))
                    if position:
                        scene.events.append((start, "enter", actor.who))
            for cue, when in zip(beat.cues, cue_times[i]):
                when = max(when, start + .02)
                who, other = cue.who, self.target(scene, cue.who)
                item = cue.item
                if cue.do in TRANSFERS:
                    source, sink = (other, who) if cue.do == "take" else (who, other)
                    if item == "none" or cue.do == "pile":
                        held = holding.get(source, "none")
                        item = "files" if cue.do == "pile" else held if held != "none" else TRANSFERS[cue.do]
                    # The prop must be visible in hand before it changes owner.
                    if holding.get(source) != item:
                        scene.events.append((start, "hold", (source, item)))
                    holding[source] = "none"
                    if cue.do != "pile":
                        holding[sink] = item
                scene.events.append((when, "cue", (cue, other, item)))
        scene.events.sort(key=lambda e: e[0])

    def snapshot(self, scene, t):
        """Replay scene events up to t."""
        spots = SPOTS[len(scene.order)]
        looks = {**DEFAULT_LOOKS, **self.play.looks}
        people = {w: Person(w, looks.get(w, "buddy"), x) for w, x in zip(scene.order, spots)}
        flights = []
        for when, kind, data in scene.events:
            if when > t:
                break
            if kind == "beat":
                for actor in data.cast:
                    p = people[actor.who]
                    p.mood, p.pose, p.lean, p.drop, p.since = actor.mood, "rest", 0, 0, when
            elif kind == "hold":
                who, item = data
                if item == "files":
                    people[who].stack = max(people[who].stack, 2)
                else:
                    people[who].hold = item
            elif kind == "enter":
                p = people[data]
                q = ramp(t, when, when+.9)
                off = -130 if p.x < 270 else 670
                p.dx = (off-p.x) * (1-q)
                p.step = sin((t-when)*11)*.8 if q < 1 else 0
                p.visible = True
            else:
                self.apply(people, flights, t, when, *data)
        return people, flights

    def apply(self, people, flights, t, when, cue, other, item):
        p, target = people[cue.who], people[other]
        q = ramp(t, when, when+.7)
        pose, mood = ACTIONS[cue.do]
        p.since = when
        if pose:
            p.pose = pose
        if cue.mood or mood:
            p.mood = cue.mood or mood
        away = 1 if p.x >= target.x else -1
        if p is target:
            away = -1 if p.x < 270 else 1
        if cue.do in ("step_back", "step_forward"):
            amount = 48 if cue.do == "step_back" else -52
            # Keep repeated steps inside the frame.
            p.dx = max(90-p.x, min(450-p.x, max(-60, min(60, p.dx + away*amount*q))))
            p.step = sin(q*pi*2)*.85 if q < 1 else 0
        elif cue.do == "bow":
            p.lean, p.drop = 20*q, 12*q
        elif cue.do == "despair":
            p.drop = 14*q
        elif cue.do == "cheer":
            p.drop = -26*sin(q*pi)
        elif cue.do == "react":
            p.drop = -12*sin(q*pi)
        elif cue.do == "refuse" and target is not p:
            target.mood, target.pose = "shock", "rest"
            target.dx += -away*22*q
        elif cue.do == "leave":
            off = -140 if p.x < 270 else 680
            p.dx = (off-p.x) * ramp(t, when, when+1.3)
            p.step = sin((t-when)*11)*.8 if t < when+1.3 else 0
            p.visible = t < when+1.3
        if cue.do in TRANSFERS and target is not p:
            source, sink = (target, p) if cue.do == "take" else (p, target)
            if item == "files":
                source.stack = 0
                if q >= 1:
                    sink.stack = min(7, sink.stack + 3)
            else:
                source.hold = "none"
                if q >= 1:
                    sink.hold = item
            if q < 1:
                flights.append((item, source, sink, q))
            elif cue.do == "pile":
                sink.mood, sink.drop = "worried", 8
            elif cue.do == "take":
                target.mood = "shock"

    def place(self, scene, p):
        """Scene position, facing and scale of a person."""
        look = LOOKS[p.look]
        x = max(-150, min(690, p.x + p.dx))
        flip = -1 if p.x > 272 else 1
        size = SIZES[len(scene.order)] * look.scale * (1.12 if scene.set == "night" else 1)
        y = FLOOR + (46 if scene.set == "night" else 0)  # seated behind the desk
        return x, y, flip, size

    def state(self, p, t):
        pose = p.pose
        if pose == "rest" and (p.hold != "none" or p.stack):
            pose = "hold"
        if p.stack and pose in ("chin", "face", "hip"):
            pose = "hold"
        lean = p.lean + (p.step*3 if p.step else 0)
        tilt = sin(t*1.6 + len(p.who))*1.6 + (6 if p.mood in ("sad", "tired") else 0)
        gaze = .7 if p.pose not in ("chin", "face") else -.3
        return State(p.mood, pose, p.step, lean, tilt, p.drop, gaze)

    def hand_point(self, scene, p, t):
        x, y, flip, size = self.place(scene, p)
        hx, hy = hand(self.state(p, t))
        return x + flip*hx*size, y + hy*size

    def close_up(self, index):
        """A close-up isolates one person, so it only fits beats without an exchange."""
        beat = self.play.beats[index]
        return (beat.shot == "close" and beat.focus in self.scene_of[index].order
                and all(c.who == beat.focus and c.do not in TRANSFERS for c in beat.cues))

    def framing(self, index, t):
        beat, scene = self.play.beats[index], self.scene_of[index]
        people, _ = self.snapshot(scene, max(t, self.starts[index]))
        end = self.starts[index+1] if index+1 < len(self.starts) else self.duration
        push = 1 + .045*ramp(t, self.starts[index], end)
        if self.close_up(index):
            x, y, _, size = self.place(scene, people[beat.focus])
            z, cx, cy = 1.7, x, y - 215*size + 55
        else:
            xs = [self.place(scene, p)[0] for p in people.values() if p.visible]
            cx = sum(xs)/len(xs) if xs else 270
            z, cx, cy = (1.0, 270, 480) if beat.shot == "wide" or len(xs) > 2 else (1.12, mix(270, cx, .7), 505)
            if xs:  # never zoom so far that someone is cut off
                z = max(1.0, min(z, 270/(max(abs(x-cx) for x in xs) + 92)/push))
        return cx, cy, z*push

    def camera(self, index, t):
        cx, cy, z = self.framing(index, t)
        if (index and self.scene_of[index-1] is self.scene_of[index]
                and self.close_up(index-1) == self.close_up(index)):
            q = ramp(t, self.starts[index], self.starts[index]+.45)
            if q < 1:
                u, v, w = self.framing(index-1, t)
                cx, cy, z = mix(u, cx, q), mix(v, cy, q), mix(w, z, q)
        cx = max(270/z-15, min(555-270/z, cx))
        cy = max(480/z, min(960-480/z, cy))
        return cx, cy, z

    def draw_world(self, b, index, t):
        beat, scene = self.play.beats[index], self.scene_of[index]
        people, flights = self.snapshot(scene, t)
        ordered = sorted((p for p in people.values() if p.visible), key=lambda p: p.who == "hero")
        if self.close_up(index):
            ordered = [p for p in ordered if p.who == beat.focus]
        shelters = []
        for p in ordered:
            x, y, flip, size = self.place(scene, p)
            b.oval(x, y+3, 82*size, 10*size, 0x10162B, alpha=.4)
            if p.hold == "umbrella":
                hx, hy = self.hand_point(scene, p, t)
                shelters.append((hx, hy - 285*size))

            def carry(brush, hx, hy, p=p, flip=flip):
                if p.stack:
                    with brush.at(hx-16, hy+4):
                        props.files(brush, t, p.stack)
                    brush.dot(hx+22, hy, 14, LOOKS[p.look].skin, INK, 3)
                elif p.hold != "none":
                    with brush.at(hx, hy, 1, 0, flip):
                        props.ITEMS[p.hold](brush, t)
                    brush.dot(hx, hy, 12, LOOKS[p.look].skin, INK, 3)

            with b.at(x, y, size, 0, flip):
                person(b, t, LOOKS[p.look], self.state(p, t), len(p.who)*.37, carry)
        draw_front(b, scene.set, scene.weather, t)
        for item, source, sink, q in flights:
            x, y = self.hand_point(scene, source, t)
            u, v = self.hand_point(scene, sink, t)
            fx, fy = mix(x, u, q), mix(y, v, q) - 110*sin(pi*q)
            if item == "files":
                with b.at(fx, fy, 1, q*14-7):
                    props.files(b, t, 3)
            else:
                props.item(b, item, t, fx, fy, 1.1)
        for p in ordered:
            self.mood_marks(b, scene, p, t)
            if p.mood == "happy" and p.pose == "cheer":
                props.confetti(b, t, p.since)
        if scene.weather == "rain" and scene.set in ("street", "park"):
            props.rain(b, t, shelters)
        if beat.thought != "none" and "hero" in people:
            x, y, flip, size = self.place(scene, people["hero"])
            grow = ramp(t, self.starts[index]+.1, self.starts[index]+.45)
            if grow and self.close_up(index):
                props.thought(b, t, beat.thought, x + 88*flip, y - 318*size, grow*.55)
            elif grow:
                bx = max(120, min(420, x + 80*flip))
                props.thought(b, t, beat.thought, bx, y - 320*size - 110, grow*.92)

    def mood_marks(self, b, scene, p, t):
        x, y, flip, size = self.place(scene, p)
        top = y - 290*size + p.drop
        pop = ramp(t, p.since, p.since+.3)
        if not pop:
            return
        if p.mood in ("sad", "tired", "worried"):
            v = (t*.9 + len(p.who)*.3) % 1
            drop_y = top + 26 + v*34
            with b.at(x - flip*74*size, drop_y, pop*.9, -14*flip):
                b.shape(0x75DEEA, [(0, -18), (4, -11, 12, -4, 9, 3), (7, 14, -8, 13, -9, 3),
                                   (-12, -4, -4, -12, 0, -18)], INK, 2)
        elif p.mood == "shock":
            props.stress(b, x - flip*56*size, top, -28*flip, pop*1.2)
        elif p.mood == "angry":
            props.anger(b, x + flip*58*size, top+6, pop*(1.2+.12*sin(t*9)))
        elif p.mood == "happy":
            for dx, dy in ((-86, 14), (88, -6)):
                props.sparkle(b, x+dx*size, top+dy, 13*pop+2*sin(t*7+dx), 0xFFE27A)

    def captions(self, b, t):
        # Fade the lower third to the caption colour; blending in numpy is far cheaper than in Skia.
        band = self.pixels[HEIGHT-len(self.shade_alpha):, :, :3]
        band[:] = (band.astype(np.uint16)*(255-self.shade_alpha) + self.shade_color) // 255
        if not self.pages:
            return
        rows = self.pages[max(0, bisect_right(self.page_starts, t+.05)-1)][1]
        if not rows:
            return
        longest = max(len(row) for row in rows)
        font = skia.Font(face(SANS), min(40, 480/max(1, longest)))
        font.setSubpixel(True)
        for j, row in enumerate(rows):
            line = "".join(ch for ch, _ in row)
            x = (540 - font.measureText(line))/2
            y = 838 + (j - (len(rows)-1)/2)*56
            b.c.drawString(line, x, y+2, font, paint(0x101328, 4))
            for ch, when in row:
                lit = ramp(t, when-.04, when+.08)
                b.c.drawString(ch, x, y, font, paint(WHITE))
                if lit:
                    b.c.drawString(ch, x, y, font, paint(0xFFCE55, 0, lit))
                x += font.measureText(ch)

    def paint_frame(self, t, captions=True):
        c = self.surface.getCanvas()
        b = Brush(c)
        index = max(0, bisect_right(self.starts, t)-1)
        cx, cy, z = self.camera(index, t)
        scene = self.scene_of[index]
        draw_back(self.pixels, scene.set, scene.weather, cx, cy, z)
        with b.at(0, 0, 2):
            with b.at(270, 480, z):
                c.translate(-cx, -cy)
                self.draw_world(b, index, t)
            if scene is not self.scenes[0]:
                fade = 1 - ramp(t, self.starts[scene.beats[0]], self.starts[scene.beats[0]]+.22)
                if fade > 0:
                    b.rect(0, 0, 540, 960, 0x10162F, alpha=fade)
            if captions:
                self.captions(b, t)

    def frame(self, t):
        self.paint_frame(t)
        return self.pixels

    def cover(self):
        end = self.starts[1] if len(self.starts) > 1 else self.duration
        self.paint_frame(max(0, end - .05), captions=False)
        b = Brush(self.surface.getCanvas())
        with b.at(0, 0, 2):
            b.gradient(0, 0, 540, 360, [0xF2131631, 0xD9131631, 0x00131631], [0, .68, 1])
            lines = title_lines(self.title or "动画口播")
            size = 88 if len(lines) < 3 else 70
            for i, line in enumerate(lines):
                last = i == len(lines)-1
                b.text(line, 270, 100 + i*size*1.16, size, 0xFFCC49 if last else WHITE, 480, stroke=1.8)
        return self.pixels

    def save_cover(self, path):
        self.cover()
        self.surface.makeImageSnapshot().save(str(path), skia.kPNG)

    def sounds(self):
        """(time, kind) cues for the soundtrack and the spans that need rain ambience."""
        events, rain = [], []
        for number, scene in enumerate(self.scenes):
            start = self.starts[scene.beats[0]]
            after = self.scenes[number+1].beats[0] if number+1 < len(self.scenes) else None
            if scene.weather == "rain":
                rain.append((start, self.starts[after] if after is not None else self.duration))
            for when, kind, data in scene.events:
                if kind == "cue":
                    events.append((when, data[0].do))
        events.extend((self.starts[i]+.15, "thought") for i, beat in enumerate(self.play.beats)
                      if beat.thought != "none")
        return sorted(events), rain
