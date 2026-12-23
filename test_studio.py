import base64
import json
import os
import re
import subprocess
import tempfile
import time
import unittest
from contextlib import nullcontext
from json import dumps
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

import app
import theater
from director import Plan, ProductionError, Script, Settings, direct, headline, rehearsal
from ink import face
from render import FPS, Scene, render
from speech import speak

TEXT = ("停止精神内耗，从行动开始。很多时候，困住我们的，不是问题有多难，而是想得太多，做得太少。\n"
        "所以，先迈出第一步。行动，才是最好的答案。")


def plan_of(*words, mark="underline"):
    return Plan(marks=[{"text": word, "mark": mark} for word in words])


def spoken(text):
    """One narrated character every quarter second."""
    return [(c, .25*i + .1, .2) for i, c in enumerate(re.findall(r"\w", text))]


def spoken_times(text):
    return [start for _, start, _ in spoken(text)]


def shown(screen):
    return "".join(glyph.char for glyph in screen.glyphs)


class CaptionTests(unittest.TestCase):
    def test_markdown_is_removed_but_punctuation_and_plain_symbols_stay(self):
        source = ("# 第一章\n> - **重点**和*斜体*、`代码`\n---\n1. 看[《道德经》](https://example.com/a_(b))\n"
                  "![图](a.png)#话题 3*4*5 snake_case_name")
        self.assertEqual(Script(text=source).text,
                         "第一章\n重点和斜体、代码\n\n1、看《道德经》\n#话题 3*4*5 snake_case_name")
        with self.assertRaises(ValueError):
            Script(text="---\n**。**")

    def test_wrapped_captions_keep_brackets_with_their_words(self):
        text = "《老子》说在《道德经》的开篇。"
        words = [(word, i, 1) for i, word in enumerate(["老子", "说", "在", "道德经", "的", "开篇"])]
        scene = Scene(Plan(), text, words, 6, "paper")
        lines = {}
        for glyph in scene.nodes[0].glyphs:
            lines[glyph.y] = lines.get(glyph.y, "") + glyph.char
        self.assertEqual(list(lines.values()), ["《老子》说在", "《道德经》的开篇"])
        stage = theater.Stage.caption_pages(text, spoken_times(text), words)
        self.assertEqual(["".join(c for c, _ in row) for _, rows in stage for row in rows],
                         ["《老子》说在", "《道德经》的开篇"])

    def test_qwen_narration_times_whole_words_across_requests(self):
        sent = []

        def stream(method, url, json, **kwargs):
            sent.append(json["input"])
            text = json["input"]["text"]
            syllables = {"老": "[l][ǎo]", "子": "[z][ǐ]"} if "hot_fix" in json["input"] else {}
            words = [{"text": syllables.get(c, c), "begin_index": i, "begin_time": 100*i, "end_time": 100*i + 100}
                     for i, c in enumerate(text)]
            events = [{"output": {"sentence": {"index": 0, "words": words[:2]}}},
                      {"output": {"sentence": {"index": 0, "words": words},
                                  "audio": {"data": base64.b64encode(bytes(48000)).decode()}}}]
            lines = ["data:" + dumps(event) for event in events]
            return nullcontext(SimpleNamespace(status_code=200, iter_lines=lambda: lines))

        first = "老子在道德经里说。" + "好"*640
        script = Script(text=first, voice="xunanchuan_v3.1", rate=10)
        with patch("speech.httpx.stream", stream), patch("speech.subprocess.run"):
            words, duration = speak(script, Path("unused.mp3"), "test-key")
        self.assertEqual("".join(part["text"] for part in sent), first)
        self.assertEqual(duration, len(sent))
        self.assertEqual(sent[0]["rate"], 1.1)
        self.assertEqual(sent[0]["hot_fix"], {"pronunciation": [{"老子": "lao3 zi3"}]})
        self.assertEqual("".join(word for word, *_ in words), first.replace("。", ""))
        self.assertIn(("老子", 0, .2), [(w, round(s, 2), round(d, 2)) for w, s, d in words])
        self.assertIn(("道德经", .3, .3), [(w, round(s, 2), round(d, 2)) for w, s, d in words])
        self.assertGreaterEqual(words[-1][1], len(sent) - 1)

    def test_laozi_is_narrated_as_a_homophone_only_in_classics(self):
        sent = []

        def narrate(text, *args, **kwargs):
            sent.append(text)
            events = [{"type": "audio", "data": b"mp3"},
                      {"type": "WordBoundary", "text": text[:2], "offset": 0, "duration": 1}]
            return SimpleNamespace(stream_sync=lambda: events)

        with tempfile.TemporaryDirectory() as root, patch("edge_tts.Communicate", narrate), \
                patch("speech.subprocess.check_output", return_value=b"1"):
            for text in ("老子在《道德经》里说。", "老子不干了。"):
                words, _ = speak(Script(text=text), Path(root) / "voice.mp3")
                self.assertEqual(words[0][0], "老子")
        self.assertEqual(sent, ["老紫在《道德经》里说。", "老子不干了。"])

    def test_marks_must_quote_the_script_in_order(self):
        plan = plan_of("精神内耗", "凭空编造", "想得太多", "从行动开始很久", "行", "做得太少", "停止")
        self.assertEqual([TEXT[a:b] for a, b, _ in plan.spans(TEXT)], ["精神内耗", "想得太多", "做得太少"])
        config = Settings(base="https://example.com/v1", model="test", key="test-only")
        reply = f"```json\n{plan_of('精神内耗', mark='sparkles').model_dump_json()}\n```"
        with patch.object(Settings, "chat", return_value=reply):
            self.assertEqual(direct(TEXT, config).spans(TEXT)[0][2], "underline")
        with patch.object(Settings, "chat", return_value=plan_of("凭空编造").model_dump_json()) as model:
            with self.assertRaises(ProductionError):
                direct(TEXT, config)
        self.assertEqual(model.call_count, 2)
        old = Plan.model_validate({"shots": [{"segment": TEXT, "focus": "行动", "mark": "double"}]})
        self.assertEqual(old.spans(TEXT)[0][2], "double")

    def test_screens_keep_every_character_and_follow_sentences(self):
        text = ("你有钱的时候，身边全是朋友；你有本事的时候，到处都是熟人。\n他说：“涨了3.5倍，用 iPhone 15 Pro 拍的。”"
                + "笔记"*60)
        scene = Scene(plan_of("有钱", "朋友"), text, spoken(text), 60, "paper")
        self.assertEqual("".join(map(shown, scene.nodes)),
                         "你有钱的时候身边全是朋友你有本事的时候到处都是熟人他说“涨了3.5倍用iPhone 15 Pro拍的”" + "笔记"*60)
        self.assertEqual([shown(s) for s in scene.nodes[:2]], ["你有钱的时候身边全是朋友", "你有本事的时候到处都是熟人"])
        self.assertTrue(all(len({g.y for g in s.glyphs}) <= 4 for s in scene.nodes))

    def test_a_screen_keeps_several_marked_words(self):
        text = "老实不是优点，而是没有脾气。"
        scene = Scene(plan_of("老实", "优点", "没有脾气"), text, spoken(text), 5, "paper")
        self.assertEqual(len(scene.nodes[0].boxes), 3)

    def test_marked_word_lands_whole_on_its_first_syllable(self):
        text = "困住我们的是想得太多，做得太少。"
        scene = Scene(plan_of("想得太多", "做得太少"), text, spoken(text), 5, "chalk")
        screen = scene.nodes[0]
        words = {}
        for glyph in screen.glyphs:
            if glyph.box:
                words.setdefault(glyph.box.when, []).append(glyph)
        self.assertEqual(["".join(g.char for g in group) for group in words.values()], ["想得太多", "做得太少"])
        first = text.index("想")*.25 + .1
        self.assertAlmostEqual(min(words), first)
        for when, group in words.items():
            self.assertEqual({g.when for g in group}, {when})
            self.assertEqual(len({g.y for g in group}), 1)
        before = scene.frame(first-.2).copy()
        self.assertFalse((before == scene.frame(first+.4)).all())

    def test_cover_title_and_first_frame(self):
        config = Settings(base="https://example.com/v1", model="test", key="test-only")
        with patch.object(Settings, "chat", return_value="标题：「行动，才是答案」。\n解释"):
            self.assertEqual(headline(TEXT, config), "行动，才是答案")
        with patch.object(Settings, "chat", side_effect=ProductionError("down")):
            self.assertEqual(headline(TEXT, config), "停止精神内耗，从行动开始")
        self.assertEqual(headline("当你每天都觉得时间不够用的时候，问题往往不在时间。"), "当你每天都觉得时间不够用的时候")
        self.assertEqual(headline("当你每天都觉得时间不够用的时候其实问题往往不在时间"), "当你每天都觉得时间不够用的时")
        scene = Scene(rehearsal(TEXT), TEXT, spoken(TEXT), 20, "print", "从行动开始")
        written = []

        class Encoder:
            def __init__(self, *_, **__):
                self.stdin = self

            def write(self, data):
                written.append(data.copy())

            def close(self):
                pass

            def wait(self):
                return 0

            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

        with patch("render.subprocess.Popen", Encoder):
            render(scene, Path("voice.mp3"), Path("video.mp4"), 2/FPS, lambda _: None)
        self.assertEqual(len(written), 2)
        self.assertTrue((written[0] == scene.cover()).all())
        self.assertTrue((written[1] == scene.frame(1/FPS)).all())
        self.assertFalse((written[0] == scene.frame(0)).all())

    def test_unsupported_characters_and_missing_fonts_are_reported(self):
        with self.assertRaisesRegex(ProductionError, "missing.ttf"):
            face("missing.ttf")
        with self.assertRaisesRegex(ValueError, "Unsupported glyph"):
            Scene(Plan(), "开心\U0001F600", spoken("开心"), 2, "paper")

    def test_rule_marks_quote_the_script(self):
        for text in [TEXT, "因为坚持，所以改变。", "笔记"*2400, "一、\n先行动，再思考！"]:
            plan = rehearsal(text)
            self.assertEqual(len(plan.spans(text)), len(plan.marks))

    def test_long_script_is_marked_in_batches(self):
        text = "".join(f"第{i}步，记录今天的进展。\n" for i in range(1, 151)) + "保持专注"*200
        config = Settings(base="https://example.com/v1", model="test", key="test-only")
        with patch.object(Settings, "chat", side_effect=lambda _, part: rehearsal(part).model_dump_json()) as model:
            plan = direct(text, config)
        self.assertGreater(model.call_count, 1)
        self.assertGreater(len(plan.spans(text)), 100)

    def test_canvas_job_saves_replayable_storyboard(self):
        script = Script(text="困住我们的是想得太多，做得太少。", style="print", ai=False)
        rendered = []

        def fake_render(scene, audio, output, duration, progress):
            rendered.append((type(scene).__name__, audio.name))
            output.write_bytes(b"video")

        with tempfile.TemporaryDirectory() as root, \
                patch("app.speak", return_value=(spoken(script.text), 5)), patch("app.render", fake_render), \
                patch.object(app, "active", {"status": "running"}):
            app.produce(script, None, Path(root) / "0")
            self.assertEqual(app.active["status"], "done", app.active)
            folder = next(Path(root).iterdir())
            story = json.loads((folder / "storyboard.json").read_text("utf8"))
            self.assertTrue((folder / "cover.png").is_file())
        self.assertEqual(rendered, [("Scene", "voice.mp3")])
        Scene(Plan.model_validate(story["plan"]), story["script"], story["words"], story["duration"], story["style"])


class TheaterTests(unittest.TestCase):
    def test_storyboard_keeps_text_and_tolerates_unknown_values(self):
        text = "你让一步，别人就想再进一步。\n所以，先守住底线。"
        play = theater.Play.model_validate({"beats": [
            {"segment": "你让一步，别人就想再进一步", "set": "rooftop",
             "cues": [{"at": "进一步", "who": "other", "do": "sprint"}]},
            {"segment": "所以，先守住底线。"},
        ]}).check(text)
        self.assertEqual("".join(b.segment for b in play.beats), text)
        first = play.beats[0]
        self.assertEqual((first.set, first.cues[0].do, [a.who for a in first.cast]),
                         ("street", "react", ["other"]))
        for script in (text, "坚持每天记录一点点。" * 20, "……开始！！！\n\n。。。", "笔记"*200):
            self.assertEqual("".join(b.segment for b in theater.rules(script).beats), script)

    def test_actions_start_when_their_word_is_spoken(self):
        play = theater.Play(beats=[dict(
            segment="你让一步，别人就拿走面包。", cast=[{"who": "hero"}, {"who": "other"}],
            cues=[{"at": "让一步", "who": "hero", "do": "step_back"},
                  {"at": "拿走", "who": "other", "do": "take", "item": "bread"}])])
        words = [("你", .2, .2), ("让一步", 1.0, .6), ("别人就", 3.0, .6), ("拿走", 5.0, .4), ("面包", 5.4, .4)]
        stage = theater.Stage(play, words, 8)
        scene = stage.scenes[0]
        before, _ = stage.snapshot(scene, .8)
        self.assertEqual((before["hero"].dx, before["hero"].hold), (0, "bread"))
        stepped, _ = stage.snapshot(scene, 2.5)
        self.assertLess(stepped["hero"].dx, -40)
        self.assertEqual(stepped["other"].hold, "none")
        taken, _ = stage.snapshot(scene, 7)
        self.assertEqual((taken["hero"].hold, taken["other"].hold), ("none", "bread"))
        frame = stage.frame(6).copy()
        stage.frame(1)
        self.assertTrue((stage.frame(6) == frame).all())

    def test_theater_job_saves_replayable_storyboard(self):
        script = Script(text="你让一步，别人就想再进一步。", style="theater", ai=False)
        words = [(script.text[:4], .1, 1), (script.text[5:-1], 1.4, 1.5)]
        rendered = []

        def fake_render(scene, audio, output, duration, progress):
            rendered.append((type(scene).__name__, audio.name))
            output.write_bytes(b"video")

        with tempfile.TemporaryDirectory() as root, \
                patch("app.speak", return_value=(words, 3.5)), patch("app.render", fake_render), \
                patch("theater.soundtrack", lambda *args: args[-1].write_bytes(b"mix")), \
                patch.object(app, "active", {"status": "running"}):
            app.produce(script, None, Path(root) / "0")
            self.assertEqual(app.active["status"], "done", app.active)
            folder = next(Path(root).iterdir())
            story = json.loads((folder / "storyboard.json").read_text("utf8"))
            self.assertTrue((folder / "cover.png").is_file())
        self.assertEqual(rendered, [("Stage", "mix.wav")])
        theater.Play.model_validate(story["plan"]).check(script.text)


class ServiceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(patch.multiple(app, CONFIG=self.root / "settings.bin",
                                        OUTPUT=self.root / "videos", active=None))
        self.client = self.enterContext(TestClient(app.app, base_url="http://localhost",
                                                  headers={"X-Ziying": "studio"}))
        self.config = {"base": "http://localhost:9999/v1", "model": "demo", "key": "test-only-key"}

    def test_qwen_key_is_verified_before_it_is_saved_encrypted(self):
        url, voice = "/api/settings/qwen", {"text": "你好", "ai": False, "voice": "xunanchuan_v3.1"}
        with patch("speech.QWEN_KEY", self.root / "qwen.bin"):
            self.assertIn("千问配音 API Key", self.client.post("/api/jobs", json=voice).json()["error"])
            self.assertEqual(self.client.post(url, json={"key": "bad key"}).status_code, 400)
            with patch("app.speak", side_effect=ProductionError("无效")):
                self.assertEqual(self.client.post(url, json={"key": "sk-wrong"}).status_code, 400)
            self.assertFalse(self.client.get(url).json()["configured"])
            with patch("app.speak"):
                self.assertTrue(self.client.post(url, json={"key": "sk-right"}).json()["configured"])
            self.assertNotIn(b"sk-right", (self.root / "qwen.bin").read_bytes())

    def test_job_without_voice_uses_yunxi(self):
        with patch("app.threading.Thread") as worker:
            response = self.client.post("/api/jobs", json={"text": "你好", "ai": False})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["script"]["voice"], "Yunxi")
            self.assertEqual(worker.call_args.kwargs["args"][0].voice, "Yunxi")

    def test_work_folders_are_named_after_titles_without_overwriting(self):
        script = Script(text="困住我们的是想得太多。", title='a/b:"老实"？', ai=False)
        ids = ["1" * 32, "2" * 32]

        def fake_render(scene, audio, output, duration, progress):
            output.write_bytes(output.parent.name.encode())

        with patch("app.speak", return_value=(spoken(script.text), 5)), patch("app.render", fake_render), \
                patch.object(app, "active", {"status": "running"}):
            for uid in ids:
                app.produce(script, None, app.OUTPUT / uid)
        for uid, folder in zip(ids, ["ab老实？", "ab老实？ (2)"]):
            self.assertEqual(self.client.get(f"/api/works/{uid}/video").content, folder.encode())
        self.assertEqual(app.new_folder(app.OUTPUT, "CON").name, "_CON")

    def test_deleting_a_work_removes_its_folder_or_leaves_it_whole(self):
        uid = "0" * 32
        folder = app.OUTPUT / "标题"
        folder.mkdir(parents=True)
        files = [folder / "video.mp4", folder / "result.json"]
        files[0].write_bytes(b"data")
        files[1].write_text(json.dumps({"id": uid}), "utf8")
        url = f"/api/works/{uid}/delete"
        self.assertEqual(self.client.post(url, headers={"X-Ziying": ""}).status_code, 403)
        with patch.object(app, "active", {"id": uid, "status": "running"}):
            self.assertEqual(self.client.post(url).status_code, 409)
        with patch("app.time.sleep"), files[0].open("rb"):
            self.assertEqual(self.client.post(url).status_code, 409)
        self.assertTrue(all(path.is_file() for path in files))
        self.assertEqual(self.client.post(url).status_code, 200)
        self.assertEqual(list(app.OUTPUT.iterdir()), [])
        self.assertEqual(self.client.post(url).status_code, 400)

    def test_long_script_is_accepted_without_truncation(self):
        text = "坚持行动，记录进步。" * 120
        with patch("app.threading.Thread") as worker:
            response = self.client.post("/api/jobs", json={"text": text, "ai": False})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(worker.call_args.kwargs["args"][0].text, text)
        self.assertEqual(self.client.post("/api/jobs", json={"text": "  "}).status_code, 400)

    def test_config_is_write_only_and_bound_to_endpoint(self):
        saved = self.client.post("/api/settings", json=self.config)
        self.assertEqual(saved.status_code, 200)
        self.assertNotIn(self.config["key"].encode(), app.CONFIG.read_bytes())
        self.assertNotIn("key", saved.json())
        self.assertNotIn("key", self.client.get("/api/settings").json())
        changed = dict(self.config, key="", base="https://example.com/v1")
        self.assertEqual(self.client.post("/api/settings/test", json=changed).status_code, 400)
        with patch("director.httpx.post", return_value=httpx.Response(401, text=self.config["key"])):
            rejected = self.client.post("/api/settings/test", json=dict(self.config, key=""))
            self.assertNotIn(self.config["key"], rejected.text)
            self.assertIn("401", rejected.text)

    @unittest.skipUnless(os.getenv("ZIYING_LIVE_TTS") == "1", "requires Edge TTS and FFmpeg")
    def test_full_job_with_model_fixture_and_real_voice(self):
        plan = plan_of("精神内耗", "想得太多", "做得太少")
        response = httpx.Response(200, json={"choices": [{"message": {"content": plan.model_dump_json()}}]})
        with patch("director.httpx.post", return_value=response) as model:
            self.assertEqual(self.client.post("/api/settings/test", json=self.config).status_code, 200)
            self.client.post("/api/settings", json=self.config).raise_for_status()
            started = self.client.post("/api/jobs", json={"text": TEXT, "rate": 15})
            started.raise_for_status()
            self.assertEqual(self.client.post("/api/jobs", json={"text": TEXT}).status_code, 409)
            for _ in range(300):
                job = self.client.get("/api/jobs/current").json()
                if job["status"] != "running":
                    break
                time.sleep(.3)
            self.assertEqual(job["status"], "done", job)
            self.assertEqual(model.call_args_list[0].args[0], self.config["base"]+"/chat/completions")
        result = self.client.get("/api/works").json()[0]
        folder = next(app.OUTPUT.iterdir())
        story = json.loads((folder / "storyboard.json").read_text("utf8"))
        scene = Scene(plan, TEXT, story["words"], story["duration"], "paper")
        self.assertEqual(result["count"], len(scene.nodes))
        uid = result["id"]
        media = self.client.get(f"/api/works/{uid}/video", headers={"Range": "bytes=0-127"})
        self.assertEqual(media.status_code, 206)
        self.assertIn(b"ftyp", media.content)
        with patch("app.subprocess.Popen") as explorer:
            self.client.post(f"/api/works/{uid}/reveal", json={}).raise_for_status()
            self.assertIn(str(folder / "video.mp4"), explorer.call_args.args[0])
        streams = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_streams", "-of", "json",
            str(folder / "video.mp4")
        ]))["streams"]
        video, audio = streams
        self.assertEqual((video["width"], video["height"], video["codec_name"], audio["codec_name"]),
                         (1080, 1920, "h264", "aac"))
        self.assertLess(abs(float(video["duration"])-float(audio["duration"])), 1/FPS)


if __name__ == "__main__":
    unittest.main()
