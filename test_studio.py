import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

import app
from director import Plan, ProductionError, Settings, Shot, direct, headline, rehearsal
from ink import face
from render import FPS, Scene, camera, layout, render
from sample import SAMPLE
from speech import align


class DirectionTests(unittest.TestCase):
    def test_plan_preserves_breaks_and_rejects_rewrites(self):
        shots = SAMPLE.shots[:2]
        text = "\n".join(s.segment for s in shots)
        config = Settings(base="https://example.com/v1", model="test", key="test-only")
        plan = Plan(shots=shots)
        with patch.object(Settings, "chat", return_value=f"```json\n{plan.model_dump_json()}\n```"):
            result = direct(text, config)
            self.assertEqual("".join(s.segment for s in result.shots), text)
            with self.assertRaises(ProductionError):
                direct(text.replace("停止", "拒绝"), config)

    def test_timing_preserves_pause_after_spoken_number(self):
        first = SAMPLE.shots[0].model_copy(update={"segment": "第2次行动。", "focus": "行动"})
        last = SAMPLE.shots[-1].model_copy(update={"segment": "行动，才是最好的答案。"})
        plan = Plan(shots=[first, last])
        words = [("第二次", .1, .6), ("行动", .9, .5), ("行动", 2.5, .5), ("才是最好的答案", 3.2, 1)]
        cues, captions = align(plan, words, 4.6)
        self.assertEqual([c["accent"] for c in cues], [.9, 2.5])
        self.assertEqual([c["start"] for c in captions], [.1, 2.5])
        cues[1]["accent"] = 2.8
        nodes = layout(plan, cues, 3.1)
        self.assertEqual(len(nodes), 1)
        self.assertEqual([b.accent for b in nodes[0].beats], [.9, 2.8])

    def test_keywords_appear_at_accent_and_close_beats_are_retained(self):
        plan = Plan(shots=SAMPLE.shots[:4])
        cues = [
            {"start": .1, "accent": .3},
            {"start": .9, "accent": 1.5},
            {"start": 2.1, "accent": 2.9},
            {"start": 5.1, "accent": 5.75},
        ]
        nodes = layout(plan, cues, 5.8)
        self.assertEqual([len(node.beats) for node in nodes], [3, 1])
        self.assertEqual([beat.accent for node in nodes for beat in node.beats],
                         [.3, 1.5, 2.9, 5.75])
        scene = Scene(plan, cues, 5.8, "paper", [{"start": 0, "lines": ["示例字幕"]}])
        before = scene.frame(1.49).copy()
        after = scene.frame(1.5).copy()
        self.assertFalse((before[:1400] == after[:1400]).all())

    def test_cover_title_and_first_frame(self):
        text = "".join(s.segment for s in SAMPLE.shots)
        config = Settings(base="https://example.com/v1", model="test", key="test-only")
        with patch.object(Settings, "chat", return_value="标题：「行动，才是答案」。\n解释"):
            self.assertEqual(headline(text, config), "行动，才是答案")
        with patch.object(Settings, "chat", side_effect=ProductionError("down")):
            self.assertEqual(headline(text, config), "停止精神内耗，从行动开始")
        self.assertEqual(headline("当你每天都觉得时间不够用的时候，问题往往不在时间。"), "当你每天都觉得时间不够用的时候")
        self.assertEqual(headline("当你每天都觉得时间不够用的时候其实问题往往不在时间"), "当你每天都觉得时间不够用的时")
        cues = [{"start": i*2.0, "accent": i*2.0+.3} for i in range(len(SAMPLE.shots))]
        scene = Scene(SAMPLE, cues, 12, "paper", [{"start": 0, "lines": ["示例字幕"]}], "从行动开始")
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

    def test_fonts_are_found_in_user_folder_or_by_family(self):
        self.addCleanup(face.cache_clear)
        with tempfile.TemporaryDirectory() as root:
            user = Path(root) / "Microsoft" / "Windows" / "Fonts"
            user.mkdir(parents=True)
            source = Path(os.environ["WINDIR"]) / "Fonts" / "simkai.ttf"
            (user / "simkai.ttf").write_bytes(source.read_bytes())
            face.cache_clear()
            with patch.dict(os.environ, {"WINDIR": root, "LOCALAPPDATA": root}):
                self.assertEqual(face("simkai.ttf").getFamilyName(), "KaiTi")
                self.assertEqual(face("STXINGKA.TTF").getFamilyName(), "STXingkai")
                self.assertGreaterEqual(face("msyhbd.ttc").fontStyle().weight(), 700)
                with self.assertRaisesRegex(ProductionError, "missing.ttf"):
                    face("missing.ttf")

    def test_full_captions_ignore_camera_and_keyword_boundaries(self):
        text = "先听我说，别急着下结论。再把这个想法写下来，然后用一个具体的例子验证它。" + "每天向前一步"*8
        plan = rehearsal(text)
        cues, captions = align(plan, [(text, .1, 16)], 16.5)
        self.assertEqual("".join(line for cap in captions for line in cap["lines"]), text)
        self.assertTrue(all(1 <= len(cap["lines"]) <= 2 and
                            all(len(line) <= 16 for line in cap["lines"]) for cap in captions))
        scene = Scene(plan, cues, 16.5, "paper", captions)
        self.assertGreater(len(scene.nodes), 1)
        before = scene.frame(.1).copy()
        during = scene.frame(.5).copy()
        self.assertFalse((before[:1400] == during[:1400]).all())
        self.assertTrue((before[1470:] == during[1470:]).all())
        after = scene.frame(captions[1]["start"])
        self.assertFalse((before[1470:] == after[1470:]).all())

    def test_camera_holds_while_comparison_is_emphasized(self):
        cues = [{"start": t, "accent": a} for t, a in
                [(.1, .5), (4.35, 7.3), (8.31, 8.31), (9.75, 12.2)]]
        nodes = layout(SAMPLE, cues, 14.78)
        starts = [n.start for n in nodes]
        self.assertEqual([b.shot.focus for b in nodes[1].beats], ["想得太多", "做得太少"])
        self.assertEqual(len(nodes), 3)
        at = lambda t: camera(nodes, starts, t)
        for earlier, later in zip(at(3), at(6.65)):
            self.assertAlmostEqual(earlier, later)
        self.assertLess(at(6.65)[1], at(7.3)[1])
        self.assertEqual(at(8.9), at(11))
        self.assertNotEqual(at(11), at(12.2))

    def test_close_beats_share_scenes_and_ending_stays_on_last_scene(self):
        shots = [
            Shot(segment="开篇观点，", focus="开篇", relation="start", direction="down",
                 mark="circle", icon="idea", camera="push", weight=3, hold=.6),
            Shot(segment="相关原因，", focus="原因", join=True, relation="cause", direction="down",
                 mark="arrow", icon="knot", camera="pull", weight=2, hold=.6),
            Shot(segment="继续推进，", focus="推进", join=True, relation="cause", direction="down",
                 mark="underline", icon="sprout", camera="pull", weight=2, hold=.6),
            Shot(segment="另一面。", focus="另一面", join=True, relation="parallel", direction="right",
                 mark="wave", icon="target", camera="hold", weight=2, hold=.6),
            Shot(segment="最终结论。", focus="结论", join=True, relation="end", direction="down",
                 mark="double", icon="plane", camera="pull", weight=3, hold=.7),
        ]
        cues = [{"start": t, "accent": t} for t in (.1, 1.5, 4, 4.7, 8)]
        scene = Scene(Plan(shots=shots), cues, 12, "paper",
                      [{"start": 0, "lines": ["示例字幕"]}, {"start": 11, "lines": ["最后一句"]}])
        self.assertEqual([[beat.shot.focus for beat in node.beats] for node in scene.nodes],
                         [["开篇", "原因"], ["推进", "另一面"], ["结论"]])
        settled = scene.frame(9).copy()
        last = scene.frame(12-1/FPS)
        self.assertTrue((settled[:1470] == last[:1470]).all())
        self.assertFalse((settled[1470:] == last[1470:]).all())

    def test_rehearsal_preserves_unpunctuated_and_short_phrases(self):
        for text in ["因为坚持，所以改变。", "笔记"*2400, "一、\n先行动，再思考！"]:
            plan = rehearsal(text)
            self.assertEqual("".join(s.segment for s in plan.shots), text)
            self.assertTrue(all(s.focus in s.segment for s in plan.shots))

    def test_long_direction_preserves_every_batch_and_caption(self):
        text = "".join(f"第{i}步，记录今天的进展。\n" for i in range(1, 151)) + "保持专注"*200
        config = Settings(base="https://example.com/v1", model="test", key="test-only")
        with patch.object(Settings, "chat", side_effect=lambda _, part: rehearsal(part).model_dump_json()) as model:
            plan = direct(text, config)
        self.assertGreater(model.call_count, 1)
        self.assertGreater(len(plan.shots), 100)
        self.assertEqual("".join(s.segment for s in plan.shots), text)
        _, captions = align(plan, [(text, .1, 600)], 601)
        self.assertEqual("".join(line for c in captions for line in c["lines"]), text)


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
        plan = Plan(shots=SAMPLE.shots[:2])
        text = "".join(s.segment for s in plan.shots)
        response = httpx.Response(200, json={"choices": [{"message": {"content": plan.model_dump_json()}}]})
        with patch("director.httpx.post", return_value=response) as model:
            self.assertEqual(self.client.post("/api/settings/test", json=self.config).status_code, 200)
            self.client.post("/api/settings", json=self.config).raise_for_status()
            started = self.client.post("/api/jobs", json={"text": text, "rate": 15})
            started.raise_for_status()
            self.assertEqual(self.client.post("/api/jobs", json={"text": text}).status_code, 409)
            for _ in range(300):
                job = self.client.get("/api/jobs/current").json()
                if job["status"] != "running":
                    break
                time.sleep(.3)
            self.assertEqual(job["status"], "done", job)
            self.assertEqual(model.call_args.args[0], self.config["base"]+"/chat/completions")
            self.assertEqual(model.call_args.kwargs["json"]["messages"][-1]["content"], text)
        result = self.client.get("/api/works").json()[0]
        story = json.loads((app.OUTPUT / result["id"] / "storyboard.json").read_text("utf8"))
        self.assertEqual(result["count"], len(layout(plan, story["cues"], story["duration"])))
        self.assertEqual("".join(line for c in story["captions"] for line in c["lines"]), text)
        uid = result["id"]
        media = self.client.get(f"/api/works/{uid}/video", headers={"Range": "bytes=0-127"})
        self.assertEqual(media.status_code, 206)
        self.assertIn(b"ftyp", media.content)
        with patch("app.subprocess.Popen") as explorer:
            self.client.post(f"/api/works/{uid}/reveal", json={}).raise_for_status()
            self.assertIn(str(app.OUTPUT / uid / "video.mp4"), explorer.call_args.args[0])
        streams = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_streams", "-of", "json",
            str(app.OUTPUT / uid / "video.mp4")
        ]))["streams"]
        video, audio = streams
        self.assertEqual((video["width"], video["height"], video["codec_name"], audio["codec_name"]),
                         (1080, 1920, "h264", "aac"))
        self.assertLess(abs(float(video["duration"])-float(audio["duration"])), 1/FPS)


if __name__ == "__main__":
    unittest.main()
