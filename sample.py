"""Rebuild the studio's hand-directed sample with real Edge narration."""
import json
from pathlib import Path

import skia

from director import Plan, Script, Shot
from ink import annotation, curve, paint, rays, star, text
from render import Scene, THEMES, render
from speech import align, speak

SAMPLE = Plan(shots=[
    Shot(segment="停止精神内耗，从行动开始。", focus="精神内耗", relation="start",
         direction="down", mark="double", icon="plane", camera="push", weight=3, hold=.55),
    Shot(segment="很多时候，困住我们的，", focus="困住我们的", relation="step",
         direction="fall", mark="wave", icon="knot", camera="glide", weight=2, hold=.3),
    Shot(segment="不是问题有多难，", focus="问题", relation="parallel",
         direction="right", mark="circle", icon="mountain", camera="pull", weight=2, hold=.3),
    Shot(segment="而是想得太多，", focus="想得太多", relation="turn",
         direction="down", mark="underline", icon="idea", camera="push", weight=3, hold=.42),
    Shot(segment="做得太少。", focus="做得太少", relation="parallel",
         direction="left", mark="highlight", icon="target", camera="hold", weight=2, hold=.5),
    Shot(segment="所以，先迈出第一步。", focus="第一步", relation="cause",
         direction="fall", mark="arrow", icon="sprout", camera="glide", weight=2, hold=.4),
    Shot(segment="行动，才是最好的答案。", focus="行动", relation="end",
         direction="down", mark="circle", icon="plane", camera="push", weight=3, hold=.7),
])

def thumbnail(style, path):
    surface = skia.Surface(540, 360)
    c = surface.getCanvas()
    bg, grid, ink, blue, red, yellow, title, _ = THEMES[style]
    c.clear(0xff000000 | bg)
    for p in range(0, 550, 30):
        if style == "paper":
            for q in range(0, 360, 30):
                c.drawCircle(p, q, 2, paint(grid))
        else:
            c.drawLine(0, p, 540, p, paint(grid, 1.6))
            if style == "chalk":
                c.drawLine(p, 0, p, 360, paint(grid, 1.6))
    c.translate(270, 180)
    if style == "print":
        text(c, "观点", title, 122, 0, 0, blue, 310, True, 1.3)
        curve(c, [(-162, 78), (162, 78)], ink, 6)
        curve(c, [(-162, -78), (162, -78)], ink, 3)
    elif style == "chalk":
        c.rotate(-5)
        text(c, "思考", title, 108, 0, 0, blue, 260, True, 1.4)
        annotation(c, "circle", 292, 120, ink, 1)
        star(c, -185, -55, 25, blue)
        star(c, 190, 46, 30, red)
    else:
        c.rotate(-5)
        curve(c, [(-126, 33), (0, 20, 121, 25)], yellow, 54)
        text(c, "灵感", title, 134, 0, 0, blue, 275, True, 2)
        annotation(c, "double", 245, 105, red, 1)
        star(c, -169, -47, 34, blue)
        rays(c, 133, -35, red, 1)
    surface.makeImageSnapshot().save(str(path), skia.kPNG)


if __name__ == "__main__":
    folder = Path("web")
    folder.mkdir(exist_ok=True)
    cache = Path("outputs") / "sample"
    cache.mkdir(exist_ok=True, parents=True)
    script = Script(text="".join(s.segment for s in SAMPLE.shots), ai=False)
    audio = cache / "speech.mp3"
    timing = cache / "timing.json"
    if not timing.exists():
        words, duration = speak(script, audio)
        timing.write_text(json.dumps([words, duration]))
    words, duration = json.loads(timing.read_text())
    cues = align(SAMPLE, words, duration)
    print(cues, duration)
    for style in ("chalk", "print", "paper"):
        thumbnail(style, folder / f"{style}-tile.png")
        scene = Scene(SAMPLE, cues, duration, style)
        scene.frame(1.48)
        scene.surface.makeImageSnapshot().save(str(folder / f"{style}.png"), skia.kPNG)
        render(scene, audio, folder / f"{style}.mp4", duration, lambda p: None)
    for name in ("Xiaoxiao", "Yunxi", "Xiaoyi", "Yunjian"):
        speak(Script(text="你好，听听我的声音，让文字动起来。", voice=name), folder / f"{name}.mp3")
