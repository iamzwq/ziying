"""Rebuild the studio's hand-directed sample with real Edge narration."""
import json
from pathlib import Path

import skia

from director import Mark, Plan, Script
from ink import annotation, curve, paint, rays, star, text
from render import Scene, THEMES, render
from speech import speak
import theater

TITLE = "从闲人免进到匹夫有责"
TEXT = ("圆明园还在的时候，普通人连进去看一眼，都可能被脊杖、流放。那时候，园子是皇家的，风景是皇家的，"
        "连欣赏风景的资格，都不是普通人的。\n\n可等到英法联军一把火烧掉圆明园，口号变了。\n\n"
        "从前是闲人免进，如今是国耻，匹夫有责。\n\n守着的时候，百姓没有份；丢掉的时候，百姓有责任。"
        "享受荣华富贵的是少数人，承担失去之痛的却是所有人。\n\n平时把百姓挡在门外，出事了却把百姓推到责任面前。"
        "园子完好无损的时候，普通人不配靠近；园子化为灰烬的时候，普通人却必须为它感到耻辱。\n\n"
        "权利不属于百姓，责任却要百姓一起扛。")
SAMPLE = Plan(marks=[Mark(text=word, mark=mark) for word, mark in (
    ("看一眼", "underline"), ("流放", "highlight"), ("皇家", "circle"), ("资格", "underline"),
    ("一把火", "highlight"), ("口号变了", "underline"), ("闲人免进", "underline"), ("匹夫有责", "double"),
    ("没有份", "underline"), ("有责任", "highlight"), ("少数人", "underline"), ("所有人", "highlight"),
    ("挡在门外", "underline"), ("责任面前", "highlight"), ("不配靠近", "wave"), ("化为灰烬", "underline"),
    ("感到耻辱", "double"), ("权利", "circle"), ("一起扛", "double"))])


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


def theater_sample(folder):
    """A short hand-staged excerpt for the cartoon theater preview."""
    def scene(segment, set_, weather, cues, moods=("calm", "calm"), shot="medium"):
        return {"segment": segment, "set": set_, "weather": weather, "shot": shot, "cues": cues,
                "cast": [{"who": "hero", "mood": moods[0]}, {"who": "other", "mood": moods[1]}]}

    play = theater.Play(looks={"hero": "youth_m", "other": "buddy"}, beats=[
        scene("越老实的人，往往越容易被欺负。", "street", "dusk",
              [{"at": "欺负", "who": "other", "do": "take", "item": "bread"}], ("calm", "smug")),
        scene("你让一步，别人就想再进一步；", "office", "day",
              [{"at": "让一步", "who": "hero", "do": "step_back"},
               {"at": "进一步", "who": "other", "do": "step_forward"}], ("worried", "smug")),
        scene("你忍一次，别人就觉得你好拿捏。\n", "office", "day",
              [{"at": "好拿捏", "who": "other", "do": "pile"}], ("worried", "smug")),
        scene("别人不是不知道你有底线，", "spotlight", "night",
              [{"at": "底线", "who": "hero", "do": "think"}], ("worried", "smug")),
        scene("而是在赌你不敢翻脸。", "spotlight", "night",
              [{"at": "翻脸", "who": "hero", "do": "refuse"}], ("firm", "smug")),
    ])
    cache = Path("outputs") / "sample-theater"
    cache.mkdir(exist_ok=True, parents=True)
    audio, timing = cache / "speech.mp3", cache / "timing.json"
    if not timing.exists():
        words, duration = speak(Script(text="".join(b.segment for b in play.beats), ai=False), audio)
        timing.write_text(json.dumps([words, duration]))
    words, duration = json.loads(timing.read_text())
    stage = theater.Stage(play, words, duration, "老实人，就好欺负吗？")
    theater.soundtrack(audio, *stage.sounds(), cache / "mix.wav")
    stage.frame(stage.starts[1] - .2)
    poster = stage.surface.makeImageSnapshot()
    poster.save(str(folder / "theater.png"), skia.kPNG)
    tile = skia.Surface(540, 360)
    tile.getCanvas().drawImageRect(poster, skia.Rect.MakeXYWH(0, 520, 1080, 720), skia.Rect.MakeWH(540, 360),
                                   skia.SamplingOptions(skia.CubicResampler.Mitchell()))
    tile.makeImageSnapshot().save(str(folder / "theater-tile.png"), skia.kPNG)
    render(stage, cache / "mix.wav", folder / "theater.mp4", duration, lambda p: None)


if __name__ == "__main__":
    folder = Path("web")
    folder.mkdir(exist_ok=True)
    theater_sample(folder)
    cache = Path("outputs") / "sample"
    cache.mkdir(exist_ok=True, parents=True)
    script = Script(text=TEXT, ai=False)
    audio = cache / "speech.mp3"
    timing = cache / "timing.json"
    if not timing.exists():
        words, duration = speak(script, audio)
        timing.write_text(json.dumps([words, duration]))
    words, duration = json.loads(timing.read_text())
    for style in ("chalk", "print", "paper"):
        thumbnail(style, folder / f"{style}-tile.png")
        scene = Scene(SAMPLE, script.text, words, duration, style, TITLE)
        scene.frame(scene.starts[1] - .2)
        scene.surface.makeImageSnapshot().save(str(folder / f"{style}.png"), skia.kPNG)
        render(scene, audio, folder / f"{style}.mp4", duration, lambda p: None)
    for name in ("Xiaoxiao", "Yunxi", "Xiaoyi", "Yunjian"):
        if not (folder / f"{name}.mp3").exists():
            speak(Script(text="你好，听听我的声音，让文字动起来。", voice=name), folder / f"{name}.mp3")
